# Product requirements — v0.1.0
## Problem
People encounter synthetic and manipulated media and need a privacy-conscious way to examine evidence without treating detector predictions as proof.

## Users
Individuals, students and fact-checkers doing preliminary checks on personal computers. Not intended for disciplinary decisions, criminal attribution or automated moderation.

## MVP user stories and acceptance
| ID | Requirement | Acceptance |
|---|---|---|
| P1 | Choose image on device | Accept static JPEG/PNG/WebP, reject invalid/oversize inputs |
| P2 | Extract evidence | Show format, dimensions, byte count, SHA-256, limited EXIF |
| P3 | Honest detection | Missing/error/unvalidated classifier yields inconclusive verdict; no fabricated score |
| P4 | Privacy | No telemetry or automatic third-party calls; no intentional file persistence |
| P5 | Export | User-initiated JSON download of displayed evidence |
| P6 | Accessible experience | Keyboard-operable controls, responsive layout, status/error feedback |

## Non-goals
No validated accuracy target until benchmark data exist; no authentication, remote deployment, history, video, audio, text, PWA or C2PA verification in v0.1.0. No automated accusations.

## Success measures
Track benchmark precision/recall, false positives and negatives by generator, image transformation and real-photo subgroup; publish sample count, dataset rights, benchmark version and uncertainty. Evaluate latency and memory on named CPU hardware. No telemetry: measures gathered from explicit offline test runs.
