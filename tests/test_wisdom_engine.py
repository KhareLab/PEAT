"""Focused persistence, provenance, rollback, isolation and benchmark checks."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from designagent.wisdom import Engine, Evidence
from designagent.wisdom.demo import SPEC, closed_loop, evaluate, load_fixture
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]


def fixture(source="fixture-1", text="uniquealpha observation", **kwargs):
    return Evidence(
        source_id=source,
        title="Software test fixture",
        text=text,
        kind="synthetic",
        context={"simulated": True},
        **kwargs,
    )


class WisdomTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".tmp"
        scratch.mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(prefix="wisdom-tests-", dir=scratch)
        self.path = Path(self.directory.name) / "wisdom.sqlite3"
        self.engine = Engine(self.path, owner="alice")

    def tearDown(self):
        self.engine.close()
        self.directory.cleanup()

    def test_identical_ingest_is_idempotent_and_survives_restart(self):
        first = self.engine.ingest_evidence(fixture())
        self.assertEqual(first, self.engine.ingest_evidence(fixture()))
        self.assertEqual(self.engine.get_status()["evidence"], 1)
        self.engine.close()
        self.engine = Engine(self.path, owner="alice")
        self.assertEqual(first, self.engine.get_evidence(first["evidence_id"]))
        self.assertEqual(self.engine.query("uniquealpha")[0]["evidence_id"], first["evidence_id"])

    def test_event_retry_and_conflicting_payload(self):
        original = self.engine.apply_update("event-1", fixture())
        self.assertEqual(original, self.engine.apply_update("event-1", fixture()))
        counts = self.engine.get_status()
        with self.assertRaises(ValueError):
            self.engine.apply_update("event-1", fixture(text="different observation"))
        self.assertEqual(counts, self.engine.get_status())
        self.assertEqual([], self.engine.query("different"))

    def test_invalid_edge_rolls_back_evidence_index_and_event(self):
        previous = self.engine.ingest_evidence(fixture())
        counts = self.engine.get_status()
        edge = {
            "source_id": previous["evidence_id"],
            "target_id": "missing",
            "kind": "SUPPORTS",
            "evidence_id": previous["evidence_id"],
        }
        with self.assertRaises(ValueError):
            self.engine.apply_update("rollback-event", fixture("new", "rollbackmarker"), [edge])
        self.assertEqual(counts, self.engine.get_status())
        self.assertEqual([], self.engine.query("rollbackmarker"))
        self.engine.apply_update("rollback-event", fixture("new", "rollbackmarker"))
        self.assertEqual(1, len(self.engine.query("rollbackmarker")))

    def test_private_owner_filters_lookup_search_status_edges_and_writes(self):
        own = self.engine.ingest_evidence(fixture())
        with Engine(self.path, owner="bob") as other:
            private = other.ingest_evidence(fixture())
            self.assertNotEqual(own["evidence_id"], private["evidence_id"])
            self.assertIsNone(other.get_evidence(own["evidence_id"]))
            self.assertEqual([], other.get_relationships(own["evidence_id"]))
            self.assertEqual(
                ["bob"], [row["owner"] for row in other.query("uniquealpha", relationships=True)]
            )
            with self.assertRaises(ValueError):
                other.apply_update(
                    "cross-owner-edge",
                    fixture("bob-new"),
                    [
                        {
                            "source_id": private["evidence_id"],
                            "target_id": own["evidence_id"],
                            "kind": "REFERENCES",
                            "evidence_id": private["evidence_id"],
                        }
                    ],
                )
            self.assertEqual(other.get_status()["evidence"], 1)
            with self.assertRaises(ValueError):
                other.ingest_evidence(fixture("bad-support", supports=(own["evidence_id"],)))
        self.assertIsNone(self.engine.get_evidence(private["evidence_id"]))
        self.assertEqual(self.engine.get_status()["evidence"], 1)

    def test_other_owner_cannot_change_scores_or_order(self):
        self.engine.ingest_evidence(fixture("alice-a", "privacyalpha privacybeta"))
        self.engine.ingest_evidence(fixture("alice-b", "privacyalpha " * 5 + "other words"))
        self.engine.ingest_evidence(fixture("alice-c", "privacybeta additional context"))
        before = self.engine.query("privacyalpha privacybeta", top_k=3)
        self.assertEqual(len(before), 3)
        with Engine(self.path, owner="bob") as other:
            for index in range(40):
                other.ingest_evidence(
                    fixture(
                        f"bob-{index}", "privacyalpha " * (index + 1) + "private hidden material"
                    )
                )
        after = self.engine.query("privacyalpha privacybeta", top_k=3)
        self.assertEqual(before, after)
        self.assertTrue(all(row["owner"] == "alice" for row in after))

    def test_v1_evidence_rebuilds_missing_owner_index(self):
        first = self.engine.ingest_evidence(fixture("legacy", "migrationmarker"))
        index_name = self.engine._index
        self.engine.close()
        with closing(sqlite3.connect(self.path)) as database:
            database.execute(f"DROP TABLE {index_name}")
            database.execute("PRAGMA user_version=1")
            database.commit()
        self.engine = Engine(self.path, owner="alice")
        self.assertEqual(first, self.engine.get_evidence(first["evidence_id"]))
        self.assertEqual(
            [first["evidence_id"]],
            [row["evidence_id"] for row in self.engine.query("migrationmarker")],
        )
        self.assertEqual(self.engine.get_status()["schema_version"], 2)
        self.assertEqual(self.engine.maintenance()["missing_index_rows"], 0)
        self.assertEqual(first, self.engine.ingest_evidence(fixture("legacy", "migrationmarker")))

    def test_interpretation_requires_existing_scoped_support_and_preserves_context(self):
        with self.assertRaises(ValidationError):
            Evidence(source_id="i", title="Interpretation", text="A claim", kind="interpretation")
        support = self.engine.ingest_evidence(fixture())
        interpretation = Evidence(
            source_id="interpretation",
            title="Interpretation",
            text="linkedconclusion",
            kind="interpretation",
            supports=(support["evidence_id"],),
            context={"pH": 7, "scope": "fictional"},
            section="Discussion",
            campaign_id="campaign-a",
            artifact_ref="fixture://artifact",
        )
        record = self.engine.ingest_evidence(interpretation)
        lexical = self.engine.query("uniquealpha", relationships=False)
        expanded = self.engine.query("uniquealpha", relationships=True)
        self.assertEqual([support["evidence_id"]], [row["evidence_id"] for row in lexical])
        linked = next(row for row in expanded if row["evidence_id"] == record["evidence_id"])
        self.assertEqual(linked["context"], {"pH": 7, "scope": "fictional"})
        self.assertEqual(linked["section"], "Discussion")
        self.assertEqual(linked["artifact_ref"], "fixture://artifact")
        self.assertEqual(len(linked["retrieval_path"]), 3)
        self.assertEqual(linked["retrieval_path"][1]["kind"], "DERIVED_FROM")

    def test_one_hop_is_bounded_and_deterministic(self):
        a = self.engine.ingest_evidence(fixture("a", "seedmarker"))
        b = self.engine.ingest_evidence(fixture("b", "middlemarker"))
        c = self.engine.ingest_evidence(fixture("c", "lastmarker"))
        for index, (left, right) in enumerate(((a, b), (b, c))):
            self.engine.apply_update(
                str(index),
                fixture("a" if index == 0 else "b", "seedmarker" if index == 0 else "middlemarker"),
                [
                    {
                        "source_id": left["evidence_id"],
                        "target_id": right["evidence_id"],
                        "kind": "REFERENCES",
                        "evidence_id": left["evidence_id"],
                    }
                ],
            )
        rows = self.engine.query("seedmarker", relationships=True)
        self.assertEqual(rows, self.engine.query("seedmarker", relationships=True))
        self.assertEqual({a["evidence_id"], b["evidence_id"]}, {row["evidence_id"] for row in rows})
        self.assertEqual(len(self.engine.query("seedmarker", top_k=1, relationships=True)), 1)

    def test_access_limits_and_conflicts_preserve_distinct_evidence(self):
        abstract = fixture("abstract", "limitedsource", access="abstract_only", section="Abstract")
        record = self.engine.ingest_evidence(abstract)
        self.assertEqual(self.engine.query("limitedsource")[0]["access"], "abstract_only")
        opposing = fixture("opposing", "opposingcondition")
        rival = self.engine.ingest_evidence(opposing)
        edge = {
            "source_id": rival["evidence_id"],
            "target_id": record["evidence_id"],
            "kind": "CONTRADICTS",
            "evidence_id": rival["evidence_id"],
        }
        self.engine.apply_update("conflict", opposing, [edge])
        rows = self.engine.query("limitedsource", relationships=True)
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            self.engine.get_relationships(record["evidence_id"])[0]["kind"], "CONTRADICTS"
        )

    def test_untrusted_inputs_and_no_match(self):
        with self.assertRaises(ValueError):
            Engine(self.path, owner=" ")
        for count in (0, 51, True):
            with self.assertRaises(ValueError):
                self.engine.query("query", top_k=count)
        for text in ("", "!!!", 'x" OR 1=1 --'):
            self.assertEqual(self.engine.query(text), [])
        with self.assertRaises(ValidationError):
            fixture(source_url="javascript:alert(1)")
        with self.assertRaises(ValidationError):
            fixture(unknown="field")
        with self.assertRaises(ValueError):
            self.engine.ingest_evidence(fixture(supports=("missing",)))

    def test_maintenance_reports_intact_persistence(self):
        self.engine.ingest_evidence(fixture())
        self.assertEqual(
            self.engine.maintenance(), {"sqlite_integrity": True, "missing_index_rows": 0}
        )

    def test_doi_presence_is_separate_from_access_status(self):
        record = self.engine.ingest_evidence(fixture(doi="10.1234/example"))
        self.assertEqual(record["doi_status"], "present")
        self.assertEqual(record["access"], "not_applicable")
        with self.assertRaises(ValidationError):
            fixture(doi="10.1234/example", access="no_doi")

    def test_frozen_benchmark_failure_and_isolation_are_visible(self):
        spec = json.loads(SPEC.read_text(encoding="utf-8-sig"))
        self.engine.close()
        self.engine = Engine(self.path, owner="benchmark-owner")
        load_fixture(self.engine, self.path, spec)
        result = evaluate(self.engine, spec)
        for mode in result.values():
            queries = {row["id"]: row for row in mode["queries"]}
            self.assertFalse(queries["Q03-paraphrase-failure"]["hit"])
            self.assertTrue(queries["Q08-private-isolation"]["abstained"])
            self.assertEqual(mode["summary"]["private_leakage"], 0)
            self.assertEqual(mode["summary"]["citation_validity"], 1)
        lexical = {row["id"]: row for row in result["lexical"]["queries"]}
        graph = {row["id"]: row for row in result["relationship"]["queries"]}
        self.assertFalse(lexical["Q04-relation-only"]["hit"])
        self.assertTrue(graph["Q04-relation-only"]["hit"])

    def test_closed_loop_restarts_and_changes_scripted_decision(self):
        result = closed_loop(Path(self.directory.name) / "loop.sqlite3")
        self.assertEqual(result["before_restart"], result["after_restart"])
        self.assertEqual(result["after_feedback"], "pause_for_review")
        self.assertTrue(result["history_preserved"])


if __name__ == "__main__":
    unittest.main()
