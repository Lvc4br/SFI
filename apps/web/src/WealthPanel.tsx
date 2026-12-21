import { useCallback, useEffect, useRef, useState } from "react";
import { dateLabel, money, request } from "./api";
import { InvestmentPortfolioPanel } from "./InvestmentPortfolioPanel";

type Account = { id: string; name: string; account_type: string; currency: string };
type Debt = { id: string; name: string; creditor: string | null; debt_type: string; original_amount: string; current_balance: string; currency: string; interest_rate_apr: string | null; due_day: number | null; start_date: string; target_end_date: string | null; status: "active" | "paid" | "archived" };
type Goal = { id: string; name: string; target_amount: string; current_amount: string; currency: string; target_date: string | null; target_account_id: string | null; status: "active" | "completed" | "archived" };
type Item = { id: string; item_type: "asset" | "liability"; name: string; category: string; current_value: string; currency: string; valuation_date: string; notes: string | null };
type NetWorth = { as_of: string; totals_by_currency: { currency: string; assets: string; liabilities: string; debts: string; net_worth: string }[] };

const moneyInput = (value: string) => value.trim().includes(",") ? value.trim().replace(/\./g, "").replace(",", ".") : value.trim();

export function WealthPanel({ accounts, onRefresh }: { accounts: Account[]; onRefresh?: () => Promise<void> }) {
  const [debts, setDebts] = useState<Debt[]>([]);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [netWorth, setNetWorth] = useState<NetWorth | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [debtName, setDebtName] = useState("");
  const [debtType, setDebtType] = useState("personal_loan");
  const [debtAmount, setDebtAmount] = useState("");
  const [debtCurrentBalance, setDebtCurrentBalance] = useState("");
  const [debtCreditor, setDebtCreditor] = useState("");
  const [debtApr, setDebtApr] = useState("");
  const [debtDueDay, setDebtDueDay] = useState("");
  const [debtPayAmounts, setDebtPayAmounts] = useState<Record<string, string>>({});
  const [debtPayAccounts, setDebtPayAccounts] = useState<Record<string, string>>({});
  const debtPaymentRetries = useRef<Record<string, { accountId: string; amount: string; paidAt: string; idempotencyKey: string }>>({});
  const [goalName, setGoalName] = useState("");
  const [goalAmount, setGoalAmount] = useState("");
  const [goalDate, setGoalDate] = useState("");
  const [goalContributions, setGoalContributions] = useState<Record<string, string>>({});
  const goalContributionRetries = useRef<Record<string, { amount: string; occurredAt: string; idempotencyKey: string }>>({});
  const [itemName, setItemName] = useState("");
  const [itemType, setItemType] = useState<"asset" | "liability">("asset");
  const [itemCategory, setItemCategory] = useState("other");
  const [itemValue, setItemValue] = useState("");
  const [itemNotes, setItemNotes] = useState("");

  const load = useCallback(async () => {
    const [debtRows, goalRows, itemRows, totals] = await Promise.all([
      request<Debt[]>("/wealth/debts"),
      request<Goal[]>("/wealth/goals"),
      request<Item[]>("/wealth/patrimony"),
      request<NetWorth>("/wealth/net-worth"),
    ]);
    setDebts(debtRows);
    setGoals(goalRows);
    setItems(itemRows);
    setNetWorth(totals);
  }, []);

  useEffect(() => {
    void load().catch(e => setError(e instanceof Error ? e.message : "Não foi possível carregar os dados patrimoniais."));
  }, [load]);

  async function submit(action: () => Promise<void>, success: string) {
    setBusy(true); setError(""); setMessage("");
    try {
      await action();
      setMessage(success);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível concluir a operação.");
      setBusy(false);
      return;
    }
    try {
      await load();
      await onRefresh?.();
    } catch {
      setError("A operação foi salva, mas a atualização dos dados patrimoniais ou do saldo não terminou. Atualize a área para conferir.");
    } finally {
      setBusy(false);
    }
  }

  const cashAccounts = accounts.filter(a => a.account_type !== "credit");

  return <section className="wealth-page">
    <div className="section-heading"><div><span className="eyebrow">VISÃO PATRIMONIAL</span><h2>Dívidas, metas e patrimônio</h2><p>Acompanhe compromissos, objetivos e bens sem misturar estimativas com movimentações bancárias.</p></div></div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <div className="metric-grid">
      {(netWorth?.totals_by_currency ?? []).map(total => <article key={total.currency}><span>Patrimônio líquido · {total.currency}</span><strong>{money(total.net_worth, total.currency)}</strong><small>Ativos {money(total.assets, total.currency)} · Passivos {money(total.liabilities, total.currency)}</small></article>)}
      {netWorth?.totals_by_currency.length === 0 && <article><span>Patrimônio</span><strong>Sem registros</strong><small>Adicione bens, passivos ou dívidas para começar.</small></article>}
    </div>
    <div className="wealth-grid">
      <article className="feature-card">
        <span className="eyebrow">COMPROMISSOS</span><h3>Cadastrar dívida</h3>
        <form className="transaction-form" onSubmit={e => { e.preventDefault(); void submit(async () => {
          await request("/wealth/debts", { method: "POST", body: JSON.stringify({
            name: debtName.trim(), creditor: debtCreditor.trim() || null, debt_type: debtType,
            original_amount: moneyInput(debtAmount),
            current_balance: debtCurrentBalance ? moneyInput(debtCurrentBalance) : null,
            currency: "BRL",
            interest_rate_apr: debtApr ? moneyInput(debtApr) : null,
            due_day: debtDueDay ? Number(debtDueDay) : null,
            start_date: new Date().toISOString().slice(0, 10),
          })});
          setDebtName(""); setDebtCreditor(""); setDebtAmount(""); setDebtCurrentBalance(""); setDebtApr(""); setDebtDueDay("");
        }, "Dívida cadastrada."); }}>
          <label>Descrição<input required maxLength={100} value={debtName} onChange={e => setDebtName(e.target.value)} placeholder="Ex.: Empréstimo pessoal"/></label>
          <label>Credor (opcional)<input maxLength={100} value={debtCreditor} onChange={e => setDebtCreditor(e.target.value)} placeholder="Banco ou instituição"/></label>
          <label>Tipo<select value={debtType} onChange={e => setDebtType(e.target.value)}><option value="personal_loan">Empréstimo pessoal</option><option value="student_loan">Estudantil</option><option value="vehicle">Veículo</option><option value="mortgage">Imobiliário</option><option value="tax">Imposto</option><option value="other">Outro</option></select></label>
          <label>Valor original (R$)<input required inputMode="decimal" value={debtAmount} onChange={e => setDebtAmount(e.target.value)} placeholder="0,00"/></label>
          <label>Saldo atual (R$) · opcional<input inputMode="decimal" value={debtCurrentBalance} onChange={e => setDebtCurrentBalance(e.target.value)} placeholder="Igual ao valor original"/></label>
          <label>Taxa anual APR (%) · informativa<input inputMode="decimal" value={debtApr} onChange={e => setDebtApr(e.target.value)} placeholder="Ex.: 12,5"/></label>
          <label>Dia de vencimento<input type="number" min="1" max="31" value={debtDueDay} onChange={e => setDebtDueDay(e.target.value)} placeholder="Opcional"/></label>
          <button className="primary-button" disabled={busy}>Cadastrar dívida</button>
        </form>
      </article>
      <article className="feature-card">
        <span className="eyebrow">OBJETIVOS</span><h3>Criar meta de economia</h3>
        <form className="transaction-form" onSubmit={e => { e.preventDefault(); void submit(async () => {
          await request("/wealth/goals", { method: "POST", body: JSON.stringify({
            name: goalName.trim(), target_amount: moneyInput(goalAmount), currency: "BRL",
            target_date: goalDate || null,
          })});
          setGoalName(""); setGoalAmount(""); setGoalDate("");
        }, "Meta criada."); }}>
          <label>Nome da meta<input required maxLength={100} value={goalName} onChange={e => setGoalName(e.target.value)} placeholder="Ex.: Reserva de emergência"/></label>
          <label>Valor desejado (R$)<input required inputMode="decimal" value={goalAmount} onChange={e => setGoalAmount(e.target.value)} placeholder="0,00"/></label>
          <label>Data desejada<input type="date" value={goalDate} onChange={e => setGoalDate(e.target.value)}/></label>
          <button className="primary-button" disabled={busy}>Criar meta</button>
        </form>
        <p className="field-hint">Aportes são registros de progresso; não movimentam dinheiro nem alteram o saldo das contas.</p>
      </article>
    </div>
    <article className="feature-card">
      <span className="eyebrow">DÍVIDAS ATIVAS</span><h3>Seus compromissos</h3>
      {debts.length === 0 ? <p className="muted">Nenhuma dívida cadastrada.</p> : <div className="management-list">{debts.map(debt => <div key={debt.id}>
        <span><strong>{debt.name}</strong><small>{debt.creditor || "Credor não informado"} · {debt.status === "paid" ? "Quitada" : debt.status === "archived" ? "Arquivada" : "Ativa"} · Saldo {money(debt.current_balance, debt.currency)}</small></span>
        {debt.status === "active" && <form onSubmit={e => { e.preventDefault(); void submit(async () => {
          const accountId = debtPayAccounts[debt.id] || "";
          if (!accountId) throw new Error("Selecione a conta de pagamento.");
          let attempt = debtPaymentRetries.current[debt.id];
          if (!attempt) {
            attempt = {
              accountId,
              amount: moneyInput(debtPayAmounts[debt.id] || ""),
              paidAt: new Date().toISOString(),
              idempotencyKey: crypto.randomUUID(),
            };
            debtPaymentRetries.current[debt.id] = attempt;
          }
          await request("/wealth/debts/" + debt.id + "/payments", { method: "POST", body: JSON.stringify({
            account_id: attempt.accountId, amount: attempt.amount,
            paid_at: attempt.paidAt, idempotency_key: attempt.idempotencyKey,
          })});
          delete debtPaymentRetries.current[debt.id];
          setDebtPayAmounts(current => ({...current, [debt.id]: ""}));
        }, "Pagamento da dívida registrado."); }}>
          <select aria-label={"Conta para pagar " + debt.name} required value={debtPayAccounts[debt.id] || ""} disabled={busy || Boolean(debtPaymentRetries.current[debt.id])} onChange={e => setDebtPayAccounts(current => ({...current, [debt.id]: e.target.value}))}><option value="">Conta de pagamento</option>{cashAccounts.filter(a => a.currency === debt.currency).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
          <input aria-label={"Valor do pagamento " + debt.name} required inputMode="decimal" value={debtPayAmounts[debt.id] || ""} disabled={busy || Boolean(debtPaymentRetries.current[debt.id])} onChange={e => setDebtPayAmounts(current => ({...current, [debt.id]: e.target.value}))} placeholder="Valor (R$)"/>
          <button className="text-action" disabled={busy || !cashAccounts.some(a => a.currency === debt.currency)}>Pagar</button>
        </form>}
      </div>)}</div>}
    </article>
    <article className="feature-card">
      <span className="eyebrow">RESERVAS E PLANOS</span><h3>Metas de economia</h3>
      {goals.length === 0 ? <p className="muted">Nenhuma meta criada.</p> : <div className="management-list">{goals.map(goal => {
        const percent = Math.min(100, Number(goal.current_amount) / Number(goal.target_amount) * 100);
        return <div key={goal.id}>
          <span><strong>{goal.name}</strong><small>{money(goal.current_amount, goal.currency)} de {money(goal.target_amount, goal.currency)} · {goal.status === "completed" ? "Concluída" : goal.status === "archived" ? "Arquivada" : "Em andamento"}{goal.target_date ? " · Até " + dateLabel(goal.target_date + "T12:00:00") : ""}</small><span className="budget-track" role="progressbar" aria-label={"Progresso da meta " + goal.name} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}><span style={{width: percent + "%"}}/></span></span>
          {goal.status === "active" && <form onSubmit={e => { e.preventDefault(); void submit(async () => {
            let attempt = goalContributionRetries.current[goal.id];
            if (!attempt) {
              attempt = {
                amount: moneyInput(goalContributions[goal.id] || ""),
                occurredAt: new Date().toISOString(),
                idempotencyKey: crypto.randomUUID(),
              };
              goalContributionRetries.current[goal.id] = attempt;
            }
            await request("/wealth/goals/" + goal.id + "/contributions", { method: "POST", body: JSON.stringify({
              amount: attempt.amount, occurred_at: attempt.occurredAt,
              idempotency_key: attempt.idempotencyKey,
            })});
            delete goalContributionRetries.current[goal.id];
            setGoalContributions(current => ({...current, [goal.id]: ""}));
          }, "Aporte registrado."); }}>
            <input aria-label={"Aporte para " + goal.name} required inputMode="decimal" value={goalContributions[goal.id] || ""} disabled={busy || Boolean(goalContributionRetries.current[goal.id])} onChange={e => setGoalContributions(current => ({...current, [goal.id]: e.target.value}))} placeholder="Aporte (R$)"/>
            <button className="text-action" disabled={busy}>Registrar aporte</button>
          </form>}
        </div>;
      })}</div>}
    </article>
    <div className="wealth-grid">
      <article className="feature-card">
        <span className="eyebrow">PATRIMÔNIO</span><h3>Registrar bem ou passivo</h3>
        <form className="transaction-form" onSubmit={e => { e.preventDefault(); void submit(async () => {
          await request("/wealth/patrimony", { method: "POST", body: JSON.stringify({
            item_type: itemType, name: itemName.trim(), category: itemCategory,
            current_value: moneyInput(itemValue), currency: "BRL",
            valuation_date: new Date().toISOString().slice(0, 10), notes: itemNotes.trim() || null,
          })});
          setItemName(""); setItemValue(""); setItemNotes("");
        }, "Item patrimonial registrado."); }}>
          <label>Tipo<select value={itemType} onChange={e => setItemType(e.target.value as "asset" | "liability")}><option value="asset">Bem / ativo</option><option value="liability">Passivo</option></select></label>
          <label>Nome<input required maxLength={100} value={itemName} onChange={e => setItemName(e.target.value)} placeholder="Ex.: Veículo"/></label>
          <label>Categoria<select value={itemCategory} onChange={e => setItemCategory(e.target.value)}><option value="property">Imóvel</option><option value="vehicle">Veículo</option><option value="cash">Dinheiro</option><option value="other">Outro</option></select></label>
          <label>Valor atual (R$)<input required inputMode="decimal" value={itemValue} onChange={e => setItemValue(e.target.value)} placeholder="0,00"/></label>
          <label>Observações<input maxLength={500} value={itemNotes} onChange={e => setItemNotes(e.target.value)} placeholder="Opcional"/></label>
          <button className="primary-button" disabled={busy}>Salvar avaliação</button>
        </form>
      </article>
      <article className="feature-card">
        <span className="eyebrow">AVALIAÇÕES</span><h3>Bens e passivos registrados</h3>
        {items.length === 0 ? <p className="muted">Nenhum item patrimonial registrado.</p> : <div className="management-list">{items.map(item => <div key={item.id}><span><strong>{item.name}</strong><small>{item.item_type === "asset" ? "Ativo" : "Passivo"} · {item.category} · Avaliado em {dateLabel(item.valuation_date + "T12:00:00")}</small></span><strong>{money(item.current_value, item.currency)}</strong></div>)}</div>}
        <p className="field-hint">Valores são avaliações informadas manualmente. Não há cotação automática nem histórico de avaliações nesta etapa.</p>
      </article>
    </div>
    <InvestmentPortfolioPanel legacyItems={items} onRefresh={onRefresh}/>
    <p className="field-hint">O patrimônio líquido é calculado separadamente por moeda. Não cadastre a mesma dívida novamente como passivo manual, pois isso duplicaria o valor.</p>
  </section>;
}
