# Local model registry

No classifier weights are bundled or fetched. See [candidate review](REVIEW.md)
and [candidate metadata](candidates.json). The candidate list is not a runtime
manifest. Only a manually obtained, independently verified and reviewed model
can be configured.

1. Install optional runtime dependencies from the backend directory:
   `pip install -r requirements-model.txt`.
2. Keep a trusted self-contained ONNX graph, its license/NOTICE and manifest in
   a private local directory outside Git. Do not commit weights or scans.
3. Complete the approval checklist in REVIEW.md and fill the schema 2 manifest
   template. Replace every placeholder and explicitly attest the reviews only
   after verifying the source, license, immutable revision, artifact digest,
   graph tensor names, opset, preprocessing and class labels. A matching SHA-256
   alone is not a trust guarantee.
4. Set `VERISCAN_MODEL_MANIFEST` to the local manifest's absolute path and start
   the backend manually. No remote inference or automatic model retrieval.
5. Check `GET /health`: `model_status` is `ready`, `error` or
   `not_configured`. `ready` means the runtime contract loaded, NOT that the
   classifier is accurate. In missing/invalid/failing cases the evidence API
   remains available and returns an inconclusive verdict.

The schema 1 manifest is deliberately rejected on the develop branch;
migrate it using the schema 2 template. The model is limited to a regular
non-symlink ONNX file in the manifest directory, at most 512 MiB. SHA-256 is
checked before graph parsing and the same bytes are passed to the runtime.
The graph must use a single reviewed standard ONNX opset, no external tensors,
no custom domains, no local functions or training graphs. ONNX Runtime uses
CPU only, sequential execution, bounded thread settings and serialized
inference; telemetry is disabled before session creation. Resource exhaustion
and native library vulnerabilities remain possible: this is not a sandbox.
For large models plan for substantially more RAM than artifact size.

## Supported preprocessing

All inputs are RGB float32 NCHW, size specified in the manifest; batch one
(a symbolic batch is accepted, other dimensions must be fixed). Outputs must be
one float32 tensor of two logits. Class order is explicit: `["real","ai"]` or
`["ai","real"]`. Only these transforms are implemented:

- `rgb_bilinear_0_1`: resize to width × height, scale bytes by 1/255.
- `rgb_bilinear_minus1_1`: same resize; after scaling, normalize with mean/std 0.5.
- `rgb_center_crop_bilinear_0_1`: bilinear shorter-side resize then square
  center crop; scale by 1/255. Oversized intermediates are rejected.

No arbitrary formulas, custom code, or auto-detected class ordering. The
example transform values are placeholders until a concrete graph is reviewed.
Outputs remain raw softmax scores, not probabilities of authenticity.

## Tests

`python -m unittest discover -s tests -v` from backend. The dedicated CI
model-engine job installs optional ONNX dependencies and requires a real CPU
session with a tiny synthetic graph created in a temp directory; no model
weights are downloaded. Synthetic contract tests are not an accuracy benchmark.
