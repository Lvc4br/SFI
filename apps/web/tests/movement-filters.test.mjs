import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");

test("movement filters commit pagination state only after the filtered page succeeds", () => {
  const apply = app.slice(app.indexOf("async function applyMovementFilters"), app.indexOf("async function clearMovementFilters"));
  assert.ok(apply.indexOf("await request<TransactionPage>") < apply.indexOf("setActiveTransactionFilters(filters)"));
  assert.ok(apply.indexOf("if(sequence!==movementRequestSequence.current)return") < apply.indexOf("setActiveTransactionFilters(filters)"));
  assert.match(apply, /setTransactions\(page\.items\)/);
  assert.match(apply, /setHasMore\(page\.offset\+page\.items\.length<page\.total\)/);
});

test("clearing movement filters preserves the previous view when the unfiltered request fails", () => {
  const clear = app.slice(app.indexOf("async function clearMovementFilters"), app.indexOf("async function submitTransfer"));
  assert.ok(clear.indexOf("await request<TransactionPage>") < clear.indexOf("setMovementSearch(\"\")"));
  assert.ok(clear.indexOf("if(sequence!==movementRequestSequence.current)return") < clear.indexOf("setMovementSearch(\"\")"));
  assert.ok(clear.indexOf("setMovementSearch(\"\")") < clear.indexOf("setActiveTransactionFilters(\"\")"));
  assert.match(clear, /catch\(error\).*Não foi possível limpar os filtros/s);
});
