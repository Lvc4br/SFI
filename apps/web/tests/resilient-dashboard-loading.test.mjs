import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const api = await readFile(new URL("../src/api.ts", import.meta.url), "utf8");
const dashboardLoading = await readFile(new URL("../src/dashboard-loading.js", import.meta.url), "utf8");

test("dashboard core loading is independent from shopping lists and catalog", () => {
  const loader = app.slice(app.indexOf("const loadAuxiliaryData"), app.indexOf("useEffect(()=>{\n    request<User>"));
  const corePromise = loader.slice(loader.indexOf("const [s,ps,t,a,c,b,r,f,tr]"), loader.indexOf("]);"));
  assert.doesNotMatch(corePromise, /shopping-lists|catalog\/products/);
  assert.match(loader, /loadAuxiliaryDashboardResources<ShoppingList\[\],CatalogProduct\[\]>\(request\)/);
  assert.match(dashboardLoading, /request\("\/planning\/shopping-lists"\)/);
  assert.match(dashboardLoading, /request\("\/catalog\/products\?limit=100"\)/);
  assert.match(loader, /auxiliaryDataSequence/);
});

test("financial values are explicitly marked potentially stale when core refresh fails", () => {
  assert.match(dashboardLoading, /valores exibidos podem estar desatualizados/);
});

test("auxiliary loading has independent retry, loading and error states", () => {
  assert.match(app, /auxiliaryDataBusy/);
  assert.match(app, /auxiliaryDataError/);
  assert.match(app, /podem estar desatualizados/);
  assert.match(app, /onClick=\{\(\)=>void loadAuxiliaryData\(\)\}/);
});

test("auxiliary session expiry returns the app to authentication instead of partial success", () => {
  assert.match(api, /export class ApiError extends Error/);
  assert.match(api, /throw new ApiError\(message, response\.status\)/);
  assert.match(app, /handleAuxiliaryDashboardError/);
  assert.match(dashboardLoading, /error\.status === 401/);
  assert.match(dashboardLoading, /setUser\(null\)/);
});

test("dashboard refresh preserves the currently applied server-side movement filters", () => {
  assert.match(app, /buildMovementPageUrl\(activeTransactionFiltersRef\.current\)/);
  assert.match(dashboardLoading, /new URLSearchParams\(filters\)/);
  assert.match(app, /setActiveTransactionFilters\(filters\)/);
  assert.match(app, /activeTransactionFiltersRef\.current=filters/);
});
