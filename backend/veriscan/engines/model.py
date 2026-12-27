"""Explicitly configured, reviewed local ONNX models. No network or model downloads."""
import hashlib
import math
import re
from pathlib import Path
from threading import Lock
from typing import Literal, Protocol
from urllib.parse import urlsplit

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


MAX_MANIFEST_BYTES = 16 * 1024
MAX_MODEL_BYTES = 512 * 1024 * 1024
Preprocess = Literal["rgb_bilinear_0_1", "rgb_bilinear_minus1_1",
                     "rgb_center_crop_bilinear_0_1"]


class ModelManifest(BaseModel):
    """Schema 2 requires a human review and exact, immutable artifact contract."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    schema_version: Literal[2]
    id: str = Field(min_length=1, max_length=100, pattern=r"^[\w./-]+$")
    version: str = Field(min_length=1, max_length=80, pattern=r"^[\w.-]+$")
    revision: str = Field(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
    license: Literal["Apache-2.0", "MIT", "BSD-3-Clause"]
    source: str = Field(min_length=9, max_length=500)
    license_reviewed: Literal[True]
    contract_reviewed: Literal[True]
    benchmark_status: Literal["not_evaluated"]
    file: str = Field(pattern=r"^[\w.-]+\.onnx$")
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    width: int = Field(ge=16, le=1024)
    height: int = Field(ge=16, le=1024)
    preprocess: Preprocess
    labels: list[Literal["real", "ai"]] = Field(min_length=2, max_length=2)
    input_name: str = Field(min_length=1, max_length=100)
    output_name: str = Field(min_length=1, max_length=100)
    opset: int = Field(ge=7, le=30)

    @field_validator("license_reviewed", "contract_reviewed", mode="before")
    @classmethod
    def require_explicit_review(cls, value):
        if type(value) is not bool or value is not True:
            raise ValueError("Explicit human review required")
        return value

    @field_validator("source")
    @classmethod
    def validate_source(cls, value):
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Model source must be a public HTTPS provenance URL")
        if parsed.query or parsed.fragment:
            raise ValueError("Source must not contain query strings or fragments")
        return value

    @model_validator(mode="after")
    def validate_contract(self):
        if set(self.labels) != {"ai", "real"}:
            raise ValueError("Labels must contain one real and one ai class")
        if self.preprocess == "rgb_center_crop_bilinear_0_1" and self.width != self.height:
            raise ValueError("Center crop profile requires square input")
        if "REPLACE" in self.id.upper() or "REPLACE" in self.version.upper():
            raise ValueError("Placeholders are not reviewed identifiers")
        return self


class Detector(Protocol):
    def analyze(self, image: Image.Image) -> dict: ...


class UnconfiguredDetector:
    def analyze(self, image: Image.Image) -> dict:
        return {"status": "not_configured", "model": None, "score": None,
                "note": "No AI classifier is configured; no authenticity conclusion."}


class UnavailableDetector:
    def analyze(self, image: Image.Image) -> dict:
        return {"status": "error", "model": None, "score": None,
                "note": "Configured local model could not be initialized; result is inconclusive."}


def load_detector(manifest_path: str | None) -> Detector:
    """Keep evidence inspection available even when a configured model fails."""
    if not manifest_path:
        return UnconfiguredDetector()
    try:
        return LocalOnnxDetector(manifest_path)
    except Exception:
        import logging
        # Do not disclose local paths, model content, or exception details.
        logging.getLogger(__name__).warning("Configured local model initialization failed")
        return UnavailableDetector()


def read_manifest(path: str) -> tuple[ModelManifest, Path]:
    root = Path(path).expanduser().resolve(strict=True)
    if not root.is_file():
        raise ValueError("Manifest must be a regular file")
    with root.open("rb") as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("Manifest exceeds byte limit")
    cfg = ModelManifest.model_validate_json(raw)
    return cfg, root.parent


def read_verified_model(cfg: ModelManifest, directory: Path) -> bytes:
    candidate = directory / cfg.file
    if candidate.is_symlink() or not candidate.is_file():
        raise ValueError("Model must be a regular, non-symlink ONNX file")
    path = candidate.resolve(strict=True)
    if not path.is_relative_to(directory):
        raise ValueError("Model must stay in manifest directory")
    with path.open("rb") as stream:
        blob = stream.read(MAX_MODEL_BYTES + 1)
    if not blob or len(blob) > MAX_MODEL_BYTES:
        raise ValueError("Model exceeds size limit or is empty")
    if hashlib.sha256(blob).hexdigest() != cfg.sha256:
        raise ValueError("Model checksum mismatch")
    return blob


def validate_onnx_graph(blob: bytes, cfg: ModelManifest) -> None:
    """Parse without resolving external files, then reject unsupported graph features."""
    import onnx
    proto = onnx.load_model_from_string(blob)
    imports = list(proto.opset_import)
    if (len(imports) != 1 or imports[0].domain not in ("", "ai.onnx")
            or imports[0].version != cfg.opset):
        raise ValueError("Expected one reviewed standard ONNX opset")
    if proto.functions or proto.training_info:
        raise ValueError("Local functions and training graphs are unsupported")

    def walk(message):
        if isinstance(message, onnx.TensorProto):
            if message.data_location != onnx.TensorProto.DEFAULT or message.external_data:
                raise ValueError("External tensor data is unsupported")
        if isinstance(message, onnx.NodeProto) and message.domain not in ("", "ai.onnx"):
            raise ValueError("Nonstandard operator domain")
        for field, value in message.ListFields():
            if field.message_type is not None:
                repeated = getattr(field, "is_repeated", None)
                if repeated is None:
                    repeated = field.label == field.LABEL_REPEATED
                if repeated:
                    for child in value:
                        walk(child)
                else:
                    walk(value)

    walk(proto.graph)
    onnx.checker.check_model(proto)


def prepare_input(image: Image.Image, cfg: ModelManifest):
    """Apply only explicit, tested transform profiles; never infer preprocessing."""
    import numpy as np
    rgb = image.convert("RGB")
    try:
        if cfg.preprocess == "rgb_center_crop_bilinear_0_1":
            side = cfg.width
            w, h = rgb.size
            if w <= h:
                size = (side, max(side, h * side // w))
            else:
                size = (max(side, w * side // h), side)
            # Keep resized intermediates bounded even for extreme aspect ratios.
            if size[0] * size[1] > 20_000_000:
                raise ValueError("Center-crop intermediate exceeds pixel limit")
            with rgb.resize(size, Image.Resampling.BILINEAR) as resized:
                left = round((size[0] - side) / 2)
                top = round((size[1] - side) / 2)
                with resized.crop((left, top, left + side, top + side)) as cropped:
                    array = np.asarray(cropped, dtype=np.float32) / np.float32(255)
        else:
            with rgb.resize((cfg.width, cfg.height), Image.Resampling.BILINEAR) as resized:
                array = np.asarray(resized, dtype=np.float32) / np.float32(255)
        if cfg.preprocess == "rgb_bilinear_minus1_1":
            array = (array - np.float32(.5)) / np.float32(.5)
        return np.ascontiguousarray(array.transpose(2, 0, 1)[None])
    finally:
        rgb.close()


def _valid_batch(value):
    return value is None or isinstance(value, str) or type(value) is int and value == 1


class LocalOnnxDetector:
    """Single self-contained, review-attested CPU ONNX graph; raw, uncalibrated score."""
    def __init__(self, manifest_path: str):
        cfg, directory = read_manifest(manifest_path)
        blob = read_verified_model(cfg, directory)
        validate_onnx_graph(blob, cfg)
        import onnxruntime as ort
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        # Pass exactly the verified bytes, not a path that can be swapped.
        session = ort.InferenceSession(blob, sess_options=options,
                                       providers=["CPUExecutionProvider"])
        if session.get_providers() != ["CPUExecutionProvider"]:
            raise ValueError("Only CPU execution provider is allowed")
        inputs, outputs = session.get_inputs(), session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1:
            raise ValueError("Expected exactly one input/output")
        inp, out = inputs[0], outputs[0]
        if (inp.name != cfg.input_name or inp.type != "tensor(float)" or len(inp.shape) != 4
                or not _valid_batch(inp.shape[0]) or inp.shape[1:] != [3, cfg.height, cfg.width]):
            raise ValueError("Unsupported model input contract")
        if (out.name != cfg.output_name or out.type != "tensor(float)" or len(out.shape) != 2
                or not _valid_batch(out.shape[0]) or out.shape[1] != 2):
            raise ValueError("Unsupported model output contract")
        self.config = cfg
        self.session = session
        self._lock = Lock()

    def analyze(self, image: Image.Image) -> dict:
        import numpy as np
        cfg = self.config
        # Serialize model execution to limit concurrent inference memory pressure.
        with self._lock:
            arr = prepare_input(image, cfg)
            output = self.session.run([cfg.output_name], {cfg.input_name: arr})[0]
        if not isinstance(output, np.ndarray) or output.dtype != np.float32 or output.shape != (1, 2):
            raise ValueError("Expected two float32 classifier logits")
        logits = [float(x) for x in output[0]]
        if not all(math.isfinite(x) for x in logits):
            raise ValueError("Non-finite logits")
        weights = [math.exp(x - max(logits)) for x in logits]
        return {"status": "uncalibrated", "model": f"{cfg.id}@{cfg.version}",
                "score": weights[cfg.labels.index("ai")] / sum(weights),
                "note": "Raw classifier score, not calibrated probability or proof of AI origin."}
