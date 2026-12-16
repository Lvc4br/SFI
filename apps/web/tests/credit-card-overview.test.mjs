import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const panel = await readFile(new URL("../src/CreditCardsPanel.tsx", import.meta.url), "utf8");
const styles = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("credit card overview keeps registered limit, invoice debt and payments distinct", () => {
  assert.match(panel, /LIMITE CADASTRADO/);
  assert.match(panel, /PENDENTE NAS FATURAS/);
  assert.match(panel, /PAGO NAS FATURAS/);
  assert.match(panel, /invoiceTotals\.outstanding/);
  assert.match(panel, /invoiceTotals\.paid/);
  assert.match(panel, /Limite informado no cadastro do cartão/);
  assert.doesNotMatch(panel, /Limite disponível/);
});

test("credit card invoice summary uses the linked account currency and waits for loading", () => {
  assert.match(panel, /selectedAccount\?\.currency\|\|"BRL"/);
  assert.match(panel, /!invoiceLoading&&<section className="credit-card-overview"/);
  assert.match(panel, /setInvoiceLoading\(true\)/);
  assert.match(panel, /setInvoiceLoading\(false\)/);
  assert.match(panel, /Carregando faturas do cartão/);
});

test("credit card overview adapts to narrow screens", () => {
  assert.match(styles, /\.credit-card-overview\{display:grid;grid-template-columns:repeat\(3,minmax\(0,1fr\)\)/);
  assert.match(styles, /@media\(max-width:700px\)\{\.credit-card-overview\{grid-template-columns:1fr/);
});

test("switching cards clears the previous card invoice context before loading the next one", () => {
  assert.match(panel, /setInvoices\(\[\]\);setExpandedInvoiceId\(""\);setError\(""\);setInvoiceLoading\(true\);setSelectedId\(card\.id\)/);
  assert.match(panel, /setInvoices\(\[\]\);setExpandedInvoiceId\(""\);setInvoiceLoading\(true\);setSelectedId\(created\.id\)/);
});


test("credit card purchase reversal requires confirmation and preserves payment history", () => {
  assert.match(panel, /Estornar integralmente/);
  assert.match(panel, /os pagamentos bancários já feitos não serão desfeitos/);
  assert.match(panel, /\/purchases\/.*\/reverse\?idempotency_key=/);
  assert.match(panel, /crypto\.randomUUID\(\)/);
  assert.match(panel, /Estorno registrado/);
  assert.match(panel, /Crédito aplicado:/);
  assert.match(panel, /Estornada/);
});

test("credit card invoice overview exposes credit balance and tablet layout", () => {
  assert.match(panel, /CRÉDITO NAS FATURAS/);
  assert.match(panel, /invoiceTotals\.credit/);
  assert.match(panel, /credit_amount/);
  assert.match(styles, /@media\(max-width:1000px\)\{\.credit-card-overview\{grid-template-columns:repeat\(2,minmax\(0,1fr\)\)\}\}/);
});
