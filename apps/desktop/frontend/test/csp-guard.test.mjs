import test from "node:test";
import assert from "node:assert/strict";
import { validateDesktopCsp } from "../csp-guard.mjs";

const valid = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ipc: http://ipc.localhost";

test("accepts the strict Tauri IPC policy", () => {
  assert.equal(validateDesktopCsp(valid), true);
});

test("rejects repeated directives regardless of directive-name casing", () => {
  assert.throws(
    () => validateDesktopCsp(`${valid}; SCRIPT-src 'self'`),
    /must not repeat the script-src directive/,
  );
});

test("requires explicit script-src and style-src directives", () => {
  assert.throws(() => validateDesktopCsp("default-src 'self'; style-src 'self'; connect-src ipc: http://ipc.localhost"), /script-src explicitly/);
  assert.throws(() => validateDesktopCsp("default-src 'self'; script-src 'self'; connect-src ipc: http://ipc.localhost"), /style-src explicitly/);
});

for (const directive of ["script-src", "script-src-elem", "script-src-attr", "style-src", "style-src-elem", "style-src-attr"]) {
  test(`rejects unsafe-inline in ${directive}`, () => {
    const policy = directive === "script-src"
      ? valid.replace("script-src 'self'", "script-src 'unsafe-inline'")
      : valid.replace("style-src 'self'", `style-src 'self'; ${directive} 'unsafe-inline'`);
    assert.throws(() => validateDesktopCsp(policy), /must not allow inline content/);
  });
}

test("rejects IPC source lookalikes", () => {
  assert.throws(
    () => validateDesktopCsp(valid.replace("http://ipc.localhost", "http://ipc.localhost.attacker.invalid")),
    /must allow Tauri IPC/,
  );
  assert.throws(
    () => validateDesktopCsp(valid.replace("ipc:", "xipc:")),
    /must allow Tauri IPC/,
  );
});

test("rejects malformed directive names and non-string policies", () => {
  assert.throws(() => validateDesktopCsp(valid + "; bad_name 'self'"), /invalid directive name/);
  assert.throws(() => validateDesktopCsp(null), /must be a string/);
});
