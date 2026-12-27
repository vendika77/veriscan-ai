"""Only generated pixels, artificial labels and artificial scores."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from pydantic import ValidationError
from veriscan.benchmark import (
    DatasetManifest, BenchmarkError, Observation, classification_metrics,
    latency_summary, subgroup_metrics, read_dataset, preflight, evaluate, main,
    validate_threshold,
)
from test_model import HAS_ONNX


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "dataset.local.json"
        self.data = dict(schema_version=1, dataset_id="synthetic", version="1", synthetic=True,
                         sources=[], samples=[])
        for idx, (split, label) in enumerate(
                [(s, l) for s in ("validation", "test") for l in ("real", "ai")]):
            source = f"source-{idx}"
            self.data["sources"].append(dict(id=source, provenance="Generated test pixels",
                                            rights="Synthetic fixture", authorized=True))
            buf = io.BytesIO()
            with Image.new("RGB", (16, 16), (idx * 40, 30, 0)) as image:
                image.save(buf, format="PNG")
            blob = buf.getvalue()
            name = f"sample-{idx}.png"
            (self.root / name).write_bytes(blob)
            self.data["samples"].append(dict(
                path=name, sha256=hashlib.sha256(blob).hexdigest(), label=label,
                split=split, source_id=source, condition="original",
                generator_family=f"family-{idx}" if label == "ai" else None))
        self.path.write_text(json.dumps(self.data))

    def test_manifest_and_preflight(self):
        manifest, root, digest = read_dataset(self.path)
        self.assertEqual(digest, hashlib.sha256(self.path.read_bytes()).hexdigest())
        preflight(manifest, root)
        self.assertEqual(len(manifest.samples), 4)

    def test_invalid_manifest_contracts(self):
        mutations = [
            lambda d: d.update(schema_version=2),
            lambda d: d.update(schema_version=True),
            lambda d: d["sources"][0].update(authorized=False),
            lambda d: d["sources"][0].update(authorized=1),
            lambda d: d["samples"][0].update(path="../secret.png"),
            lambda d: d["samples"][0].update(path="/tmp/x.png"),
            lambda d: d["samples"][0].update(path="https://example.invalid/x"),
            lambda d: d["samples"][0].update(source_id="missing"),
            lambda d: d["samples"][2].update(source_id="source-0"),
            lambda d: d["samples"][3].update(generator_family="family-1"),
            lambda d: d["samples"][3].update(generator_family="FAMILY-1"),
            lambda d: d["samples"][2].update(sha256=d["samples"][0]["sha256"]),
            lambda d: d["samples"][2].update(path=d["samples"][0]["path"]),
            lambda d: d["samples"][1].update(generator_family=None),
            lambda d: d["samples"].pop(),
            lambda d: d.update(unknown=True),
        ]
        for index, mutate in enumerate(mutations):
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.subTest(index=index), self.assertRaises(ValidationError):
                DatasetManifest.model_validate(data)

    def test_hash_checked_even_for_held_out_split(self):
        (self.root / "sample-3.png").write_bytes(b"changed")
        detector = Mock()
        with self.assertRaisesRegex(BenchmarkError, "SHA-256"):
            evaluate(detector, DatasetManifest.model_validate(self.data), self.root,
                     split="validation", threshold=.5)
        detector.analyze.assert_not_called()

    def test_symlink_rejected(self):
        path = self.root / "sample-0.png"
        other = self.root / "other.png"
        path.rename(other)
        path.symlink_to(other)
        with self.assertRaisesRegex(BenchmarkError, "symlinks"):
            preflight(DatasetManifest.model_validate(self.data), self.root)

    def test_threshold_validation(self):
        for threshold in (0, 1, float("nan"), float("inf"), True, -1):
            with self.subTest(threshold=threshold), self.assertRaises(BenchmarkError):
                validate_threshold(threshold)

    def test_known_confusion_matrix_and_metrics(self):
        rows = [Observation(label, score, latency, "original", family)
                for label, score, latency, family in (
                    ("real", .1, 1, None), ("real", .5, 2, None),
                    ("ai", .4, 3, "fixture"), ("ai", .9, 4, "fixture"),
                    ("ai", None, None, "fixture"))]
        result = classification_metrics(rows, .5)
        self.assertEqual(result["confusion_matrix"]["matrix"], [[1, 1], [1, 1]])
        self.assertEqual(result["coverage"], .8)
        self.assertEqual(result["failed_by_label"], {"real": 0, "ai": 1})
        for value in result["metrics"].values():
            self.assertEqual(value, .5)
        self.assertEqual(latency_summary(rows), dict(count=4, mean_ms=2.5, median_ms=2.5,
                                                     p95_ms=4, min_ms=1, max_ms=4))
        groups = subgroup_metrics(rows, .5)
        self.assertIsNone(groups["ai_generator_family"][0]["metrics"]["false_positive_rate"])
        self.assertIsNone(classification_metrics([], .5)["metrics"]["f1"])
        self.assertIsNone(latency_summary([])["p95_ms"])

    def test_inference_failures_not_classified(self):
        detector = Mock()
        detector.analyze.side_effect = [
            dict(status="uncalibrated", score=float("nan")), RuntimeError("private details")]
        rows = evaluate(detector, DatasetManifest.model_validate(self.data), self.root,
                        split="test", threshold=.5, warmup=0)
        result = classification_metrics(rows, .5)
        self.assertEqual(result["failed"], 2)
        self.assertEqual(result["confusion_matrix"]["matrix"], [[0, 0], [0, 0]])
        self.assertIsNone(result["metrics"]["accuracy"])

    def test_warmup_and_split_isolation(self):
        detector = Mock()
        detector.analyze.return_value = dict(status="uncalibrated", score=.5)
        rows = evaluate(detector, DatasetManifest.model_validate(self.data), self.root,
                        split="validation", threshold=.5, warmup=2)
        self.assertEqual(detector.analyze.call_count, 4)
        self.assertEqual(len(rows), 2)
        self.assertEqual(classification_metrics(rows, .5)["confusion_matrix"]["matrix"], [[0, 1], [0, 1]])
        self.assertEqual(latency_summary(rows)["count"], 2)

    def test_corrupt_image_counted_or_warmup_aborted(self):
        blob = b"not an image"
        (self.root / "sample-0.png").write_bytes(blob)
        self.data["samples"][0]["sha256"] = hashlib.sha256(blob).hexdigest()
        manifest = DatasetManifest.model_validate(self.data)
        detector = Mock()
        detector.analyze.return_value = dict(status="uncalibrated", score=.8)
        rows = evaluate(detector, manifest, self.root, split="validation", threshold=.5, warmup=0)
        self.assertEqual(classification_metrics(rows, .5)["failed"], 1)
        with self.assertRaisesRegex(BenchmarkError, "Warmup image"):
            evaluate(detector, manifest, self.root, split="validation", threshold=.5, warmup=1)

    def args(self, split="validation"):
        return ["--dataset-manifest", str(self.path), "--model-manifest",
                str(self.root / "model.local.json"), "--split", split, "--threshold", ".5",
                "--output", str(self.root / "result.json")]

    def test_cli_refuses_unfrozen_test_and_existing_output(self):
        self.assertEqual(main(self.args("test")), 2)
        output = self.root / "result.json"
        output.write_text("keep")
        self.assertEqual(main(self.args()), 2)
        self.assertEqual(output.read_text(), "keep")

    def test_incomplete_report_excludes_failed_scores_and_private_paths(self):
        from test_model import manifest
        from veriscan.engines.model import ModelManifest
        detector = Mock()
        detector.config = ModelManifest.model_validate(manifest())
        detector.analyze.side_effect = [dict(status="uncalibrated", score=.3),
                                        RuntimeError("private path")]
        with patch("veriscan.benchmark.LocalOnnxDetector", return_value=detector):
            self.assertEqual(main(self.args() + ["--warmup", "0"]), 2)
        raw = (self.root / "result.json").read_text()
        report = json.loads(raw)
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["purpose"], "synthetic_fixture_only")
        self.assertEqual(report["results"]["coverage"], .5)
        self.assertEqual(report["results"]["confusion_matrix"]["matrix"], [[1, 0], [0, 0]])
        self.assertNotIn("private path", raw)
        self.assertNotIn("sample-0.png", raw)
        self.assertNotIn(str(self.root), raw)

    @unittest.skipUnless(HAS_ONNX, "Optional ONNX/ORT dependencies not installed")
    def test_real_onnx_cli_synthetic_fixture(self):
        from test_model import manifest, RealOnnxFixtureTests
        blob = RealOnnxFixtureTests().graph().SerializeToString()
        (self.root / "fixture.onnx").write_bytes(blob)
        (self.root / "model.local.json").write_text(json.dumps(manifest(blob)))
        self.assertEqual(main(self.args("test") + ["--confirm-frozen-threshold"]), 0)
        report = json.loads((self.root / "result.json").read_text())
        self.assertEqual(report["purpose"], "synthetic_fixture_only")
        self.assertEqual(report["results"]["evaluated"], 2)
        self.assertEqual(report["latency"]["count"], 2)
        self.assertEqual(report["model"]["sha256"], hashlib.sha256(blob).hexdigest())
        self.assertNotIn("sample-0.png", json.dumps(report))
        self.assertNotIn(str(self.root), json.dumps(report))
