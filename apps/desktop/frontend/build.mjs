import { cp, mkdir, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = dirname(fileURLToPath(import.meta.url));
const sourceUi = join(root, "..", "src-tauri", "ui");
const output = join(root, "..", "src-tauri", "ui-dist");
const apiPackage = join(root, "node_modules", "@tauri-apps", "api");

await rm(output, { recursive: true, force: true });
await mkdir(join(output, "tauri-api"), { recursive: true });
await cp(join(sourceUi, "index.html"), join(output, "index.html"));
await cp(join(sourceUi, "styles.css"), join(output, "styles.css"));
await cp(join(sourceUi, "app.js"), join(output, "app.js"));
await cp(apiPackage, join(output, "tauri-api"), { recursive: true });

console.log("SFI Desktop setup assets built with the pinned @tauri-apps/api package.");
