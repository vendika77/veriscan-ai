import test from "node:test";
import assert from "node:assert/strict";
import { formatBytes, scanError, reportName } from "../lib/scan-feedback.mjs";

test("byte labels cover bytes, KiB and MiB", () => {
  assert.equal(formatBytes(999), "999 B");
  assert.equal(formatBytes(1024), "1.0 KiB");
  assert.equal(formatBytes(1048576), "1.00 MiB");
  assert.equal(formatBytes(NaN), "—");
  assert.equal(formatBytes(-1), "—");
});

test("API errors are localized without displaying raw backend text", () => {
  assert.match(scanError(413), /10 MiB/);
  assert.match(scanError(422), /20 megapiksel/);
  assert.match(scanError(503), /sibuk/);
  assert.equal(scanError(500), "Pemeriksaan gagal. Coba lagi.");
});

test("report names distinguish files without using uploaded filenames", () => {
  assert.equal(reportName("AB".repeat(32)), "veriscan-report-abababababab.json");
  assert.equal(reportName("../../private"), "veriscan-report.json");
});
