import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const app = await readFile(new URL("../src/App.tsx", import.meta.url), "utf8");
const styles = await readFile(new URL("../src/styles.css", import.meta.url), "utf8");

test("mobile navigation keeps four primary destinations and exposes the remaining destinations through Mais", () => {
  assert.match(app, /navigation\.slice\(0,4\)\.map/);
  assert.match(app, /navigation\.slice\(4\)\.map/);
  assert.match(app, /aria-expanded=\{mobileMoreOpen\}/);
  assert.match(app, /aria-controls="mobile-more-menu"/);
  assert.match(app, /setMobileMoreOpen\(false\)/);
});

test("mobile More menu remains reachable and adapts to safe areas", () => {
  assert.match(styles, /\.mobile-nav-more\{position:relative/);
  assert.match(styles, /\.mobile-more-menu\{/);
  assert.match(styles, /env\(safe-area-inset-bottom\)/);
  assert.match(styles, /grid-template-columns:repeat\(5,minmax\(0,1fr\)\)/);
});


test("dashboard exposes safe quick actions and does not render unloaded balances as zero", () => {
  assert.match(app, /dashboard-action-strip/);
  assert.match(app, /setFormType\("expense"\)/);
  assert.match(app, /setFormType\("income"\)/);
  assert.match(app, /accounts\.filter\(item=>item\.account_type!==\"credit\"\)\.length<2/);
  assert.match(app, /!summary\?"—":totals\?money\(totals\.income_total\)/);
  assert.match(app, /!summary\?"—":showBalance\?money\(totalBalance\)/);
});

test("dashboard guides first-time budget setup without inventing financial data", () => {
  assert.match(app, /summary&&budgetTotals\.length===0/);
  assert.match(app, /Criar orçamento/);
  assert.match(app, /Criar categoria primeiro/);
  assert.match(styles, /\.budget-empty-card/);
  assert.match(styles, /\.dashboard-action-strip/);
});

test("mobile More menu uses menu semantics and closes on outside interaction or Escape", () => {
  assert.match(app, /mobileMoreRef=useRef<HTMLDivElement\|null>\(null\)/);
  assert.match(app, /role="menu" aria-label="Mais áreas"/);
  assert.match(app, /role="menuitem"/);
  assert.match(app, /document\.addEventListener\("pointerdown",closeOutside\)/);
  assert.match(app, /event\.key!=="Escape"/);
  assert.match(app, /mobileMoreRef\.current\?\.querySelector<HTMLButtonElement>\("button"\)\?\.focus\(\)/);
});

test("mobile More menu supports arrow, Home and End keyboard navigation", () => {
  assert.match(app, /ArrowDown/);
  assert.match(app, /ArrowUp/);
  assert.match(app, /event\.key==="Home"/);
  assert.match(app, /event\.key==="End"/);
  assert.match(app, /items\[next\]\?\.focus\(\)/);
});

test("opening the mobile More menu moves focus to its first action", () => {
  assert.match(app, /querySelector<HTMLButtonElement>\('\[role="menuitem"\]'\)\?\.focus\(\)/);
});


test("dashboard discloses non-BRL cash accounts excluded from the BRL headline balance", () => {
  assert.match(app, /nonBrlCashAccountCount=useMemo\(\(\)=>accounts\.filter\(item=>item\.currency!==\"BRL\"&&item\.account_type!==\"credit\"\)\.length/);
  assert.match(app, /conta em outra moeda não entra/);
  assert.match(app, /contas em outras moedas não entram/);
  assert.match(app, /className=\"balance-currency-note\"/);
  assert.match(styles, /\.balance-currency-note\{/);
});


test("dashboard previews upcoming recurring commitments with an explicit estimate disclaimer", () => {
  assert.match(app, /forecast&&upcomingOccurrences\.length>0/);
  assert.match(app, /O que vem pela frente/);
  assert.match(app, /a partir das suas recorrências ativas/);
  assert.match(app, /Ainda não são lançamentos realizados/);
  assert.match(app, /setSection\("planejar"\)/);
  assert.match(styles, /\.upcoming-preview\{/);
  assert.match(styles, /@media\(max-width:640px\)\{\.upcoming-preview/);
});


test("final mobile navigation cascade keeps all five destinations visible without horizontal scrolling", () => {
  const finalRule = styles.lastIndexOf("/* Final mobile navigation contract:");
  assert.ok(finalRule >= 0);
  const mobileRule = styles.slice(finalRule);
  assert.match(mobileRule, /\.mobile-nav\{display:grid;grid-template-columns:repeat\(5,minmax\(0,1fr\)\)/);
  assert.match(mobileRule, /overflow:visible/);
  assert.match(mobileRule, /\.mobile-nav-item\{width:100%;min-width:0;flex:initial/);
  assert.match(mobileRule, /white-space:normal/);
});
