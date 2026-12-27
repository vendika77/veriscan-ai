import { test } from "node:test";
import assert from "node:assert/strict";
import { validateFile, MAX_BYTES } from "../lib/validation.mjs";
test("accept JPEG", () => assert.equal(validateFile({size: 42, type: "image/jpeg"}), null));
test("reject empty", () => assert.ok(validateFile({size: 0, type: "image/png"})));
test("reject oversize", () => assert.ok(validateFile({size: MAX_BYTES+1, type: "image/png"})));
test("reject unsupported type", () => assert.ok(validateFile({size: 10, type: "application/pdf"})));
