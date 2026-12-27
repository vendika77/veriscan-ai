# Security and privacy
## Threat model
Untrusted files, oversized/decompression-bomb images, metadata leakage, malicious webpages targeting a local service, untrusted model files, dependency compromise, misleading conclusions.

## Current controls
- Loopback-only host port publishing; restricted host and Origin validation; CORS only local UI.
- Stream size limit 10 MiB even if Content-Length is absent or misleading; early rejection of oversized declared body, 20 megapixels, allowlisted decoders, no animation, MIME/format consistency, verify and decode.
- Invalid detector output (including non-finite scores) fails closed to inconclusive/error without dropping valid image evidence.
- Metadata field allowlist excludes GPS, artist and capture time; text lengths capped.
- No intentional scan persistence, external lookup, model download, telemetry or file path handling.
- no-store responses; no user-provided HTML; non-root containers; API read-only filesystem with temporary /tmp; concurrency and memory limit in recommended Docker run.
- Schema 2 model manifest requires reviewed license/provenance, exact contract, immutable revision, and SHA-256. Verified bytes go directly to the CPU runtime; external tensors, custom operator domains, local functions and training graphs are rejected. Model file and manifest sizes are capped. CPU runs are serialized with bounded runtime threads and telemetry disabled.
- Failed model initialization no longer disables metadata inspection; health explicitly reports model status. A checksum and self-attested review do not prove safety or licensing.

## Residual risk
Image decoders and ONNX models may contain vulnerabilities; models are executable-like trusted inputs. The engine rejects external tensor data, but native parsing, runtime resource exhaustion and other model/operator vulnerabilities remain possible. No sandbox beyond container controls, no authentication or multi-tenant resource isolation. Same-machine clients without an Origin header can access the API. Do not expose on LAN or Internet. No claim of secure erasure; OS/browser may retain data. Metadata may be falsified; scan outcomes cannot establish guilt or fabrication.
Before public deployment: auth, CSRF/rate/resource controls, model and decoder sandboxing, TLS, dependency locking and vulnerability scans, penetration tests, secret management, retention policies and explicit consent flows.

## Report issues
For security issues in the public repository use a private maintainer channel. Do not publish real user files or secrets in issues. Redact examples and use generated test fixtures.

## Public repository and automated checks
The source is public; scans, secrets, model weights and datasets must stay local.
GitHub Actions uses read-only repository permissions, runs unit/build/smoke checks,
and audits Python and npm dependencies. Dependency audit findings block the delivery
artifact. The Docker smoke test exposes services only on runner loopback.
A clean audit is not proof of absence of vulnerabilities; review lockfiles, third-party
terms, action versions, decoder behavior and model trust before production use.
No production deployment or remote scanning is configured.

## Offline benchmark data
Keep actual datasets, private manifests and aggregate reports outside Git.
The CLI verifies bounded local files and hashes and rejects path traversal and
symlinks. Source rights and label attestations require manual review. Use a
trusted immutable directory; never benchmark unauthorized personal content.
No per-image scores or paths are emitted. See [benchmark guide](BENCHMARK.md).
