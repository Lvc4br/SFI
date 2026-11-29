const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const FRONTEND_URL = process.env.FRONTEND_URL || "http://127.0.0.1:4173";
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";
const EMAIL = "browser-session-e2e@example.com";
const PASSWORD = "BrowserSessionE2E123";

function attachDiagnostics(page, label) {
  page.on("console", (message) => {
    process.stdout.write(`[${label} console] ${message.type()}: ${message.text()}\\n`);
  });
  page.on("pageerror", (error) => {
    process.stdout.write(`[${label} pageerror] ${error.stack || error}\\n`);
  });
  page.on("request", async (request) => {
    if (request.url().includes("/api/v1/auth/session/refresh")) {
      const headers = await request.allHeaders();
      const cookieNames = (headers.cookie || "")
        .split(";")
        .map((part) => part.split("=")[0].trim())
        .filter(Boolean);
      process.stdout.write(`[${label} refresh request] cookies=${cookieNames.join(",")}\\n`);
    }
  });
  page.on("requestfailed", (request) => {
    process.stdout.write(`[${label} requestfailed] ${request.method()} ${request.url()} ${request.failure()?.errorText || ""}\\n`);
  });
  page.on("response", async (response) => {
    if (response.url().includes("/api/v1/auth/")) {
      process.stdout.write(`[${label} response] ${response.status()} ${response.request().method()} ${response.url()}\\n`);
      if (response.url().includes("/session/refresh") && response.status() >= 400) {
        try {
          process.stdout.write(`[${label} refresh error] ${await response.text()}\\n`);
        } catch (error) {
          process.stdout.write(`[${label} refresh body unavailable] ${String(error)}\\n`);
        }
      }
    }
  });
}

async function waitForAuthenticated(page, label) {
  try {
    await page.getByRole("button", { name: "Sair da conta" }).waitFor({
      state: "visible",
      timeout: 30000,
    });
  } catch (error) {
    process.stdout.write(`[${label}] page text before timeout:\\n${await page.locator("body").innerText()}\\n`);
    throw error;
  }
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();
  attachDiagnostics(page, "tab-1");

  try {
    await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Criar conta", exact: true }).click();
    await page.getByLabel("E-mail").fill(EMAIL);
    await page.getByRole("textbox", { name: "Senha" }).fill(PASSWORD);
    await page.getByRole("button", { name: "Criar minha conta" }).click();
    await waitForAuthenticated(page, "tab-1");

    const initialCookies = await context.cookies();
    const accessCookie = initialCookies.find((cookie) => cookie.name === "sfi_access");
    const initialRefreshCookie = initialCookies.find((cookie) => cookie.name === "sfi_refresh");
    const csrfCookie = initialCookies.find((cookie) => cookie.name === "sfi_csrf");

    assert.ok(accessCookie, "access cookie must be present");
    assert.ok(initialRefreshCookie, "refresh cookie must be present");
    assert.ok(csrfCookie, "CSRF cookie must be present");
    assert.equal(accessCookie.httpOnly, true, "access cookie must be HttpOnly");
    assert.equal(initialRefreshCookie.httpOnly, true, "refresh cookie must be HttpOnly");
    assert.equal(csrfCookie.httpOnly, false, "CSRF cookie must remain readable by the app");

    const directRefresh = await page.evaluate(async (apiUrl) => {
      const csrfResponse = await fetch(apiUrl + "/api/v1/auth/session/csrf", {
        credentials: "include",
      });
      const csrfBody = await csrfResponse.json();
      const response = await fetch(apiUrl + "/api/v1/auth/session/refresh", {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": csrfBody.csrf_token },
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    }, API_URL);
    assert.equal(
      directRefresh.status,
      200,
      `refresh endpoint must accept the browser cookie: ${JSON.stringify(directRefresh.body)}`,
    );
    const refreshBeforeConcurrent = (await context.cookies()).find(
      (cookie) => cookie.name === "sfi_refresh",
    );
    assert.ok(refreshBeforeConcurrent, "refresh cookie must remain after direct refresh");

    await page.goto(FRONTEND_URL + "/api/v1", { waitUntil: "domcontentloaded" });
    const browserVisibleState = await page.evaluate(() => ({
      cookie: document.cookie,
      localStorage: Object.entries(localStorage),
      sessionStorage: Object.entries(sessionStorage),
    }));
    assert.match(browserVisibleState.cookie, /sfi_csrf=/);
    assert.doesNotMatch(browserVisibleState.cookie, /sfi_access|sfi_refresh/);
    const serializedStorage = JSON.stringify([
      browserVisibleState.localStorage,
      browserVisibleState.sessionStorage,
    ]);
    assert.doesNotMatch(serializedStorage, /access_token|refresh_token|sfi-access|sfi-refresh/i);

    await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
    const refreshCalls = [];
    await context.route("**/api/v1/auth/session/refresh", async (route) => {
      if (route.request().method() === "POST") {
        refreshCalls.push(route.request().url());
      }
      await route.continue();
    });

    await context.addCookies([{
      name: "sfi_access",
      value: "expired.invalid.token",
      domain: "127.0.0.1",
      path: "/api/v1",
      httpOnly: true,
      secure: false,
      sameSite: "Lax",
    }]);

    const secondPage = await context.newPage();
    attachDiagnostics(secondPage, "tab-2");
    const lockSupport = await page.evaluate(() => ({
      secureContext: window.isSecureContext,
      webLocks: typeof navigator.locks?.request === "function",
    }));
    process.stdout.write(`Browser lock support: ${JSON.stringify(lockSupport)}\\n`);
    await Promise.all([
      page.reload({ waitUntil: "domcontentloaded" }),
      secondPage.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" }),
    ]);
    await Promise.all([
      waitForAuthenticated(page, "tab-1 after refresh"),
      waitForAuthenticated(secondPage, "tab-2 after refresh"),
    ]);

    const refreshedCookies = await context.cookies();
    const refreshedAccess = refreshedCookies.find((cookie) => cookie.name === "sfi_access");
    const refreshedRefresh = refreshedCookies.find((cookie) => cookie.name === "sfi_refresh");
    assert.ok(refreshedAccess && refreshedRefresh, "session cookies must survive concurrent tab refresh");
    assert.notEqual(refreshedAccess.value, "expired.invalid.token");
    assert.notEqual(refreshedRefresh.value, refreshBeforeConcurrent.value, "refresh token must rotate");
    assert.equal(refreshCalls.length, 1, "Web Locks should serialize concurrent refreshes across tabs");

    await secondPage.getByRole("button", { name: "Sair da conta" }).click();
    await secondPage.waitForFunction(async (apiUrl) => {
      const response = await fetch(apiUrl + "/api/v1/auth/me", { credentials: "include" });
      return response.status === 401;
    }, API_URL);

    const afterLogout = await context.cookies();
    assert.equal(afterLogout.some((cookie) => cookie.name === "sfi_access"), false);
    assert.equal(afterLogout.some((cookie) => cookie.name === "sfi_refresh"), false);
    assert.equal(afterLogout.some((cookie) => cookie.name === "sfi_csrf"), true);

    await page.reload({ waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Criar conta", exact: true }).waitFor({
      state: "visible",
      timeout: 20000,
    });

    process.stdout.write("Browser session E2E passed: HttpOnly cookies, no JS token storage, cross-tab refresh and logout.\n");
  } finally {
    await context.close();
    await browser.close();
  }
})().catch((error) => {
  process.stderr.write(String(error && error.stack ? error.stack : error) + "\n");
  process.exitCode = 1;
});
