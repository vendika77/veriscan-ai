import io
import hashlib
import unittest
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient
from veriscan.main import app, MAX_BYTES


def png():
    buf = io.BytesIO()
    Image.new("RGB", (12, 8), "teal").save(buf, "PNG")
    return buf.getvalue()


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://127.0.0.1")
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def post(self, data, media="image/png", **headers):
        return self.client.post("/v1/scan/image", content=data,
                                headers={"Content-Type": media, **headers})

    def test_health(self):
        self.assertEqual(self.client.get("/health").json()["model_configured"], False)

    def test_valid(self):
        raw = png()
        response = self.post(raw)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["verdict"], "inconclusive")
        self.assertEqual(result["detection"]["status"], "not_configured")
        self.assertIsNone(result["detection"]["score"])
        self.assertEqual(result["evidence"]["width"], 12)
        self.assertEqual(result["evidence"]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["provenance"], "not_checked")
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_invalid_bytes(self):
        self.assertEqual(self.post(b"not an image").status_code, 422)

    def test_disallowed_type(self):
        self.assertEqual(self.post(png(), "text/plain").status_code, 415)

    def test_empty(self):
        self.assertEqual(self.post(b"").status_code, 400)

    def test_oversize(self):
        self.assertEqual(self.post(b"x" * (MAX_BYTES + 1)).status_code, 413)

    def test_reject_foreign_origin(self):
        self.assertEqual(self.post(png(), Origin="https://other.invalid").status_code, 403)

    def test_local_origin(self):
        r = self.post(png(), Origin="http://localhost:3000")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["access-control-allow-origin"], "http://localhost:3000")

    def test_exif_allowlist(self):
        buf = io.BytesIO()
        exif = Image.Exif()
        exif[271] = "Test camera"
        exif[315] = "Private photographer"
        Image.new("RGB", (4, 4)).save(buf, "JPEG", exif=exif)
        result = self.post(buf.getvalue(), "image/jpeg").json()
        self.assertEqual(result["evidence"]["exif"], {"Make": "Test camera"})

    def test_corrupt_image(self):
        self.assertEqual(self.post(png()[:24]).status_code, 422)

    def test_mime_mismatch(self):
        response = self.post(png(), "image/jpeg")
        self.assertEqual(response.status_code, 422)

    def test_all_supported_formats(self):
        for fmt, media in (("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")):
            with self.subTest(fmt=fmt):
                buf = io.BytesIO()
                Image.new("RGB", (8, 6), "blue").save(buf, fmt)
                response = self.post(buf.getvalue(), media)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["evidence"]["format"], fmt)

    def test_animated_webp_rejected(self):
        buf = io.BytesIO()
        first = Image.new("RGB", (8, 8), "red")
        second = Image.new("RGB", (8, 8), "blue")
        first.save(buf, "WEBP", save_all=True, append_images=[second], duration=100, loop=0)
        self.assertEqual(self.post(buf.getvalue(), "image/webp").status_code, 422)

    def test_pixel_limit(self):
        with patch("veriscan.engines.image.MAX_PIXELS", 95):
            self.assertEqual(self.post(png()).status_code, 422)

    def test_declared_oversize(self):
        self.assertEqual(self.post(png(), **{"Content-Length": str(MAX_BYTES + 1)}).status_code, 413)

    def test_declared_invalid_length(self):
        for length in ("bad", "-1"):
            with self.subTest(length=length):
                self.assertEqual(self.post(png(), **{"Content-Length": length}).status_code, 400)

    def test_stream_oversize_even_when_length_small(self):
        with patch("veriscan.main.MAX_BYTES", 5):
            self.assertEqual(self.post(b"123456", **{"Content-Length": "2"}).status_code, 413)

    def test_detector_invalid_output_is_inconclusive(self):
        cases = (
            {"status": "uncalibrated", "model": "test", "score": float("nan"), "note": "test"},
            {"status": "uncalibrated", "model": "test", "score": 1.1, "note": "test"},
            {"status": "uncalibrated", "model": "test", "score": "0.5", "note": "test"},
            {"status": "uncalibrated", "model": "test", "score": True, "note": "test"},
            {"status": "not_configured", "model": None, "score": .5, "note": "test"},
            {"status": "uncalibrated", "model": None, "score": .5, "note": "test"},
            {"status": "unexpected", "model": None, "score": None, "note": "test"},
        )
        for value in cases:
            with self.subTest(value=value), patch.object(app.state.detector, "analyze", return_value=value):
                response = self.post(png())
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["verdict"], "inconclusive")
                self.assertEqual(result["detection"]["status"], "error")
                self.assertIsNone(result["detection"]["score"])
                self.assertEqual(result["evidence"]["width"], 12)

    def test_detector_exception_preserves_evidence(self):
        with patch.object(app.state.detector, "analyze", side_effect=RuntimeError("private error")):
            response = self.post(png())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["detection"]["status"], "error")
        self.assertNotIn("private error", response.text)

    def test_valid_raw_score_still_inconclusive(self):
        value = {"status": "uncalibrated", "model": "test@1", "score": .7, "note": "Uncalibrated test score"}
        with patch.object(app.state.detector, "analyze", return_value=value):
            response = self.post(png())
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["verdict"], "inconclusive")
        self.assertEqual(result["detection"]["score"], .7)
