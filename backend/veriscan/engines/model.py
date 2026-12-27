"""Optional, explicitly configured local ONNX classifier. No implicit downloads."""
import hashlib
import json
import math
from pathlib import Path
from typing import Protocol
from PIL import Image


class Detector(Protocol):
    def analyze(self, image: Image.Image) -> dict: ...


class UnconfiguredDetector:
    def analyze(self, image: Image.Image) -> dict:
        return {"status": "not_configured", "model": None, "score": None,
                "note": "No AI classifier is configured; no authenticity conclusion."}


class LocalOnnxDetector:
    """Contract: RGB NCHW float32 [0,1], fixed resize, 2 logits in one output."""
    def __init__(self, manifest_path: str):
        import onnxruntime as ort
        import numpy as np
        self.np = np
        path = Path(manifest_path).resolve()
        config = json.loads(path.read_text())
        self.config = config
        required = ("id", "version", "license", "source", "sha256", "file",
                    "width", "height", "ai_index")
        if any(key not in config for key in required):
            raise ValueError("Incomplete model manifest")
        if config["license"].strip() == "" or config["source"].strip() == "":
            raise ValueError("Model provenance and license required")
        if config["ai_index"] not in (0, 1):
            raise ValueError("Invalid class index")
        if any(type(config[k]) is not int or not 16 <= config[k] <= 1024
               for k in ("width", "height")):
            raise ValueError("Invalid model dimensions")
        model = (path.parent / config["file"]).resolve()
        if not model.is_relative_to(path.parent) or model.suffix != ".onnx":
            raise ValueError("Model must be an ONNX file within the manifest directory")
        with model.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != config["sha256"]:
            raise ValueError("Model checksum mismatch")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(model), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        if len(self.session.get_inputs()) != 1 or len(self.session.get_outputs()) != 1:
            raise ValueError("Expected exactly one input/output")
        self.input = self.session.get_inputs()[0]
        if self.input.type != "tensor(float)" or self.input.shape != [
            1, 3, config["height"], config["width"]]:
            raise ValueError("Unsupported model input contract")

    def analyze(self, image: Image.Image) -> dict:
        cfg = self.config
        resized = image.resize((cfg["width"], cfg["height"]), Image.Resampling.BILINEAR)
        arr = self.np.asarray(resized, dtype=self.np.float32) / 255.0
        output = self.session.run(None, {self.input.name: arr.transpose(2, 0, 1)[None]})[0]
        if output.shape != (1, 2):
            raise ValueError("Expected two classifier logits")
        logits = [float(x) for x in output[0]]
        if not all(math.isfinite(x) for x in logits):
            raise ValueError("Non-finite logits")
        weights = [math.exp(x - max(logits)) for x in logits]
        return {"status": "uncalibrated", "model": f'{cfg["id"]}@{cfg["version"]}',
                "score": weights[cfg["ai_index"]] / sum(weights),
                "note": "Raw classifier score, not calibrated probability or proof of AI origin."}
