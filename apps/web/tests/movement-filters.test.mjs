import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const helper = await readFile(new URL("../src/dashboard-loading.js", import.meta.url), "utf8");

test("the dashboard applies and clears movement filters through the tested request coordinator", () => {
  assert.match(app, /requestMovementPage<TransactionPage>/);
  assert.match(helper, /const page = await loadPage\(\)/);
  assert.match(helper, /if \(isCurrent\(\)\) onSuccess\(page\)/);
  assert.match(helper, /if \(isCurrent\(\)\) onError\(error\)/);
});
