"""Opt-in owner-scoped neural retrieval; inference never downloads model files."""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path
from typing import Protocol

import numpy as np

from .engine import Engine

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_FILES = {
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "config.json": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
    "README.md": "dcd602d2fd35c203a247304a06fec6654a12f7941b739f9221a064fe8dc3b7f0",
}
MODES = ("lexical", "lexical_graph", "lexical_exact", "dense", "hybrid_rrf", "hybrid_exact")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_model(directory: str | Path) -> dict:
    """Explicit opt-in provisioning from one pinned public model repository."""
    directory = Path(directory)
    for name, expected in MODEL_FILES.items():
        path = directory / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
            with urllib.request.urlopen(url, timeout=120) as response:
                data = response.read(100_000_001)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"download integrity mismatch: {name}")
            path.write_bytes(data)
        if sha256(path) != expected:
            raise ValueError(f"model integrity mismatch: {name}")
    return model_manifest()


def model_manifest() -> dict:
    return {
        "model": MODEL,
        "revision": REVISION,
        "license": "Apache-2.0",
        "files_sha256": MODEL_FILES,
        "max_tokens": 256,
        "pooling": "attention-mask-weighted mean, L2 normalized",
        "backend": "ONNX CPU, sequential, one intra/inter-op thread",
    }


class Encoder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class MiniLMEncoder:
    def __init__(self, directory: str | Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        directory = Path(directory)
        for name, expected in MODEL_FILES.items():
            if sha256(directory / name) != expected:
                raise ValueError(f"model integrity mismatch: {name}")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            str(directory / "onnx/model.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        output = []
        for start in range(0, len(texts), 16):
            batch = self.tokenizer.encode_batch(texts[start : start + 16])
            inputs = {
                "input_ids": np.asarray([item.ids for item in batch], dtype=np.int64),
                "attention_mask": np.asarray(
                    [item.attention_mask for item in batch], dtype=np.int64
                ),
                "token_type_ids": np.asarray([item.type_ids for item in batch], dtype=np.int64),
            }
            names = {item.name for item in self.session.get_inputs()}
            hidden = self.session.run(None, {k: v for k, v in inputs.items() if k in names})[0]
            mask = inputs["attention_mask"][..., None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1e-9)
            pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
            output.append(pooled.astype(np.float32))
        return np.concatenate(output)


class SnapshotEncoder:
    """Replay verified public-corpus embeddings; unknown texts fail closed."""

    def __init__(self, directory: str | Path):
        directory = Path(directory)
        manifest = json.loads((directory / "embedding_manifest.json").read_text(encoding="utf-8"))
        path = directory / "embedding_snapshot.npz"
        if manifest["model"] != model_manifest() or sha256(path) != manifest["npz_sha256"]:
            raise ValueError("embedding snapshot integrity or model mismatch")
        self.vectors = {}
        with np.load(path, allow_pickle=False) as arrays:
            for group, hashes_key in (
                ("documents", "document_text_sha256"),
                ("queries", "query_text_sha256"),
            ):
                vectors = arrays[group]
                hashes = manifest[hashes_key]
                if vectors.shape != (len(hashes), 384) or not np.isfinite(vectors).all():
                    raise ValueError("invalid snapshot embedding dimensions or values")
                for text_hash, vector in zip(hashes, vectors):
                    self.vectors[text_hash] = vector.copy()

    def encode(self, texts: list[str]) -> np.ndarray:
        try:
            return np.asarray(
                [self.vectors[hashlib.sha256(text.encode()).hexdigest()] for text in texts],
                dtype=np.float32,
            ).reshape((-1, 384))
        except KeyError as exc:
            raise ValueError("text is absent from verified public embedding snapshot") from exc


def accessions(text: str) -> set[str]:
    """Normalize archive identifiers, avoiding unprefixed four-digit years."""
    result = {"PMC" + value for value in re.findall(r"\bPMC[\s:_-]*(\d+)\b", text, re.I)}
    for match in re.finditer(r"\b(?:PDB[\s:_-]*)?([0-9][A-Z0-9]{3})\b", text, re.I):
        value = match.group(1).upper()
        if any(c.isalpha() for c in value) or match.group(0).upper().startswith("PDB"):
            result.add("PDB:" + value)
    return result


def document_text(row: dict) -> str:
    return "\n".join(
        (row["title"], row.get("section", ""), " ".join(row.get("entities", [])), row["text"])
    )


def record_accessions(row: dict) -> set[str]:
    parts = [row["source_id"], *row.get("entities", [])]
    for key in ("pdb_id", "pmcid", "accession", "entry_id"):
        value = row.get("context", {}).get(key)
        if isinstance(value, str):
            parts.append(value)
    return accessions(" ".join(parts))


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    scores = {}
    for ranking in rankings:
        for rank, evidence_id in enumerate(dict.fromkeys(ranking), 1):
            scores[evidence_id] = scores.get(evidence_id, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


class Retriever:
    """Snapshot of authoritative visible records; rebuild after new ingestion.

    The trusted application supplies an Engine and candidate IDs. Records from
    another owner are discarded before document encoding and dense scoring.
    """

    def __init__(self, engine: Engine, records: list[dict], encoder: Encoder):
        self.engine = engine
        self.encoder = encoder
        self.records = {}
        for supplied in records:
            row = engine.get_evidence(supplied["evidence_id"])
            if row is not None:
                self.records[row["evidence_id"]] = row
        self.ids = sorted(self.records)
        self.documents = [document_text(self.records[eid]) for eid in self.ids]
        self.vectors = encoder.encode(self.documents)
        if self.vectors.ndim != 2 or len(self.vectors) != len(self.ids):
            raise ValueError("encoder must return one vector per visible document")
        if not np.isfinite(self.vectors).all():
            raise ValueError("encoder returned nonfinite vectors")

    def query(self, text: str, mode: str = "hybrid_rrf", top_k: int = 3) -> list[dict]:
        if mode not in MODES:
            raise ValueError(f"unknown retrieval mode: {mode}")
        if type(top_k) is not int or not 1 <= top_k <= 50:
            raise ValueError("top_k must be an integer in [1,50]")
        if not isinstance(text, str) or len(text) > 2000:
            raise ValueError("query must be text of at most 2000 characters")
        if not text.strip() or not self.ids:
            return []
        wanted = accessions(text) if mode.endswith("_exact") else set()
        matching = {
            eid for eid in self.ids if wanted.intersection(record_accessions(self.records[eid]))
        }
        if mode in ("lexical", "lexical_graph", "lexical_exact"):
            # Snapshot visibility also bounds lexical candidates if new evidence was ingested.
            rows = self.engine.query(text, top_k=50, relationships=mode == "lexical_graph")
            rows = [row for row in rows if row["evidence_id"] in self.records]
            if mode == "lexical_exact" and matching:
                rows = [row for row in rows if row["evidence_id"] in matching]
                seen = {row["evidence_id"] for row in rows}
                rows.extend(
                    {**self.records[eid], "retrieval_score": None, "retrieval_path": [eid]}
                    for eid in sorted(matching - seen)
                )
            return rows[:top_k]
        query_vector = self.encoder.encode([text])
        if query_vector.shape != (1, self.vectors.shape[1]) or not np.isfinite(query_vector).all():
            raise ValueError("invalid query embedding")
        scores = self.vectors @ query_vector[0]
        dense = sorted(zip(self.ids, scores.tolist()), key=lambda pair: (-pair[1], pair[0]))[:50]
        if mode == "dense":
            ranked = dense
        else:
            lexical = [
                row["evidence_id"]
                for row in self.engine.query(text, top_k=50)
                if row["evidence_id"] in self.records
            ]
            ranked = reciprocal_rank_fusion([lexical, [eid for eid, _ in dense]])
            if mode == "hybrid_exact":
                if matching:
                    ranked = [item for item in ranked if item[0] in matching]
                    ranked.extend(
                        (eid, 0.0) for eid in sorted(matching - {eid for eid, _ in ranked})
                    )
        return [
            {
                **self.records[eid],
                "retrieval_score": score,
                "retrieval_mode": mode,
                "retrieval_path": [eid],
            }
            for eid, score in ranked[:top_k]
        ]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Explicitly provision the pinned local encoder")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare_model(args.directory), indent=2))
