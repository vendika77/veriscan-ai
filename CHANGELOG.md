# Changelog

## Unreleased (develop)

- Offline benchmark CLI, dataset schema and integrity validation, source/generator-separated splits, aggregate classification and latency reports, and synthetic tests (issue #15). Real model evaluation remains pending.

- Metadata-only ONNX candidate audit; models remain unapproved. Schema 2 local engine verifies source/contract metadata, exact artifact SHA-256, graph constraints and CPU-only inference.
- Explicit model readiness and fail-closed startup with evidence retained. Explicit preprocessing profiles and class ordering; raw scores remain uncalibrated.
- Synthetic contract and real ONNX fixture tests; dedicated model-engine CI job. No model weights or benchmark claims.

## 0.1.1

### Scan reliability
- Validate declared media type against the decoded image format.
- Reject invalid or oversized declared request length while retaining the independent streaming limit.
- Reject inconsistent detector responses and non-finite or out-of-range scores; retain image evidence and return an inconclusive verdict with model error status.

### User experience
- Indonesian error messages, including timeout and busy-state guidance.
- File-size display and an explicit button to copy SHA-256, with copy feedback.
- Export names use a short hash suffix rather than uploaded filenames.

### Verification
- 20 Python unit/API tests and 7 Node unit tests pass locally, using generated synthetic image fixtures.
- Python tests used preinstalled Python 3.12.16 and FastAPI 0.141.1; Pillow 13.0.0 is outside the declared Pillow <13 constraint. A clean environment matching requirements must rerun the suite.
- Offline npm install could not obtain cached dependencies. TypeScript and production Next.js build are unverified; Docker is unavailable in the test environment.
- No model weights or benchmark dataset were added. Model predictions are not validated or calibrated. C2PA remains not checked.
- Source is packaged for private import. No GitHub repository, push, or CI run has been verified.

### Repository integration
- Public source repository; application runtime remains local-only.
- CI adds dependency vulnerability audit, Docker Compose smoke test and a gated
  source-archive delivery artifact. See GitHub Actions for run results.
- Expanded v0.2.0 evaluation, calibration, provenance and release gates.
- Following the initial CI dependency audit, raised the Pillow requirement to 13.0.0 or later within major 13; audit remains a release gate, including the optional model dependencies.


## 0.1.0

- Initial local-first image evidence API, web interface, optional ONNX adapter, JSON export, Docker/CI and project documentation.
