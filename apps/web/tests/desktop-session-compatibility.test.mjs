import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const apiClient = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
const apiConfig = await readFile(
  new URL("../../../services/api/src/sfi_api/config.py", import.meta.url),
  "utf8",
);

test("desktop-compatible API client uses cookie credentials, not browser token storage", () => {
  assert.match(apiClient, /credentials:\s*"include"/);
  assert.match(apiClient, /export function token\(_key: string\): null/);
  assert.match(apiClient, /export function saveTokens\(_data: unknown\): void\s*\{\}/);
  assert.match(apiClient, /export function clearTokens\(\): void\s*\{\}/);
  assert.equal(["http://localhost", "https://localhost", "http://127.0.0.1", "https://127.0.0.1"].some(origin => apiClient.includes(origin)), false);
});

test("unsafe cookie-authenticated requests acquire and send a CSRF token", () => {
  assert.match(apiClient, /\/auth\/session\/csrf/);
  assert.match(apiClient, /X-CSRF-Token/);
  assert.match(apiClient, /const unsafe = !\["GET", "HEAD", "OPTIONS"\]\.includes\(method\)/);
  assert.match(apiClient, /credentials:\s*"include"/);
});

test("expired sessions are refreshed with cross-tab coordination before retry", () => {
  assert.match(apiClient, /\/auth\/session\/refresh/);
  assert.match(apiClient, /navigator\.locks/);
  assert.match(apiClient, /refreshInFlight/);
  assert.match(apiClient, /response\.status === 401[\s\S]*refreshAccessToken\(\)/);
  assert.match(apiClient, /Browsers without Web Locks[\s\S]*return false;/);
});

test("production cookie and CORS policy requires secure explicit HTTPS origins", () => {
  assert.match(apiConfig, /SameSite=None exige cookies Secure/);
  assert.match(apiConfig, /session_cookie_secure/);
  assert.match(apiConfig, /parsed\.scheme != "https"/);
  assert.match(apiConfig, /SFI_CORS_ORIGINS deve listar origens HTTPS explícitas/);
});

test("desktop builds must target an explicitly configured API origin, never a bundled local sidecar fallback", () => {
  assert.match(apiClient, /const API_URL = import\.meta\.env\.VITE_API_URL \?\? ""/);
  assert.match(apiClient, /const API = API_URL \+ .*api.*v1/);
  assert.equal(["http://localhost", "https://localhost", "http://127.0.0.1", "https://127.0.0.1"].some(origin => apiClient.includes(origin)), false);
});
