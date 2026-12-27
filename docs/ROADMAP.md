# Roadmap
Dates are not commitments. Prioritize validation over adding unreliable detections.

| Milestone | Deliverables | Exit gate |
|---|---|---|
| v0.1 foundation | Image evidence, API, UI, JSON, Docker/CI, model contract | Automated tests and local manual smoke test |
| v0.2 image intelligence | Vetted open-weight model, reproducible benchmark, C2PA verification | License checks; measured error and calibration; absent credentials remain unknown |
| v0.3 evidence UX | Opt-in local scan history, comparison, export improvements, accessibility and browser E2E | Deletion/retention controls; no sensitive EXIF by default |
| v0.4 multimedia | Separate video and audio engines, text research | Per-modality benchmark and limits; transparent abstention |
| v0.5 source verification | User-consented reverse search and URL checks | SSRF protection, explicit external disclosure and provider policy review |
| v1.0 release | Hardened packaging, mobile/PWA feasibility, reproducible dependencies | Security review, tested deployment, versioned model cards |

## v0.1.1 checkpoint
Foundation hardening: content-type/format consistency, early size checks with independent
stream limits, fail-closed model-output validation, clearer Indonesian errors and report
utilities. Automated local backend and frontend unit tests passed in the development environment.
Check GitHub Actions for full build, dependency audit and Docker smoke results;
Python dependency locking remains pending.

## Next tasks
1. Import to the public repository and configure CI; verify a green clean-clone run.
2. Lock Python dependencies and resolve dependency audit findings.
3. Research and license-audit candidate image models. Store metadata, not weights, in Git.
4. Create an authorized labeled evaluation corpus with source-separated splits.
5. Add calibrated/abstention result design, C2PA verifier and browser E2E.

## v0.2.0 implementation milestones

| Priority | Work package | Acceptance criteria |
|---|---|---|
| P0 | Reproducible baseline | All CI jobs green; lock Python dependencies; review high-risk audit findings and document any exceptions |
| P0 | Model registry and adapter | Review candidate license, provenance, checksum, input/output classes, inference resource limits and offline behavior; add fixture tests |
| P0 | Evaluation corpus and runner | Use authorized, documented samples; separate sources and generators across splits; report dataset version, confusion matrix, false-positive/negative rates and subgroup results |
| P0 | Calibration and abstention | Select thresholds using a separate validation set; evaluate on held-out data; no calibrated confidence until evidence supports it; uncertain images remain unknown |
| P1 | C2PA provenance | Local verifier with documented trust limitations and tests for valid, absent, invalid and untrusted credentials; no network lookup without consent |
| P1 | Evidence UX and E2E | Clear distinctions between metadata, model signal and provenance; accessible loading/error/unknown states; E2E with synthetic fixtures |
| Release | v0.2.0 gate | Green CI, reproducible documented benchmark, model license review, privacy/security review, and updated limitations; no release if the validation gate fails |

The benchmark targets and thresholds must be selected after reviewing evaluation data;
no accuracy percentage or release date is promised. A model failure must never be
presented as proof of real or AI-generated content.

## Issue #14 development checkpoint
Metadata-only candidate review and schema 2 local model engine added; synthetic contract
fixtures verify failure and success paths. Real candidate artifacts, independent SHA-256,
license/NOTICE and actual graph verification, resource measurements, and benchmarks
remain required before approving a model. See models/registry/REVIEW.md.

## Issue #15 development checkpoint
Offline benchmark CLI and dataset contract implemented; synthetic fixtures cover
metrics, validation and CPU ONNX integration. A reviewed model and independently
authorized real corpus, frozen evaluation protocol and measured results remain
required. See [benchmark documentation](BENCHMARK.md).
