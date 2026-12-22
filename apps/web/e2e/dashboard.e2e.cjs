const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const frontendUrl = process.env.FRONTEND_URL || "http://127.0.0.1:4173";
const creditCardRequests = [];
const browserPageErrors = [];
const browserConsoleErrors = [];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  page.on("pageerror", (error) => browserPageErrors.push(error.stack || error.message));
  page.on("console", (message) => { if (message.type() === "error") browserConsoleErrors.push(message.text()); });
  let shoppingFailures = 1;
  let catalogUnauthorized = false;
  let summaryFailures = 0;
  let unfilteredMovementFailures = 0;
  let financialLoads = 0;
  let reversalRequests = 0;
  const reversalIdempotencyKeys = [];
  let reversalRecorded = false;
  const movementUrls = [];
  const debtPaymentAttempts = [];
  const goalContributionAttempts = [];
  let debtPaymentFailureCount = 1;
  let goalContributionFailureCount = 1;

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const method = request.method();
    if (path.startsWith("/credit-cards")) creditCardRequests.push({ method, path });
    const json = (status, body) => route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(body),
    });

    if (path === "/auth/me" && method === "GET") return json(401, { detail: "Sessão ausente" });
    if (path === "/auth/session/csrf" && method === "GET") return json(200, { csrf_token: "e2e-csrf-token" });
    if (path === "/auth/session/login" && method === "POST") {
      return json(200, {
        expires_in: 900,
        user: { id: "user-e2e", email: "dashboard-e2e@example.test", is_active: true, created_at: "2026-12-01T00:00:00Z" },
      });
    }
    if (path === "/credit-cards" && method === "GET") {
      return json(200, [{ id: "card-e2e", account_id: "credit-account-e2e", name: "Cartão E2E", credit_limit: "3000.00", closing_day: 25, due_day: 5, timezone: "America/Sao_Paulo" }]);
    }
    if (path === "/credit-cards/card-e2e/invoices" && method === "GET") {
      return json(200, [{
        id: "invoice-e2e", credit_card_id: "card-e2e",
        period_start: "2026-12-01", period_end: "2026-12-31", due_date: "2027-01-05",
        total_amount: reversalRecorded ? "0.00" : "100.00",
        paid_amount: "0.00", outstanding_amount: reversalRecorded ? "0.00" : "100.00",
        credit_amount: "0.00", status: reversalRecorded ? "credited" : "open",
      }]);
    }
    if (path === "/credit-cards/card-e2e/invoices/invoice-e2e/installments" && method === "GET") {
      return json(200, [{
        id: "installment-e2e", purchase_id: "purchase-e2e", installment_number: 1,
        amount: "100.00", reversed_amount: reversalRecorded ? "100.00" : "0.00",
        net_amount: reversalRecorded ? "0.00" : "100.00",
        description: "Compra de teste", purchased_at: "2026-12-10T12:00:00Z", category_id: null,
      }]);
    }
    if (path === "/credit-cards/card-e2e/purchases/purchase-e2e/reverse" && method === "POST") {
      reversalRequests += 1;
      reversalIdempotencyKeys.push(url.searchParams.get("idempotency_key"));
      reversalRecorded = true;
      if (reversalRequests === 1) return route.abort("failed");
      return json(201, { id: "reversal-e2e", amount: "100.00", status: "reversed", allocations: [{ invoice_id: "invoice-e2e", amount: "100.00" }] });
    }
    if (path === "/planning/shopping-lists" && method === "GET") {
      if (shoppingFailures > 0) {
        shoppingFailures -= 1;
        return json(503, { detail: "Falha simulada nas listas" });
      }
      return json(200, []);
    }
    if (path === "/catalog/products" && method === "GET") {
      if (catalogUnauthorized) return json(401, { detail: "Sessão expirada no catálogo" });
      return json(200, []);
    }
    if (path.startsWith("/finance/summary") && method === "GET") {
      financialLoads += 1;
      if (summaryFailures > 0) {
        summaryFailures -= 1;
        return json(503, { detail: "Falha simulada no resumo financeiro" });
      }
      return json(200, {
        start_date: "2026-12-01",
        end_date: "2026-12-31",
        reporting_basis: "historical",
        totals_by_currency: [{ currency: "BRL", income_total: "5000.00", expense_total: "1200.00", net_flow: "3800.00" }],
        account_balances: [{ account_id: "account-e2e", name: "Conta principal", account_type: "checking", currency: "BRL", opening_balance: "1000.00", income_total: "5000.00", expense_total: "1200.00", balance: "4800.00", balance_kind: "cash" }],
        spending_by_category: [],
      });
    }
    if (path === "/finance/accounts" && method === "GET") {
      return json(200, [
        { id: "account-e2e", name: "Conta principal", account_type: "checking", currency: "BRL", opening_balance: "1000.00", created_at: "2026-12-01T00:00:00Z" },
        { id: "credit-account-e2e", name: "Cartão E2E", account_type: "credit", currency: "BRL", opening_balance: "0.00", created_at: "2026-12-01T00:00:00Z" },
      ]);
    }
    if (path === "/finance/categories" && method === "GET") return json(200, []);
    if (path.startsWith("/finance/budgets") && method === "GET") return json(200, []);
    if (path.startsWith("/finance/recurrences") && method === "GET") return json(200, []);
    if (path.startsWith("/finance/cash-flow/forecast") && method === "GET") {
      return json(200, { start_date: "2026-12-15", end_date: "2027-01-14", occurrences: [], totals_by_currency: [] });
    }
    if (path.startsWith("/finance/transfers") && method === "GET") return json(200, []);
    if (path === "/wealth/debts" && method === "GET") {
      return json(200, [{
        id: "debt-e2e", name: "Empréstimo E2E", creditor: "Banco E2E",
        debt_type: "personal_loan", original_amount: "200.00", current_balance: "200.00",
        currency: "BRL", interest_rate_apr: null, due_day: null,
        start_date: "2026-12-01", target_end_date: null, status: "active",
      }]);
    }
    if (path === "/wealth/goals" && method === "GET") {
      return json(200, [{
        id: "goal-e2e", name: "Reserva E2E", target_amount: "1000.00",
        current_amount: "0.00", currency: "BRL", target_date: null,
        target_account_id: null, status: "active",
      }]);
    }
    if (path === "/wealth/patrimony" && method === "GET") return json(200, []);
    if (path === "/wealth/net-worth" && method === "GET") return json(200, { as_of: "2026-12-21", totals_by_currency: [] });
    if (path === "/wealth/investments/performance" && method === "GET") return json(200, { as_of_date: "2026-12-22", real_as_of_date: null, positions: [], by_currency: [] });
    if (path === "/wealth/debts/debt-e2e/payments" && method === "POST") {
      debtPaymentAttempts.push(JSON.parse(request.postData() || "{}"));
      if (debtPaymentFailureCount > 0) {
        debtPaymentFailureCount -= 1;
        return route.abort("failed");
      }
      return json(201, { id: "debt-payment-e2e", transaction_id: "debt-transaction-e2e", reversed_at: null });
    }
    if (path === "/wealth/goals/goal-e2e/contributions" && method === "POST") {
      goalContributionAttempts.push(JSON.parse(request.postData() || "{}"));
      if (goalContributionFailureCount > 0) {
        goalContributionFailureCount -= 1;
        return route.abort("failed");
      }
      return json(201, { id: "goal-contribution-e2e" });
    }
    if (path === "/finance/transactions/page" && method === "GET") {
      movementUrls.push(url);
      const search = url.searchParams.get("search") || "";
      if (!search && unfilteredMovementFailures > 0) {
        unfilteredMovementFailures -= 1;
        return json(503, { detail: "Falha simulada ao limpar filtros" });
      }
      const items = search.toLowerCase().includes("mercado") ? [{
        id: "transaction-e2e",
        transfer_id: null,
        reversal_of_transaction_id: null,
        account_id: "account-e2e",
        category_id: null,
        transaction_type: "expense",
        amount: "75.00",
        currency: "BRL",
        description: "Mercado filtrado",
        occurred_at: "2026-12-10T12:00:00Z",
        created_at: "2026-12-10T12:00:00Z",
      }] : [];
      return json(200, { items, total: items.length, limit: Number(url.searchParams.get("limit") || 200), offset: Number(url.searchParams.get("offset") || 0) });
    }

    return json(200, []);
  });

  try {
    await page.goto(frontendUrl, { waitUntil: "domcontentloaded" });
    await page.getByLabel("E-mail").fill("dashboard-e2e@example.test");
    await page.getByLabel("Senha", { exact: true }).fill("SenhaE2E123");
    await page.getByRole("button", { name: "Entrar", exact: true }).click();
    await page.getByRole("heading", { name: "Seu dinheiro, com mais clareza." }).waitFor();

    const auxiliaryNotice = page.getByRole("status").filter({ hasText: "dados de planejamento e catálogo" });
    await auxiliaryNotice.waitFor();
    const financialLoadsBeforeRetry = financialLoads;
    await auxiliaryNotice.getByRole("button", { name: "Tentar novamente" }).click();
    await auxiliaryNotice.waitFor({ state: "detached" });
    assert.equal(financialLoads, financialLoadsBeforeRetry, "retry auxiliar não deve recarregar dados financeiros");

    await page.getByRole("button", { name: "Movimentos", exact: true }).click();
    await page.getByLabel("Buscar movimentações").fill("Mercado");
    const filteredPage = page.waitForResponse((response) => response.url().includes("/finance/transactions/page") && response.request().method() === "GET");
    await page.getByRole("button", { name: "Aplicar filtros" }).click();
    await filteredPage;
    await page.getByText("Mercado filtrado", { exact: true }).waitFor();
    assert.equal(movementUrls.at(-1).searchParams.get("search"), "Mercado");

    unfilteredMovementFailures = 1;
    await page.getByRole("button", { name: "Limpar filtros" }).click();
    await page.getByRole("alert").filter({ hasText: "Falha simulada ao limpar filtros" }).waitFor();
    assert.equal(await page.getByLabel("Buscar movimentações").inputValue(), "Mercado", "falha ao limpar deve preservar os controles");
    await page.getByText("Mercado filtrado", { exact: true }).waitFor();

    const clearPage = page.waitForResponse((response) => response.url().includes("/finance/transactions/page") && response.request().method() === "GET");
    await page.getByRole("button", { name: "Limpar filtros" }).click();
    await clearPage;
    await page.waitForFunction(() => {
      const input = document.querySelector('input[aria-label="Buscar movimentações"]');
      return input instanceof HTMLInputElement && input.value === "";
    }, null, { timeout: 5000 });
    assert.equal(await page.getByLabel("Buscar movimentações").inputValue(), "", "limpeza bem-sucedida deve atualizar os controles");

    await page.getByLabel("Buscar movimentações").fill("Mercado");
    const reappliedPage = page.waitForResponse((response) => response.url().includes("/finance/transactions/page") && response.request().method() === "GET");
    await page.getByRole("button", { name: "Aplicar filtros" }).click();
    await reappliedPage;

    summaryFailures = 1;
    const failedRefreshPage = page.waitForResponse((response) => response.url().includes("/finance/transactions/page") && response.request().method() === "GET");
    await page.getByLabel("Selecionar período do relatório").selectOption({ index: 1 });
    await failedRefreshPage;
    const staleNotice = page.getByRole("alert").filter({ hasText: "valores exibidos podem estar desatualizados" });
    await staleNotice.waitFor();
    assert.equal(movementUrls.at(-1).searchParams.get("search"), "Mercado", "refresh financeiro deve preservar os filtros aplicados");

    const retryRefreshPage = page.waitForResponse((response) => response.url().includes("/finance/transactions/page") && response.request().method() === "GET");
    await staleNotice.getByRole("button", { name: "Tentar novamente" }).click();
    await retryRefreshPage;
    await staleNotice.waitFor({ state: "detached" });
    assert.equal(movementUrls.at(-1).searchParams.get("search"), "Mercado");

    await page.getByRole("button", { name: "Cartões", exact: true }).click();
    await page.getByRole("heading", { name: "Cartões e faturas" }).waitFor();
    await page.getByRole("button", { name: "Ver itens da fatura", exact: true }).click();
    const installmentsResponse = await page.waitForResponse((response) =>
      response.url().includes("/credit-cards/card-e2e/invoices/invoice-e2e/installments") &&
      response.request().method() === "GET",
    );
    assert.equal(installmentsResponse.status(), 200, "itens da fatura devem carregar com sucesso");
    const installmentsPayload = await installmentsResponse.json();
    assert.ok(Array.isArray(installmentsPayload), "API de parcelas deve retornar uma lista");
    assert.equal(installmentsPayload[0]?.description, "Compra de teste", "API deve retornar a compra simulada");
    const purchaseLine = page.locator(".invoice-line").filter({ hasText: "Compra de teste" });
    await purchaseLine.waitFor();
    assert.match(await purchaseLine.innerText(), /1ª parcela/);
    assert.match(await purchaseLine.innerText(), /R\$\s*100,00/);
    const reversalButton = page.getByRole("button", { name: "Estornar compra", exact: true });
    page.once("dialog", (dialog) => dialog.dismiss());
    await reversalButton.click();
    assert.equal(reversalRequests, 0, "cancelar a confirmação não deve enviar o estorno");
    page.once("dialog", (dialog) => dialog.accept());
    const firstAttemptFailed = page.waitForEvent("requestfailed", (request) =>
      request.url().includes("/credit-cards/card-e2e/purchases/purchase-e2e/reverse") &&
      request.method() === "POST",
    );
    await reversalButton.click();
    await firstAttemptFailed;
    assert.equal(reversalRequests, 1, "a primeira tentativa deve chegar ao servidor");
    await page.getByRole("alert").waitFor();
    page.once("dialog", (dialog) => dialog.accept());
    const retryResponse = page.waitForResponse((response) =>
      response.url().includes("/credit-cards/card-e2e/purchases/purchase-e2e/reverse") &&
      response.request().method() === "POST",
    );
    await page.getByRole("button", { name: "Estornar compra", exact: true }).click();
    const retryResult = await retryResponse;
    assert.equal(retryResult.status(), 201);
    assert.equal(reversalRequests, 2, "retry deve repetir a solicitação após resposta perdida");
    assert.ok(reversalIdempotencyKeys[0], "estorno deve enviar chave de idempotência");
    assert.equal(reversalIdempotencyKeys[1], reversalIdempotencyKeys[0], "retry deve reutilizar a mesma chave para reproduzir a resposta idempotente");
    await page.getByRole("status").filter({ hasText: "Estorno registrado" }).waitFor();
    await page.getByText("Total líquido", { exact: true }).waitFor();
    await page.getByRole("button", { name: "Ocultar itens", exact: true }).click();
    await page.getByRole("button", { name: "Ver itens da fatura", exact: true }).click();
    await page.getByRole("button", { name: "Estornada", exact: true }).waitFor();
    await page.locator(".invoice-status.credited").filter({ hasText: "Com crédito" }).waitFor();
    assert.equal(reversalRequests, 2, "recarregar a fatura não deve repetir o estorno");

    await page.getByRole("button", { name: "Patrimônio", exact: true }).click();
    await page.getByText("Empréstimo E2E", { exact: true }).waitFor();
    await page.getByLabel("Conta para pagar Empréstimo E2E").selectOption("account-e2e");
    await page.getByLabel("Valor do pagamento Empréstimo E2E").fill("50,00");
    const firstDebtAttempt = page.waitForEvent("requestfailed", event => event.url().includes("/wealth/debts/debt-e2e/payments"));
    await page.getByRole("button", { name: "Pagar", exact: true }).click();
    await firstDebtAttempt;
    assert.equal(await page.getByLabel("Valor do pagamento Empréstimo E2E").isDisabled(), true, "dados do pagamento devem ficar bloqueados até a confirmação do retry");
    const debtRetry = page.waitForResponse(response => response.url().includes("/wealth/debts/debt-e2e/payments") && response.status() === 201);
    await page.getByRole("button", { name: "Pagar", exact: true }).click();
    await debtRetry;
    assert.equal(debtPaymentAttempts.length, 2);
    assert.deepEqual(debtPaymentAttempts[1], debtPaymentAttempts[0], "retry de pagamento deve reutilizar a chave e o payload completos");

    await page.getByLabel("Aporte para Reserva E2E").fill("100,00");
    const firstGoalAttempt = page.waitForEvent("requestfailed", event => event.url().includes("/wealth/goals/goal-e2e/contributions"));
    await page.getByRole("button", { name: "Registrar aporte", exact: true }).click();
    await firstGoalAttempt;
    assert.equal(await page.getByLabel("Aporte para Reserva E2E").isDisabled(), true, "valor do aporte deve ficar bloqueado até a confirmação do retry");
    const goalRetry = page.waitForResponse(response => response.url().includes("/wealth/goals/goal-e2e/contributions") && response.status() === 201);
    await page.getByRole("button", { name: "Registrar aporte", exact: true }).click();
    await goalRetry;
    assert.equal(goalContributionAttempts.length, 2);
    assert.deepEqual(goalContributionAttempts[1], goalContributionAttempts[0], "retry de aporte deve reutilizar a chave e o payload completos");

    catalogUnauthorized = true;
    await page.getByLabel("Selecionar período do relatório").selectOption({ index: 2 });
    await page.getByRole("heading", { name: "Que bom ter você de volta." }).waitFor();
    assert.ok(await page.getByLabel("E-mail").isVisible(), "401 auxiliar deve encerrar a sessão e retornar ao login");

    process.stdout.write("Dashboard React E2E: carregamento independente, retry auxiliar, filtros no refresh, aviso de dados desatualizados e encerramento em 401 passaram.\\n");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  console.error("Credit-card E2E requests:", creditCardRequests);
  console.error("Browser page errors:", browserPageErrors);
  console.error("Browser console errors:", browserConsoleErrors);
  process.exitCode = 1;
});
