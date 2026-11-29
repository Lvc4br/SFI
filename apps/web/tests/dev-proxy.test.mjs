import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const viteConfig = await readFile(new URL("../vite.config.ts", import.meta.url), "utf8");
const apiClient = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
const envExample = await readFile(new URL("../.env.example", import.meta.url), "utf8");

test("development API uses a same-origin proxy for localhost and LAN clients", () => {
  assert.match(viteConfig, /"\/api"\s*:\s*\{/);
  assert.match(viteConfig, /target:\s*"http:\/\/127\.0\.0\.1:8000"/);
  assert.match(viteConfig, /changeOrigin:\s*true/);
  assert.match(apiClient, /VITE_API_URL\s*\?\?\s*""/);
  assert.match(apiClient, /const API = API_URL \+ "\/api\/v1"/);
  assert.match(envExample, /VITE_API_URL=$/m);
});
