import os
import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .engines.image import inspect_image, InvalidImage
from .engines.model import LocalOnnxDetector, UnconfiguredDetector, UnavailableDetector, load_detector

MAX_BYTES = 10 * 1024 * 1024
ALLOWED_ORIGINS = {"http://localhost:3000", "http://127.0.0.1:3000"}
MEDIA_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


class Detection(BaseModel):
    status: Literal["not_configured", "uncalibrated", "error"]
    model: str | None = Field(max_length=200)
    score: float | None = Field(ge=0, le=1, allow_inf_nan=False, strict=True)
    note: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_evidence_consistency(self):
        if self.status == "uncalibrated":
            if self.model is None or not self.model.strip() or self.score is None:
                raise ValueError("Uncalibrated results require a model and score")
        elif self.model is not None or self.score is not None:
            raise ValueError("Unavailable model results must not contain a model or score")
        return self


class ImageEvidence(BaseModel):
    format: str
    width: int
    height: int
    bytes: int
    sha256: str
    exif: dict[str, str]
    exif_note: str


class ScanResult(BaseModel):
    verdict: Literal["inconclusive"] = "inconclusive"
    evidence: ImageEvidence
    detection: Detection
    provenance: Literal["not_checked"] = "not_checked"


@asynccontextmanager
async def lifespan(app: FastAPI):
    manifest = os.getenv("VERISCAN_MODEL_MANIFEST")
    app.state.detector = load_detector(manifest)
    yield


app = FastAPI(title="VeriScan AI", version="0.1.1", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.add_middleware(CORSMiddleware, allow_origins=list(ALLOWED_ORIGINS),
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


@app.middleware("http")
async def privacy_headers(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        from starlette.responses import JSONResponse
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    detector = app.state.detector
    status = "not_configured" if isinstance(detector, UnconfiguredDetector) else (
        "error" if isinstance(detector, UnavailableDetector) else "ready")
    return {"status": "ok", "model_configured": isinstance(detector, LocalOnnxDetector),
            "model_status": status}


def analyze(data: bytes, expected_format: str) -> ScanResult:
    evidence, image = inspect_image(data, expected_format)
    try:
        try:
            detection = Detection.model_validate(app.state.detector.analyze(image))
        except Exception:
            logging.getLogger(__name__).warning("Local model inference failed")
            detection = {"status": "error", "model": None, "score": None,
                         "note": "Classifier failed; result is inconclusive."}
    finally:
        image.close()
    return ScanResult(evidence=evidence, detection=detection)


@app.post("/v1/scan/image", response_model=ScanResult)
async def scan_image(request: Request):
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in MEDIA_TYPES:
        raise HTTPException(415, "Use JPEG, PNG, or WebP")
    declared_length = request.headers.get("content-length")
    if declared_length is not None:
        try:
            declared_size = int(declared_length)
        except ValueError as exc:
            raise HTTPException(400, "Invalid content length") from exc
        if declared_size < 0:
            raise HTTPException(400, "Invalid content length")
        if declared_size > MAX_BYTES:
            raise HTTPException(413, "Maximum image size is 10 MiB")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Maximum image size is 10 MiB")
        data.extend(chunk)
    if not data:
        raise HTTPException(400, "Image is empty")
    try:
        return await run_in_threadpool(analyze, bytes(data), MEDIA_TYPES[content_type])
    except InvalidImage as exc:
        raise HTTPException(422, str(exc)) from exc
