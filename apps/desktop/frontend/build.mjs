import { cp, mkdir, readFile, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = dirname(fileURLToPath(import.meta.url));
const sourceUi = join(root, "..", "src-tauri", "ui");
const output = join(root, "..", "src-tauri", "ui-dist");
const apiPackage = join(root, "node_modules", "@tauri-apps", "api");

const htmlPath = join(sourceUi, "index.html");
const configPath = join(root, "..", "src-tauri", "tauri.conf.json");
const [html, tauriConfig] = await Promise.all([
  readFile(htmlPath, "utf8"),
  readFile(configPath, "utf8").then(JSON.parse),
]);

if (
  /<script\b(?![^>]*\bsrc\s*=)[^>]*>/i.test(html)
  || /<style\b/i.test(html)
  || /\son[a-z]+\s*=/i.test(html)
  || /\sstyle\s*=/i.test(html)
  || /(?:src|href)\s*=\s*["']https?:\/\//i.test(html)
) {
  throw new Error("The Desktop setup HTML must use local external assets without inline code or remote resources.");
}

const csp = tauriConfig.app?.security?.csp;
if (typeof csp !== "string") {
  throw new Error("The Desktop setup CSP must be a string.");
}

const directives = new Map();
for (const directive of csp.split(";")) {
  const trimmed = directive.trim();
  if (!trimmed) continue;
  const [rawName, ...sources] = trimmed.split(/\\s+/);
  const name = rawName.toLowerCase();
  if (directives.has(name)) {
    throw new Error(`The Desktop setup CSP must not repeat the ${name} directive.`);
  }
  directives.set(name, new Set(sources.map((source) => source.toLowerCase())));
}

for (const name of ["script-src", "style-src"]) {
  if (!directives.has(name)) {
    throw new Error(`The Desktop setup CSP must define ${name} explicitly.`);
  }
}

for (const name of [
  "script-src",
  "script-src-elem",
  "script-src-attr",
  "style-src",
  "style-src-elem",
  "style-src-attr",
]) {
  if (directives.get(name)?.has("'unsafe-inline'")) {
    throw new Error(`The Desktop setup CSP must not allow inline content through ${name}.`);
  }
}

const connectSources = directives.get("connect-src") ?? new Set();
if (!connectSources.has("ipc:") || !connectSources.has("http://ipc.localhost")) {
  throw new Error("The Desktop setup CSP must allow Tauri IPC through ipc: and http://ipc.localhost.");
}

await rm(output, { recursive: true, force: true });
await mkdir(join(output, "tauri-api"), { recursive: true });
await cp(join(sourceUi, "index.html"), join(output, "index.html"));
await cp(join(sourceUi, "styles.css"), join(output, "styles.css"));
await cp(join(sourceUi, "app.js"), join(output, "app.js"));
await cp(apiPackage, join(output, "tauri-api"), { recursive: true });

console.log("SFI Desktop setup assets built with the pinned @tauri-apps/api package.");
