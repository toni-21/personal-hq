import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

test("the browser has no public credential settings", () => {
  const env = readFileSync(
    new URL("../../../.env.example", import.meta.url),
    "utf8",
  );
  assert.doesNotMatch(env, /^NEXT_PUBLIC_\w*(PASSWORD|SECRET|TOKEN|API_KEY)/im);
});
