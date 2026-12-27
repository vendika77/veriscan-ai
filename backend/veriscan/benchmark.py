"""Offline evaluation CLI for manually authorized, source-separated datasets.

No download, network inference, threshold tuning or per-image report. All real
runs use the same reviewed local ONNX detector as the application.
"""
import argparse
from dataclasses import dataclass
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import statistics
import sys
from time import perf_counter_ns
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from .engines.image import inspect_image
from .engines.model import LocalOnnxDetector

BENCHMARK_VERSION = "1.0.0"
MAX_MANIFEST_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_SAMPLES = 10_000
Label = Literal["real", "ai"]
Split = Literal["train", "validation", "test"]
Condition = Literal["original", "compressed", "resized", "screenshot", "mixed", "other"]
SAFE_ID = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}$"
HEX = r"^[a-f0-9]{64}$"


class BenchmarkError(ValueError):
    """Safe error message (never raw paths, metadata or model exceptions)."""


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Source(StrictRecord):
    id: str = Field(pattern=SAFE_ID)
    provenance: str = Field(min_length=1, max_length=500)
    rights: str = Field(min_length=1, max_length=300)
    authorized: Literal[True]

    @field_validator("authorized", mode="before")
    @classmethod
    def review_attestation(cls, value):
        if type(value) is not bool or value is not True:
            raise ValueError("Source authorization must be explicit")
        return value


class Sample(StrictRecord):
    path: str = Field(min_length=1, max_length=300)
    sha256: str = Field(pattern=HEX)
    label: Label
    split: Split
    source_id: str = Field(pattern=SAFE_ID)
    generator_family: str | None = Field(default=None, pattern=SAFE_ID)
    condition: Condition

    @field_validator("path")
    @classmethod
    def relative_path(cls, value):
        # Use canonical POSIX relative paths, no URLs/drives, traversal, or controls.
        p = PurePosixPath(value)
        if (p.is_absolute() or str(p) != value or value in (".", "..")
                or ".." in p.parts or "\\" in value or ":" in value
                or any(ord(c) < 32 or ord(c) == 127 for c in value)):
            raise ValueError("Expected canonical relative local path")
        return value

    @model_validator(mode="after")
    def require_generator(self):
        if (self.label == "ai") != (self.generator_family is not None):
            raise ValueError("AI rows require generator family; real rows must omit it")
        return self


class DatasetManifest(StrictRecord):
    schema_version: Literal[1]
    dataset_id: str = Field(pattern=SAFE_ID)
    version: str = Field(pattern=SAFE_ID)
    synthetic: bool
    sources: list[Source] = Field(min_length=1, max_length=MAX_SAMPLES)
    samples: list[Sample] = Field(min_length=2, max_length=MAX_SAMPLES)

    @field_validator("schema_version", mode="before")
    @classmethod
    def schema_integer(cls, value):
        if type(value) is not int:
            raise ValueError("Schema version must be an integer")
        return value

    @model_validator(mode="after")
    def split_integrity(self):
        sources = {s.id for s in self.sources}
        if len({s.id.casefold() for s in self.sources}) != len(self.sources):
            raise ValueError("Duplicate source identifier")
        hashes, paths = set(), set()
        source_splits, family_splits = {}, {}
        label_sets = {"validation": set(), "test": set()}
        for row in self.samples:
            if row.source_id not in sources:
                raise ValueError("Unknown source identifier")
            if row.sha256 in hashes or row.path in paths:
                raise ValueError("Duplicate sample bytes or path")
            hashes.add(row.sha256)
            paths.add(row.path)
            for key, groups in ((row.source_id, source_splits),
                                (row.generator_family, family_splits)):
                if key is not None and groups.setdefault(key.casefold(), row.split) != row.split:
                    raise ValueError("Source or generator family crosses dataset splits")
            if row.split in label_sets:
                label_sets[row.split].add(row.label)
        if any(labels != {"real", "ai"} for labels in label_sets.values()):
            raise ValueError("Validation and test splits must each include both classes")
        return self


def read_dataset(path: Path) -> tuple[DatasetManifest, Path, str]:
    try:
        resolved = path.expanduser().resolve(strict=True)
        if not resolved.is_file():
            raise BenchmarkError("Dataset manifest must be a regular local file")
        with resolved.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST_BYTES + 1)
        if len(raw) > MAX_MANIFEST_BYTES:
            raise BenchmarkError("Dataset manifest exceeds byte limit")
        return DatasetManifest.model_validate_json(raw), resolved.parent, hashlib.sha256(raw).hexdigest()
    except (ValidationError, OSError, RuntimeError):
        raise BenchmarkError("Invalid or unavailable dataset manifest") from None


def read_sample(root: Path, sample: Sample) -> bytes:
    """Validate path containment, regular file, bounded bytes and exact hash."""
    try:
        root = root.resolve(strict=True)
        candidate = root
        for part in PurePosixPath(sample.path).parts:
            candidate = candidate / part
            if candidate.is_symlink():
                raise BenchmarkError("Dataset symlinks are not allowed")
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise BenchmarkError("Sample must be a regular file within the dataset directory")
        with resolved.open("rb") as stream:
            blob = stream.read(MAX_IMAGE_BYTES + 1)
        if not blob or len(blob) > MAX_IMAGE_BYTES:
            raise BenchmarkError("Sample is empty or exceeds image byte limit")
        if hashlib.sha256(blob).hexdigest() != sample.sha256:
            raise BenchmarkError("Sample SHA-256 mismatch")
        return blob
    except (OSError, RuntimeError):
        raise BenchmarkError("Dataset sample unavailable") from None


def preflight(manifest: DatasetManifest, root: Path) -> None:
    # Verify declared hashes across *all* splits, not just the one evaluated.
    # This ensures exact duplicates cannot be hidden by false hash declarations.
    for sample in manifest.samples:
        read_sample(root, sample)


def validate_threshold(value: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value < 1:
        raise BenchmarkError("Threshold must be finite and strictly between 0 and 1")
    return float(value)


@dataclass(frozen=True)
class Observation:
    label: Label
    score: float | None
    latency_ms: float | None
    condition: Condition
    generator_family: str | None


def ratio(n: int, d: int) -> float | None:
    return n / d if d else None


def classification_metrics(rows: list[Observation], threshold: float) -> dict:
    threshold = validate_threshold(threshold)
    tn = fp = fn = tp = failed_real = failed_ai = 0
    for row in rows:
        if row.score is None:
            if row.label == "real":
                failed_real += 1
            else:
                failed_ai += 1
            continue
        if type(row.score) not in (int, float) or not math.isfinite(row.score) or not 0 <= row.score <= 1:
            raise BenchmarkError("Invalid raw score in metric input")
        positive = row.score >= threshold
        if row.label == "ai":
            tp += int(positive)
            fn += int(not positive)
        else:
            fp += int(positive)
            tn += int(not positive)
    evaluated = tp + tn + fp + fn
    return {
        "samples": len(rows), "evaluated": evaluated,
        "failed": failed_real + failed_ai,
        "failed_by_label": {"real": failed_real, "ai": failed_ai},
        "label_counts": {"real": tn + fp + failed_real, "ai": tp + fn + failed_ai},
        "coverage": ratio(evaluated, len(rows)),
        "confusion_matrix": {"labels": ["real", "ai"], "rows": "actual",
                             "columns": "predicted", "matrix": [[tn, fp], [fn, tp]],
                             "tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "metrics": {"accuracy": ratio(tp + tn, evaluated), "precision": ratio(tp, tp + fp),
                    "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn),
                    "false_positive_rate": ratio(fp, fp + tn),
                    "false_negative_rate": ratio(fn, fn + tp),
                    "specificity": ratio(tn, tn + fp)},
    }


def latency_summary(rows: list[Observation]) -> dict:
    values = sorted(row.latency_ms for row in rows if row.score is not None and row.latency_ms is not None)
    if not values:
        return {"count": 0, "mean_ms": None, "median_ms": None, "p95_ms": None,
                "min_ms": None, "max_ms": None}
    # Nearest-rank percentile, including small-sample behavior.
    return {"count": len(values), "mean_ms": statistics.mean(values),
            "median_ms": statistics.median(values), "p95_ms": values[math.ceil(.95 * len(values)) - 1],
            "min_ms": values[0], "max_ms": values[-1]}


def subgroup_metrics(rows: list[Observation], threshold: float) -> dict:
    conditions, families = {}, {}
    for row in rows:
        conditions.setdefault(row.condition, []).append(row)
        if row.generator_family is not None:
            families.setdefault(row.generator_family.casefold(), []).append(row)
    return {
        "condition": [dict(group=key, **classification_metrics(group, threshold))
                      for key, group in sorted(conditions.items())],
        "ai_generator_family": [dict(group=key, **classification_metrics(group, threshold))
                                for key, group in sorted(families.items())],
    }


def checked_score(detector, image) -> float:
    result = detector.analyze(image)
    if not isinstance(result, dict) or result.get("status") != "uncalibrated":
        raise BenchmarkError("Model did not return an uncalibrated score")
    score = result.get("score")
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise BenchmarkError("Model returned invalid raw score")
    return float(score)


def evaluate(detector, manifest: DatasetManifest, root: Path, *, split: Literal["validation", "test"],
             threshold: float, warmup: int = 1) -> list[Observation]:
    threshold = validate_threshold(threshold)
    if split not in ("validation", "test") or type(warmup) is not int or not 0 <= warmup <= 10:
        raise BenchmarkError("Invalid split or warmup count")
    preflight(manifest, root)
    samples = [sample for sample in manifest.samples if sample.split == split]
    observations = []
    for index, sample in enumerate(samples):
        # Recheck exact bytes right before decode, independent of preflight.
        blob = read_sample(root, sample)
        try:
            _, image = inspect_image(blob)
        except Exception:
            if index == 0 and warmup:
                raise BenchmarkError("Warmup image decode failed; benchmark aborted") from None
            # A corrupt sample is a failure, never a negative prediction.
            observations.append(Observation(sample.label, None, None, sample.condition, sample.generator_family))
            continue
        try:
            if index == 0:
                try:
                    for _ in range(warmup):
                        checked_score(detector, image)
                except Exception:
                    raise BenchmarkError("Warmup failed; benchmark aborted") from None
            start = perf_counter_ns()
            try:
                score = checked_score(detector, image)
                elapsed_ms = (perf_counter_ns() - start) / 1_000_000
            except Exception:
                score, elapsed_ms = None, None
            observations.append(Observation(sample.label, score, elapsed_ms, sample.condition, sample.generator_family))
        finally:
            image.close()
    return observations


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def make_report(detector: LocalOnnxDetector, manifest: DatasetManifest, manifest_hash: str,
                rows: list[Observation], *, split: str, threshold: float, warmup: int,
                model_load_ms: float, hardware_label: str | None = None) -> dict:
    cfg = detector.config
    results = classification_metrics(rows, threshold)
    return {
        "benchmark_version": BENCHMARK_VERSION,
        "status": "incomplete" if results["failed"] else "completed",
        "purpose": "synthetic_fixture_only" if manifest.synthetic else "experimental_model_evaluation",
        "qualification": "Raw-score threshold metrics only; not calibrated probabilities or proof of image authenticity. "
                         "Metrics use successful predictions only; incomplete results must not be treated as a release gate.",
        "dataset": {"id": manifest.dataset_id, "version": manifest.version, "schema_version": 1,
                    "manifest_sha256": manifest_hash, "synthetic": manifest.synthetic,
                    "split_counts": {s: sum(row.split == s for row in manifest.samples)
                                     for s in ("train", "validation", "test")}},
        "model": {"id": cfg.id, "version": cfg.version, "revision": cfg.revision,
                  "sha256": cfg.sha256, "manifest_contract_sha256": hashlib.sha256(
                      json.dumps(cfg.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
                  ).hexdigest(),
                  "preprocess": cfg.preprocess, "width": cfg.width, "height": cfg.height,
                  "labels": cfg.labels, "opset": cfg.opset, "provider": "CPUExecutionProvider"},
        "evaluation": {"split": split, "threshold": threshold, "positive_class": "ai",
                       "threshold_rule": "score >= threshold", "threshold_tuned_by_runner": False,
                       "warmup": warmup, "metric_scope": "successful_predictions_only"},
        "results": results, "subgroups": subgroup_metrics(rows, threshold),
        "latency": {"model_initialization_ms": model_load_ms,
                    "scope": "successful prediction preprocessing + inference + raw score; excludes file I/O, decode, warmup",
                    **latency_summary(rows)},
        "environment": {"python": platform.python_version(), "system": platform.system(),
                        "machine": platform.machine(), "logical_cpu_count": os.cpu_count(),
                        "hardware_label": hardware_label, "onnxruntime": package_version("onnxruntime"),
                        "onnx": package_version("onnx"), "numpy": package_version("numpy"),
                        "pillow": package_version("Pillow")},
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Local, uncalibrated image benchmark; no network or downloads")
    parser.add_argument("--dataset-manifest", type=Path, required=True)
    parser.add_argument("--model-manifest", type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test"), required=True)
    parser.add_argument("--threshold", type=float, required=True, help="Explicit raw score cutoff; not tuned")
    parser.add_argument("--confirm-frozen-threshold", action="store_true",
                        help="Attest threshold was frozen before held-out test")
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--hardware-label", help="Optional non-identifying CPU model label")
    parser.add_argument("--output", type=Path, required=True, help="New local JSON report file, outside Git")
    args = parser.parse_args(argv)
    try:
        threshold = validate_threshold(args.threshold)
        if not 0 <= args.warmup <= 10:
            raise BenchmarkError("Warmup must be between 0 and 10")
        if args.split == "test" and not args.confirm_frozen_threshold:
            raise BenchmarkError("Held-out test requires a frozen threshold attestation")
        if args.hardware_label and (len(args.hardware_label) > 100 or
                                    any(ord(c) < 32 for c in args.hardware_label)):
            raise BenchmarkError("Invalid hardware label")
        if args.output.exists() or args.output.is_symlink():
            raise BenchmarkError("Output must be a new file; refusing to overwrite")
        manifest, root, manifest_hash = read_dataset(args.dataset_manifest)
        start = perf_counter_ns()
        try:
            detector = LocalOnnxDetector(str(args.model_manifest))
        except Exception:
            raise BenchmarkError("Reviewed local model could not initialize") from None
        model_load_ms = (perf_counter_ns() - start) / 1_000_000
        rows = evaluate(detector, manifest, root, split=args.split, threshold=threshold, warmup=args.warmup)
        report = make_report(detector, manifest, manifest_hash, rows, split=args.split, threshold=threshold,
                             warmup=args.warmup, model_load_ms=model_load_ms, hardware_label=args.hardware_label)
        # Exclusive creation, restrictive permissions. No per-image paths/scores or pixels.
        with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w",
                       encoding="utf-8") as out:
            json.dump(report, out, indent=2, allow_nan=False)
            out.write("\n")
        print("Benchmark report created." if report["status"] == "completed"
              else "Incomplete benchmark report created; failed samples excluded from metrics.")
        return 0 if report["status"] == "completed" else 2
    except BenchmarkError as exc:
        print(f"Benchmark failed: {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("Benchmark failed: unable to create local report", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
