import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const appSource = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");

test("every modal declares an accessible name and modal semantics", () => {
  const dialogs = [...appSource.matchAll(/<section\b[^>]*role="dialog"[^>]*>/g)].map(([tag]) => tag);

  assert.ok(dialogs.length > 0, "expected at least one dialog in the application");

  for (const dialog of dialogs) {
    assert.match(dialog, /aria-modal="true"/, "dialog must expose modal semantics");
    const labelledBy = dialog.match(/aria-labelledby="([^"]+)"/)?.[1];
    assert.ok(labelledBy, "dialog must reference a visible title");
    assert.match(appSource, new RegExp('id="' + labelledBy + '"'), "missing dialog title: " + labelledBy);
  }
});

test("modal keyboard behavior keeps focus contained and restores it", () => {
  assert.match(appSource, /event\.key==="Escape"/);
  assert.match(appSource, /event\.key!=="Tab"/);
  assert.match(appSource, /previousFocus\?\.isConnected/);
  assert.match(appSource, /document\.addEventListener\("keydown",onKeyDown\)/);
  assert.match(appSource, /document\.removeEventListener\("keydown",onKeyDown\)/);
});


test("authentication password can be shown and hidden accessibly", () => {
  assert.match(appSource, /showAuthPassword\s*\?\s*"text"\s*:\s*"password"/);
  assert.match(appSource, /aria-controls="password"/);
  assert.match(appSource, /aria-pressed=\{showAuthPassword\}/);
  assert.match(appSource, /aria-label=\{showAuthPassword\?"Ocultar senha":"Mostrar senha"\}/);
});
