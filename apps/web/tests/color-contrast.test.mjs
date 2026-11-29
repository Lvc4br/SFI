import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const css = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");
const warmBlock = css.match(/\/\* SFI WARM[\s\S]*?:root\{([\s\S]*?)\}/)?.[1];

function token(name) {
  const value = warmBlock?.match(new RegExp(name + ":(#[0-9a-f]{6})"))?.[1];
  assert.ok(value, "missing warm theme token: " + name);
  return value;
}

function luminance(hex) {
  const channels = hex.match(/[0-9a-f]{2}/gi).map((part) => parseInt(part, 16) / 255);
  const linear = channels.map((channel) =>
    channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  );
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

function contrast(foreground, background) {
  const values = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

function assertReadable(name, foreground, backgrounds) {
  for (const background of backgrounds) {
    assert.ok(
      contrast(foreground, background) >= 4.5,
      name + " fails WCAG AA on " + background + ": " +
        contrast(foreground, background).toFixed(2)
    );
  }
}

test("warm theme text and semantic colors meet WCAG AA contrast", () => {
  const backgrounds = [
    token("--bg"),
    token("--surface"),
    token("--surface-muted"),
    token("--primary-soft"),
  ];
  assertReadable("primary text", token("--text"), backgrounds);
  assertReadable("muted text", token("--muted"), backgrounds);
  assertReadable("primary action", token("--primary"), backgrounds);

  const positive = [...css.matchAll(/\.positive\{color:(#[0-9a-f]{6})!important\}/g)].at(-1)?.[1];
  const negative = [...css.matchAll(/\.negative\{color:(#[0-9a-f]{6})!important\}/g)].at(-1)?.[1];
  assert.ok(positive, "missing warm positive color");
  assert.ok(negative, "missing warm negative color");
  assertReadable("positive amount", positive, backgrounds);
  assertReadable("negative amount", negative, backgrounds);
});
