# Local model registry
No classifier weights are included. The intended adapter supports vetted open-weight ONNX image classifiers only after license and contract review. Do not assume any model matches this template.

1. Install optional dependencies: `pip install -r requirements-model.txt` inside backend.
2. Place a reviewed, trusted self-contained ONNX graph and reviewed manifest in a private local directory, outside Git. Avoid arbitrary graphs and external data.
3. Use the example manifest fields; replace ALL placeholders and record correct version/license/source. Verify the model independently and compute SHA-256.
4. Set VERISCAN_MODEL_MANIFEST to the manifest's absolute path and start backend manually.

Contract: single fixed float32 input [1,3,height,width], RGB NCHW, bilinear resize, scale pixels to [0,1], one output with two logits shape [1,2]; ai_index identifies AI class. Other normalization, crop, sigmoid or shape requires a new reviewed adapter. CPU only. Raw softmax is NOT a calibrated probability. No model has been evaluated for this project yet. The optional adapter has no integration test fixture in this version.
