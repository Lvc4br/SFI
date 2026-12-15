const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const FRONTEND_URL = process.env.FRONTEND_URL || "http://127.0.0.1:4173";
const API_URL = process.env.API_URL || "http://127.0.0.1:8000";
const EMAIL = "browser-session-e2e@example.com";
const PASSWORD = "BrowserSessionE2E123";

async function waitForAuthenticated(page) {
  await page.getByRole("button", { name: "Sair da conta" }).waitFor({
    state: "visible",
    timeout: 30000,
  });
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext();
  const page = await context.newPage();

  try {
    await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
    await page.getByRole("button", { name: "Criar conta", exact: true }).click();
    await page.getByLabel("E-mail").fill(EMAIL);
    await page.getByRole("textbox", { name: "Senha" }).fill(PASSWORD);
    await page.getByRole("button", { name: "Criar minha conta" }).click();
    await waitForAuthenticated(page);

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

    const browserVisibleState = await page.evaluate(() => ({
      localStorage: Object.entries(localStorage),
      sessionStorage: Object.entries(sessionStorage),
    }));
    const serializedStorage = JSON.stringify([
      browserVisibleState.localStorage,
      browserVisibleState.sessionStorage,
    ]);
    assert.doesNotMatch(serializedStorage, /access_token|refresh_token|sfi-access|sfi-refresh/i);

    const accessBeforeConcurrent = (await context.cookies()).find(
      (cookie) => cookie.name === "sfi_access",
    );
    assert.ok(accessBeforeConcurrent, "access cookie must remain after direct refresh");

    let refreshSucceeded = false;
    const refreshCalls = [];
    await context.route("**/api/v1/auth/me", async (route) => {
      if (!refreshSucceeded && route.request().method() === "GET") {
        await route.fulfill({
          status: 401,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Simulated expired access token" }),
        });
        return;
      }
      await route.continue();
    });
    context.on("response", (response) => {
      if (
        response.url().includes("/api/v1/auth/session/refresh") &&
        response.request().method() === "POST" &&
        response.status() === 200
      ) {
        refreshSucceeded = true;
      }
    });
    await context.route("**/api/v1/auth/session/refresh", async (route) => {
      if (route.request().method() === "POST") {
        refreshCalls.push(route.request().url());
        // Keep the first rotation in flight long enough to exercise cross-tab locking.
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
      await route.continue();
    });

    const secondPage = await context.newPage();
    const lockSupport = await page.evaluate(() => ({
      secureContext: window.isSecureContext,
      webLocks: typeof navigator.locks?.request === "function",
    }));
    assert.equal(lockSupport.secureContext, true, "the browser test must run in a secure context");
    assert.equal(lockSupport.webLocks, true, "Chromium must expose Web Locks for the cross-tab test");
    await Promise.all([
      page.reload({ waitUntil: "domcontentloaded" }),
      secondPage.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" }),
    ]);
    await Promise.all([waitForAuthenticated(page), waitForAuthenticated(secondPage)]);

    const refreshedCookies = await context.cookies();
    const refreshedAccess = refreshedCookies.find((cookie) => cookie.name === "sfi_access");
    const refreshedRefresh = refreshedCookies.find((cookie) => cookie.name === "sfi_refresh");
    assert.ok(refreshedAccess && refreshedRefresh, "session cookies must survive concurrent tab refresh");
    assert.notEqual(refreshedAccess.value, accessBeforeConcurrent.value, "access token must rotate");
    assert.notEqual(refreshedRefresh.value, refreshBeforeConcurrent.value, "refresh token must rotate");
    assert.equal(
      refreshCalls.length,
      1,
      `Web Locks should serialize concurrent refreshes across tabs; got ${refreshCalls.length}`,
    );

    // Browsers without Web Locks must fail closed when an access token expires:
    // a per-tab promise cannot prevent another tab from rotating the same cookie.
    refreshSucceeded = false;
    const fallbackPage = await context.newPage();
    await fallbackPage.addInitScript(() => {
      Object.defineProperty(window.navigator, "locks", {
        configurable: true,
        value: undefined,
      });
    });
    const fallbackLockAvailable = await fallbackPage.evaluate(
      () => typeof navigator.locks?.request === "function",
    );
    assert.equal(fallbackLockAvailable, false, "fallback test must disable Web Locks");
    await fallbackPage.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
    await fallbackPage.getByRole("button", { name: "Criar conta", exact: true }).waitFor({
      state: "visible",
      timeout: 20000,
    });
    assert.equal(
      refreshCalls.length,
      1,
      "the client must not rotate a refresh token without cross-tab coordination",
    );

    const logoutResponsePromise = secondPage.waitForResponse((response) =>
      response.url().includes("/api/v1/auth/session/logout") &&
      response.request().method() === "POST",
    );
    await secondPage.getByRole("button", { name: "Sair da conta" }).click();
    const logoutResponse = await logoutResponsePromise;
    assert.equal(logoutResponse.status(), 204, "the UI logout action must revoke the browser session");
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
