# Technical specification
## Components
- UI: Next.js App Router, React, TypeScript, CSS, Indonesian default.
- API: FastAPI/Pydantic, Python 3.12. Pillow image decoding; SHA-256 via Python standard library.
- Model interface: optional ONNX Runtime CPU adapter with explicit local manifest; absent model is a supported mode.
- No database or network inference in MVP. File selection remains in browser until scan requested; bounded upload is held in server RAM.
- No remote URL ingestion until SSRF controls and consent design are implemented.

## HTTP contract
GET /health: status, model_configured, model_status (not_configured, error, ready). Evidence inspection remains available if an explicitly configured model cannot load. Ready does not imply model validity or accuracy.
POST /v1/scan/image: raw image bytes, Content-Type image/jpeg, image/png or image/webp.
Response schema: verdict=inconclusive; evidence(format,width,height,bytes,sha256,exif,exif_note); detection(status,model,score,note); provenance=not_checked.
400 empty or invalid Content-Length; 403 disallowed browser origin; 413 >10 MiB; 415 unsupported media type; 422 invalid or excessive-pixel image. Host validation rejects unexpected hosts. 503 may occur at concurrency limit.
The declared MIME must match the decoded image format; a mismatch returns 422. Content-Length is checked early when present; streamed bytes are always counted independently. No uploaded filename is used as a path.
Schema 2 model manifests require exact reviewed source revision, SHA-256, license, tensor names, preprocessing, standard ONNX opset, and class order. Model validation is local; see the registry. A score is an uncalibrated softmax output; it is not a probability of authenticity.
Model inference failure, non-finite/out-of-range score, or inconsistent detector response yields a structured error status without fabricating evidence. Image evidence is retained. Only an uncalibrated result may include a score and model identifier.

## Model evaluation gate
Choose open-weight model with compatible deployment license, provenance, training limitations and verified SHA-256. Preprocessing, class order, output semantics and opset must be reviewed. Benchmark with separate generator families, real photos, unseen sources, compression, screenshots, resizing and mixed content; prevent train/test overlap; evaluate calibration and subgroup error. Define operating thresholds and abstention rules only after evaluation. Until that gate, retain inconclusive verdict.

## Testing
Backend unittest via TestClient; frontend pure validation and feedback tests, TypeScript and Next.js build in CI. Model-contract unit tests and a synthetic ONNX Runtime integration test run in the dedicated model-engine CI job. Add browser E2E, decoder fuzzing and benchmark tests in subsequent phases. Runtime configuration uses environment variable VERISCAN_MODEL_MANIFEST for local manual mode.

## Offline model evaluation
The local CLI uses versioned dataset manifests and the reviewed ONNX adapter.
It evaluates one validation or held-out split at an explicit threshold and
emits aggregate classification, subgroup and latency metrics. Failures are
counted separately from predictions. See [benchmark contract](BENCHMARK.md).
