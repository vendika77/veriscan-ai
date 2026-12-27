# VeriScan AI

Local-first digital content evidence analyzer. Version 0.1.1 is an experimental image analysis foundation, **not a validated AI detector**. A missing or unvalidated classifier always produces an inconclusive verdict.

## What works
- Indonesian, responsive Next.js interface.
- Local FastAPI image inspection for static JPEG/PNG/WebP (10 MiB, 20 megapixels).
- Format, dimensions, byte count, copyable SHA-256 and allowlisted EXIF fields.
- Consistent MIME/decoded-format validation, streamed byte limits and localized scan errors.
- Optional local CPU ONNX classifier adapter; no model weights included or downloaded automatically.
- JSON report export with a short hash suffix; scan files and reports are not intentionally persisted by the app.

C2PA, history, video, audio, text, online source verification, calibrated scoring and offline PWA are planned, not implemented. File hash identifies exact bytes, not authenticity. Metadata may be fabricated or stripped.

## Run locally
Requires Docker Compose, or Python 3.12 and Node.js 22+.

```sh
docker compose up --build
```

Open http://localhost:3000 on the **same computer**. The API is bound to loopback at http://127.0.0.1:8000. Docker publishes only loopback ports. Do not expose publicly; this MVP is single-user and has no authentication.

Manual startup (two terminals):

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn veriscan.main:app --host 127.0.0.1 --port 8000 --no-access-log --limit-concurrency 4
```

```sh
cd apps/web
npm ci
npm run dev
```

On Windows use `.venv\Scripts\activate`. For a production-local frontend use `npm run build && npm run start`. The browser must be on the same computer as the API; a remote phone cannot access the loopback API by design.

## Tests
```sh
cd backend && python -m unittest discover -s tests -v
```
```sh
cd apps/web && npm ci && npm test && npm run typecheck && npm run build
```

## Models
See [registry contract](models/registry/README.md) and [candidate audit](models/registry/REVIEW.md). Only load manually vetted models whose license permits the intended use, with an independently verified checksum and a matching preprocessing/class contract. No model accuracy claims are made.

## Offline benchmark
The offline evaluation CLI supports source-separated dataset manifests, threshold metrics, and latency reports. See [benchmark setup and limitations](docs/BENCHMARK.md). Synthetic fixtures are not model accuracy evidence.

## CI and delivery

The source repository is public. Never commit secrets, local models, datasets, scans or reports.
Application runtime remains local-only. GitHub Actions runs Python and web tests,
TypeScript and production builds, dependency vulnerability audits, and a Docker
Compose smoke test. A successful main-branch push produces a downloadable source
archive as a CI artifact. No public web deployment is configured.

See [Actions](https://github.com/vendika77/veriscan-ai/actions) for actual run results.

## Project documents
- [Changelog](CHANGELOG.md)
- [PRD](docs/PRD.md)
- [Technical specification](docs/TECHNICAL_SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Security](docs/SECURITY.md)
- [Coding-agent guide](AGENTS.md)

Source code: MIT license. Third-party dependencies/models have separate licenses.
