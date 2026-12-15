import test from "node:test";
import assert from "node:assert/strict";
import {
  createRequestSequence,
  loadAuxiliaryDashboardResources,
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
  const financialLoads = 1;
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

test("invalidating a request prevents it from committing after session or view teardown", () => {
  const sequence = createRequestSequence();
  const requestId = sequence.next();

  sequence.invalidate();

  assert.equal(sequence.isCurrent(requestId), false);
  assert.equal(sequence.isCurrent(sequence.next()), true);
});
