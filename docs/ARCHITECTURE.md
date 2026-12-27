# Architecture
```mermaid
flowchart TD
    A[Local browser / Next.js] -->|Raw image, loopback HTTP| B[FastAPI gateway]
    B --> C[Origin/host and byte limits]
    C --> D[Image validation and metadata]
    D --> E[Optional local ONNX engine]
    D --> F[Evidence report]
    E --> F
    F -->|Inconclusive + evidence| A
    A -->|Explicit export| G[Local JSON file]
```

## Boundaries and decisions
- One repository, independent web and API directories. No microservice queue/database until justified by workload.
- Image engine and model detector have distinct interfaces. Avoid combining missing metadata or raw classifier outputs into a fake calibrated score.
- Browser talks directly to loopback API. No external services and no reverse proxy needed for MVP. Non-loopback origins are not supported.
- Data lifetime: request memory and current browser state. No app-level disk writes for scanned content. OS swap, crash dumps and browser behavior are outside this guarantee.
- Runtime explicitly validates the configured model; invalid manifests or initialization failures produce an observable error detector while evidence inspection continues.
- Release gates: CI green, dependency/security review, license audit, documented benchmark and clear wording; optional model adapter may remain experimental.
