import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const styles = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("mobile navigation keeps four primary destinations and exposes the remaining destinations through Mais", () => {
  assert.match(app, /navigation\.slice\(0,4\)\.map/);
  assert.match(app, /navigation\.slice\(4\)\.map/);
  assert.match(app, /aria-expanded=\{mobileMoreOpen\}/);
  assert.match(app, /aria-controls="mobile-more-menu"/);
  assert.match(app, /setMobileMoreOpen\(false\)/);
});

test("mobile More menu remains reachable and adapts to safe areas", () => {
  assert.match(styles, /\.mobile-nav-more\{position:relative/);
  assert.match(styles, /\.mobile-more-menu\{/);
  assert.match(styles, /env\(safe-area-inset-bottom\)/);
  assert.match(styles, /grid-template-columns:repeat\(5,minmax\(0,1fr\)\)/);
});
