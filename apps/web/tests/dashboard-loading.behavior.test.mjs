import test from "node:test";
import assert from "node:assert/strict";
import {
  createRequestSequence,
  loadAuxiliaryDashboardResources,
  handleAuxiliaryDashboardError,
  handleCoreDashboardError,
  requestMovementPage,
  buildMovementPageUrl,
} from "../src/dashboard-loading.js";

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

test("a shopping-list failure is isolated from a concurrently completing core load", async () => {
  let financialLoaded = false;
  const auxiliary = loadAuxiliaryDashboardResources(async (path) => {
    if (path === "/planning/shopping-lists") throw new Error("shopping service unavailable");
    return [];
  });

  const financial = Promise.resolve().then(() => {
    financialLoaded = true;
    return { balance: "123.45" };
  });

  const outcomes = await Promise.allSettled([financial, auxiliary]);
  assert.deepEqual(outcomes[0], { status: "fulfilled", value: { balance: "123.45" } });
  assert.equal(outcomes[1].status, "rejected");
  assert.match(outcomes[1].reason.message, /shopping service unavailable/);
  assert.equal(financialLoaded, true);
});

test("a catalog failure is isolated from the core account load", async () => {
  const core = Promise.resolve({ accounts: [{ id: "account-1" }] });
  const auxiliary = loadAuxiliaryDashboardResources(async (path) => {
    if (path === "/catalog/products?limit=100") throw new Error("catalog unavailable");
    return [];
  });

  const outcomes = await Promise.allSettled([core, auxiliary]);
  assert.deepEqual(outcomes[0], { status: "fulfilled", value: { accounts: [{ id: "account-1" }] } });
  assert.equal(outcomes[1].status, "rejected");
  assert.match(outcomes[1].reason.message, /catalog unavailable/);
});

test("a retry can recover the auxiliary group without reloading financial data", async () => {
  let attempts = 0;
  let financialLoads = 0;
  const loadCore = async () => {
    financialLoads += 1;
    return { balance: "123.45" };
  };
  await loadCore();
  const request = async (path) => {
    attempts += 1;
    if (attempts === 1) throw new Error("temporary outage");
    return path.includes("shopping-lists") ? [{ id: "list-1" }] : [{ id: "product-1" }];
  };

  await assert.rejects(loadAuxiliaryDashboardResources(request), /temporary outage/);
  const recovered = await loadAuxiliaryDashboardResources(request);

  assert.equal(financialLoads, 1);
  assert.deepEqual(recovered.shoppingLists, [{ id: "list-1" }]);
  assert.deepEqual(recovered.catalogProducts, [{ id: "product-1" }]);
});

test("a newer request invalidates an older in-flight response", async () => {
  const sequence = createRequestSequence();
  const oldRequest = deferred();
  const newRequest = deferred();
  const committed = [];

  const oldId = sequence.next();
  const oldWork = oldRequest.promise.then((value) => {
    if (sequence.isCurrent(oldId)) committed.push(value);
  });

  const newId = sequence.next();
  const newWork = newRequest.promise.then((value) => {
    if (sequence.isCurrent(newId)) committed.push(value);
  });

  newRequest.resolve("new");
  await newWork;
  oldRequest.resolve("old");
  await oldWork;

  assert.deepEqual(committed, ["new"]);
});


test("a failed financial refresh marks retained values as potentially stale", async () => {
  const messages = [];
  const users = [];
  handleCoreDashboardError(new Error("network unavailable"), () => true, {
    setDataError: (message) => messages.push(message),
    setUser: (user) => users.push(user),
  });
  assert.match(messages[0], /valores exibidos podem estar desatualizados/);
  assert.deepEqual(users, []);
});

test("a core HTTP 401 shows the stale warning and ends the session", () => {
  const messages = [];
  const users = [];
  const unauthorized = Object.assign(new Error("unauthorized"), { status: 401 });
  handleCoreDashboardError(unauthorized, () => true, {
    setDataError: (message) => messages.push(message),
    setUser: (user) => users.push(user),
  });
  assert.match(messages[0], /dados financeiros/);
  assert.deepEqual(users, [null]);
});

test("an auxiliary HTTP 401 ends the session instead of presenting partial success", () => {
  const auxiliaryErrors = [];
  const dataErrors = [];
  const users = [];
  const unauthorized = Object.assign(new Error("unauthorized"), { status: 401 });
  handleAuxiliaryDashboardError(unauthorized, () => true, {
    setAuxiliaryDataError: (message) => auxiliaryErrors.push(message),
    setDataError: (message) => dataErrors.push(message),
    setUser: (user) => users.push(user),
  });
  assert.deepEqual(users, [null]);
  assert.match(dataErrors[0], /sessão expirou/);
  assert.match(auxiliaryErrors[0], /unauthorized/);
});

test("a stale core error cannot replace current dashboard state", () => {
  const calls = [];
  handleCoreDashboardError(new Error("late failure"), () => false, {
    setDataError: (message) => calls.push(message),
    setUser: (user) => calls.push(user),
  });
  assert.deepEqual(calls, []);
});

test("movement filters are committed only after a successful current page response", async () => {
  const state = { filters: "old", rows: ["old"], busy: true };
  await requestMovementPage({
    loadPage: async () => ({ items: ["new"], total: 1, offset: 0 }),
    isCurrent: () => true,
    onSuccess: (page) => { state.filters = "new"; state.rows = page.items; },
    onError: () => assert.fail("unexpected error"),
    onSettled: () => { state.busy = false; },
  });
  assert.deepEqual(state, { filters: "new", rows: ["new"], busy: false });
});

test("clearing filters leaves controls and results untouched when the unfiltered page fails", async () => {
  const state = { filters: "search=rent", rows: ["filtered"], busy: true };
  await requestMovementPage({
    loadPage: async () => { throw new Error("service unavailable"); },
    isCurrent: () => true,
    onSuccess: () => assert.fail("must not clear on failed request"),
    onError: (error) => { state.error = error.message; },
    onSettled: () => { state.busy = false; },
  });
  assert.deepEqual(state, {
    filters: "search=rent", rows: ["filtered"], busy: false, error: "service unavailable",
  });
});

test("an older movement response cannot commit or clear the current loading state", async () => {
  const pending = deferred();
  let current = false;
  const calls = [];
  const work = requestMovementPage({
    loadPage: () => pending.promise,
    isCurrent: () => current,
    onSuccess: () => calls.push("success"),
    onError: () => calls.push("error"),
    onSettled: () => calls.push("settled"),
  });
  current = false;
  pending.resolve({ items: [], total: 0, offset: 0 });
  await work;
  assert.deepEqual(calls, []);
});


test("financial dashboard refresh rebuilds the first page from last successfully applied filters", async () => {
  const appliedFilters = new URLSearchParams({ search: "rent", transaction_type: "expense", account_id: "cash-1" }).toString();
  const url = buildMovementPageUrl(appliedFilters);
  const parsed = new URL(url, "https://sfi.test");
  assert.equal(parsed.pathname, "/finance/transactions/page");
  assert.equal(parsed.searchParams.get("search"), "rent");
  assert.equal(parsed.searchParams.get("transaction_type"), "expense");
  assert.equal(parsed.searchParams.get("account_id"), "cash-1");
  assert.equal(parsed.searchParams.get("limit"), "200");
  assert.equal(parsed.searchParams.get("offset"), "0");
});

test("financial dashboard refresh starts unfiltered only when no filters were successfully applied", () => {
  const parsed = new URL(buildMovementPageUrl(""), "https://sfi.test");
  assert.equal(parsed.pathname, "/finance/transactions/page");
  assert.equal(parsed.searchParams.get("limit"), "200");
  assert.equal(parsed.searchParams.get("offset"), "0");
  assert.equal(parsed.searchParams.has("search"), false);
});
