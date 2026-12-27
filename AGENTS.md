# VeriScan AI contributor and coding-agent instructions
- Preserve local-first, privacy-first operation. Never add silent telemetry, remote inference, file uploads, model downloads or external lookup.
- No fabricated accuracy, fake probability, fabricated C2PA verification or definitive authenticity verdict. Missing/invalid evidence must be explicit; benchmark before calibration.
- Keep model adapters modular. Require reviewed license, provenance, checksum, preprocessing/output contract and benchmark metadata for each model.
- Treat photos and metadata as untrusted. Retain size/pixel/type limits and allowlisted EXIF; do not add persistent storage without explicit opt-in and deletion.
- Never commit secrets, personal scans, model weights or datasets. Use synthetic generated test images.
- Keep API schemas consistent with UI; handle loading, errors and no-model state. Mobile-first accessible design.
- Before changes inspect relevant docs and existing code. Add tests for success and failure paths; run backend unittest, frontend test/typecheck/build, and Docker smoke test if available. Report tests not run; never claim CI success before observing it.
- Use small commits and descriptive PRs, no force push or public visibility changes without maintainer approval. Update docs for behavior and scope changes.
