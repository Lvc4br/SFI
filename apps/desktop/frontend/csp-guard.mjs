const INLINE_SCRIPT_STYLE_DIRECTIVES = [
  "script-src",
  "script-src-elem",
  "script-src-attr",
  "style-src",
  "style-src-elem",
  "style-src-attr",
];

export function validateDesktopCsp(csp) {
  if (typeof csp !== "string") {
    throw new Error("The Desktop setup CSP must be a string.");
  }

  const directives = new Map();
  for (const directive of csp.split(";")) {
    const trimmed = directive.trim();
    if (!trimmed) continue;

    const [rawName, ...sources] = trimmed.split(/\\s+/);
    if (!/^[a-z][a-z0-9-]*$/i.test(rawName)) {
      throw new Error("The Desktop setup CSP contains an invalid directive name.");
    }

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

  for (const name of INLINE_SCRIPT_STYLE_DIRECTIVES) {
    if (directives.get(name)?.has("'unsafe-inline'")) {
      throw new Error(`The Desktop setup CSP must not allow inline content through ${name}.`);
    }
  }

  const connectSources = directives.get("connect-src") ?? new Set();
  if (!connectSources.has("ipc:") || !connectSources.has("http://ipc.localhost")) {
    throw new Error("The Desktop setup CSP must allow Tauri IPC through ipc: and http://ipc.localhost.");
  }

  return true;
}
