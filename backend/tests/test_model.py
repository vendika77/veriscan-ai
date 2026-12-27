"""Synthetic model contracts. No downloaded weights or user images."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from PIL import Image
from fastapi.testclient import TestClient
from pydantic import ValidationError

from veriscan.engines.model import (
    ModelManifest, LocalOnnxDetector, UnavailableDetector, UnconfiguredDetector,
    load_detector, prepare_input, read_manifest, read_verified_model, validate_onnx_graph,
)
from veriscan.main import app
from test_scan import png

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_ONNX = all(importlib.util.find_spec(n) is not None for n in ("numpy", "onnx", "onnxruntime"))


def manifest(blob=b"synthetic fixture only", **changes):
    cfg = dict(schema_version=2, id="synthetic-test", version="1",
               revision="1" * 40, license="Apache-2.0",
               source="https://example.invalid/synthetic-test",
               license_reviewed=True, contract_reviewed=True,
               benchmark_status="not_evaluated", file="fixture.onnx",
               sha256=hashlib.sha256(blob).hexdigest(), width=16, height=16,
               preprocess="rgb_bilinear_0_1", labels=["real", "ai"],
               input_name="pixels", output_name="logits", opset=17)
    cfg.update(changes)
    return cfg


class ManifestTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "manifest.json"
        self.blob = b"synthetic fixture only"
        (self.root / "fixture.onnx").write_bytes(self.blob)
        self.path.write_text(json.dumps(manifest(self.blob)))

    def test_valid_manifest_and_hash(self):
        cfg, directory = read_manifest(str(self.path))
        self.assertEqual(read_verified_model(cfg, directory), self.blob)

    def test_reject_manifest_contract_failures(self):
        for changes in (
            {"schema_version": 1}, {"license": "unknown"}, {"license_reviewed": False},
            {"contract_reviewed": False}, {"license_reviewed": 1}, {"revision": "main"}, {"sha256": "placeholder"},
            {"width": 0}, {"height": True}, {"labels": ["ai", "ai"]},
            {"labels": ["fake", "real"]}, {"source": "http://example.invalid"},
            {"source": "https://name:pass@example.invalid"}, {"file": "../outside.onnx"},
            {"file": "sub/file.onnx"}, {"preprocess": "guess"},
            {"preprocess": "rgb_center_crop_bilinear_0_1", "height": 32},
            {"benchmark_status": "calibrated"}, {"extra": "ignored?"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                ModelManifest.model_validate(manifest(**changes))

    def test_reject_checksum_before_parsing(self):
        (self.root / "fixture.onnx").write_bytes(b"different bytes")
        with patch("veriscan.engines.model.validate_onnx_graph") as inspect:
            with self.assertRaisesRegex(ValueError, "checksum"):
                LocalOnnxDetector(str(self.path))
            inspect.assert_not_called()

    def test_reject_symlink(self):
        path = self.root / "fixture.onnx"
        path.unlink()
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "fixture.onnx"
            outside.write_bytes(self.blob)
            path.symlink_to(outside)
            cfg, directory = read_manifest(str(self.path))
            with self.assertRaisesRegex(ValueError, "symlink"):
                read_verified_model(cfg, directory)

    def test_reject_model_byte_limit(self):
        cfg, directory = read_manifest(str(self.path))
        with patch("veriscan.engines.model.MAX_MODEL_BYTES", 5):
            with self.assertRaisesRegex(ValueError, "size limit"):
                read_verified_model(cfg, directory)

    def test_reject_manifest_byte_limit(self):
        with patch("veriscan.engines.model.MAX_MANIFEST_BYTES", 5):
            with self.assertRaisesRegex(ValueError, "byte limit"):
                read_manifest(str(self.path))

    def test_invalid_config_does_not_break_file_evidence(self):
        self.path.write_text("{}")
        with patch.dict(os.environ, {"VERISCAN_MODEL_MANIFEST": str(self.path)}):
            with TestClient(app, base_url="http://127.0.0.1") as client:
                health = client.get("/health").json()
                self.assertFalse(health["model_configured"])
                self.assertEqual(health["model_status"], "error")
                r = client.post("/v1/scan/image", content=png(), headers={"Content-Type": "image/png"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["verdict"], "inconclusive")
        self.assertEqual(r.json()["detection"]["status"], "error")
        self.assertIsNone(r.json()["detection"]["score"])
        self.assertNotIn(str(self.root), r.text)

    def test_unconfigured_and_unavailable(self):
        self.assertIsInstance(load_detector(None), UnconfiguredDetector)
        self.assertIsInstance(load_detector(str(self.root / "missing.json")), UnavailableDetector)


@unittest.skipUnless(HAS_NUMPY, "Optional numpy dependency not installed")
class PreprocessingTests(unittest.TestCase):
    def test_resize_profiles_dtype_shape_range_channel_order(self):
        import numpy as np
        with Image.new("RGB", (20, 12), (255, 128, 0)) as img:
            for profile in ("rgb_bilinear_0_1", "rgb_bilinear_minus1_1",
                            "rgb_center_crop_bilinear_0_1"):
                with self.subTest(profile=profile):
                    cfg = ModelManifest.model_validate(manifest(preprocess=profile))
                    result = prepare_input(img, cfg)
                    self.assertEqual(result.shape, (1, 3, 16, 16))
                    self.assertEqual(result.dtype, np.float32)
                    self.assertTrue(result.flags.c_contiguous)
                    expected = np.array([1, 128 / 255, 0], dtype=np.float32)
                    if profile == "rgb_bilinear_minus1_1":
                        expected = expected * 2 - 1
                    np.testing.assert_allclose(result[0, :, 0, 0], expected, atol=1e-6)

    def test_center_crop_not_stretch(self):
        import numpy as np
        with Image.new("RGB", (32, 16), "red") as img:
            img.paste("blue", (8, 0, 24, 16))
            cfg = ModelManifest.model_validate(manifest(preprocess="rgb_center_crop_bilinear_0_1"))
            result = prepare_input(img, cfg)
            np.testing.assert_array_equal(result[0, 2], np.ones((16, 16), dtype=np.float32))
            self.assertEqual(result[0, 0].max(), 0)


@unittest.skipUnless(HAS_NUMPY, "Optional numpy dependency not installed")
class RuntimeContractTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.blob = b"synthetic fixture only"
        self.path = self.root / "manifest.json"
        (self.root / "fixture.onnx").write_bytes(self.blob)
        self.path.write_text(json.dumps(manifest(self.blob)))
        self.session = Mock()
        self.session.get_providers.return_value = ["CPUExecutionProvider"]
        self.session.get_inputs.return_value = [SimpleNamespace(name="pixels", type="tensor(float)", shape=["batch", 3, 16, 16])]
        self.session.get_outputs.return_value = [SimpleNamespace(name="logits", type="tensor(float)", shape=["batch", 2])]
        self.session.run.return_value = [np.array([[0, 2]], dtype=np.float32)]
        self.runtime = SimpleNamespace(disable_telemetry_events=Mock(), SessionOptions=SimpleNamespace,
                                       ExecutionMode=SimpleNamespace(ORT_SEQUENTIAL="seq"),
                                       InferenceSession=Mock(return_value=self.session))

    def make_detector(self):
        with patch.dict("sys.modules", {"onnxruntime": self.runtime}), patch(
                "veriscan.engines.model.validate_onnx_graph") as validate:
            detector = LocalOnnxDetector(str(self.path))
            validate.assert_called_once()
        return detector

    def test_verified_bytes_cpu_only_no_telemetry(self):
        detector = self.make_detector()
        args, kwargs = self.runtime.InferenceSession.call_args
        self.assertEqual(args, (self.blob,))
        self.assertEqual(kwargs["providers"], ["CPUExecutionProvider"])
        self.runtime.disable_telemetry_events.assert_called_once()
        with Image.new("RGB", (16, 16), "red") as img:
            result = detector.analyze(img)
        self.assertEqual(result["status"], "uncalibrated")
        self.assertAlmostEqual(result["score"], .8807970779)
        self.assertEqual(self.session.run.call_args.args[0], ["logits"])

    def test_reject_contract_mismatch(self):
        for field, value in (("name", "wrong"), ("type", "tensor(int8)"), ("shape", [1, 3, 17, 16])):
            with self.subTest(field=field, value=value):
                node = self.session.get_inputs.return_value[0]
                old = getattr(node, field)
                setattr(node, field, value)
                try:
                    with self.assertRaisesRegex(ValueError, "input contract"):
                        self.make_detector()
                finally:
                    setattr(node, field, old)

    def test_reject_non_cpu_provider(self):
        self.session.get_providers.return_value = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        with self.assertRaisesRegex(ValueError, "CPU"):
            self.make_detector()

    def test_reject_invalid_output(self):
        import numpy as np
        detector = self.make_detector()
        with Image.new("RGB", (16, 16)) as img:
            for output in (np.array([[0, float("nan")]], dtype=np.float32),
                           np.array([[0, 1, 2]], dtype=np.float32),
                           np.array([[0, 1]], dtype=np.int64)):
                with self.subTest(output=output):
                    self.session.run.return_value = [output]
                    with self.assertRaises(ValueError):
                        detector.analyze(img)

    def test_label_order_controls_score(self):
        self.path.write_text(json.dumps(manifest(self.blob, labels=["ai", "real"])))
        detector = self.make_detector()
        with Image.new("RGB", (16, 16)) as img:
            self.assertAlmostEqual(detector.analyze(img)["score"], .1192029220)


class OptionalDependencyGate(unittest.TestCase):
    def test_onnx_ci_dependencies_present(self):
        if os.environ.get("VERISCAN_REQUIRE_ONNX_TESTS") == "1":
            self.assertTrue(HAS_ONNX, "The dedicated CI job must install actual ONNX dependencies")


@unittest.skipUnless(HAS_ONNX, "Optional ONNX/ORT dependencies not installed")
class RealOnnxFixtureTests(unittest.TestCase):
    def graph(self):
        import onnx
        from onnx import helper, TensorProto
        inputs = [helper.make_tensor_value_info("pixels", TensorProto.FLOAT, [1, 3, 16, 16])]
        outputs = [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, 2])]
        nodes = [
            helper.make_node("ReduceMean", ["pixels"], ["means"], axes=[2, 3], keepdims=0),
            helper.make_node("Gather", ["means", "indices"], ["logits"], axis=1),
        ]
        indices = helper.make_tensor("indices", TensorProto.INT64, [2], [0, 2])
        return helper.make_model(helper.make_graph(nodes, "synthetic-mean", inputs, outputs, [indices]),
                                 opset_imports=[helper.make_opsetid("", 17)], ir_version=8)

    def test_real_cpu_session_and_api(self):
        blob = self.graph().SerializeToString()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "fixture.onnx").write_bytes(blob)
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest(blob)))
            with patch.dict(os.environ, {"VERISCAN_MODEL_MANIFEST": str(path)}):
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    self.assertEqual(client.get("/health").json()["model_status"], "ready")
                    r = client.post("/v1/scan/image", content=png(), headers={"Content-Type": "image/png"})
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r.json()["detection"]["status"], "uncalibrated")
                    self.assertEqual(r.json()["verdict"], "inconclusive")

    def test_external_tensor_rejected(self):
        import onnx
        graph = self.graph()
        tensor = graph.graph.initializer[0]
        tensor.data_location = onnx.TensorProto.EXTERNAL
        entry = tensor.external_data.add()
        entry.key, entry.value = "location", "never-read.bin"
        blob = graph.SerializeToString()
        with self.assertRaisesRegex(ValueError, "External tensor"):
            validate_onnx_graph(blob, ModelManifest.model_validate(manifest(blob)))

    def test_unreviewed_opset_rejected(self):
        blob = self.graph().SerializeToString()
        with self.assertRaisesRegex(ValueError, "opset"):
            validate_onnx_graph(blob, ModelManifest.model_validate(manifest(blob, opset=16)))
