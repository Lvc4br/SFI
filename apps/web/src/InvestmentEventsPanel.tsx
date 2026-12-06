import { useEffect, useMemo, useState, type FormEvent } from "react";
import { dateLabel, money, request } from "./api";

type Position = {
  id: string;
  quantity: string;
  currency: string;
};

type Transaction = {
  id: string;
  transaction_type: "income" | "expense";
  amount: string;
  currency: string;
  description: string;
  occurred_at: string;
  transfer_id: string | null;
  reversal_of_transaction_id: string | null;
};

type InvestmentEvent = {
  id: string;
  event_type: "purchase" | "sale" | "dividend" | "interest";
  quantity: string | null;
  unit_price: string | null;
  gross_amount: string;
  fees: string;
  taxes: string;
  net_amount: string;
  realized_gain: string | null;
  transaction_id: string | null;
  occurred_at: string;
  source: string;
};

const labels: Record<InvestmentEvent["event_type"], string> = {
  purchase: "Compra",
  sale: "Venda",
  dividend: "Dividendo",
  interest: "Juros / rendimento",
};

const moneyInput = (value: string) => value.trim().includes(",")
  ? value.trim().replace(/\./g, "").replace(",", ".")
  : value.trim();

function localDateTime() {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

export function InvestmentEventsPanel({ position, onEventChanged }: { position: Position; onEventChanged?: () => Promise<void> }) {
  const [events, setEvents] = useState<InvestmentEvent[]>([]);
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [eventType, setEventType] = useState<InvestmentEvent["event_type"]>("purchase");
  const [quantity, setQuantity] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [grossAmount, setGrossAmount] = useState("");
  const [fees, setFees] = useState("0,00");
  const [taxes, setTaxes] = useState("0,00");
  const [occurredAt, setOccurredAt] = useState(localDateTime());
  const [source, setSource] = useState("Informado manualmente");
  const [transactionId, setTransactionId] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const reversedIds = useMemo(
    () => new Set(transactions.flatMap(item => item.reversal_of_transaction_id ? [item.reversal_of_transaction_id] : [])),
    [transactions],
  );
  const expectedTransactionType = eventType === "purchase" ? "expense" : "income";
  const linkedTransactionIds = new Set(events.flatMap(item => item.transaction_id ? [item.transaction_id] : []));
  const eligibleTransactions = transactions.filter(item =>
    item.transaction_type === expectedTransactionType
      && item.currency === position.currency
      && item.transfer_id === null
      && item.reversal_of_transaction_id === null
      && !reversedIds.has(item.id)
      && !linkedTransactionIds.has(item.id),
  );

  async function loadEvents() {
    const rows = await request<InvestmentEvent[]>(
      "/wealth/investments/" + position.id + "/events?limit=100",
    );
    setEvents(rows);
  }

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      request<InvestmentEvent[]>("/wealth/investments/" + position.id + "/events?limit=100"),
      request<Transaction[]>("/finance/transactions?limit=200"),
    ]).then(([eventRows, transactionRows]) => {
      if (!active) return;
      setEvents(eventRows);
      setTransactions(transactionRows);
    }).catch(e => {
      if (active) setError(e instanceof Error ? e.message : "Não foi possível carregar os eventos da carteira.");
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [position.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const payload: Record<string, unknown> = {
        event_type: eventType,
        fees: moneyInput(fees || "0"),
        taxes: moneyInput(taxes || "0"),
        occurred_at: new Date(occurredAt).toISOString(),
        source: source.trim(),
        transaction_id: transactionId || null,
        idempotency_key: crypto.randomUUID(),
      };
      if (eventType === "purchase" || eventType === "sale") {
        payload.quantity = moneyInput(quantity);
        payload.unit_price = moneyInput(unitPrice);
      } else {
        payload.gross_amount = moneyInput(grossAmount);
      }
      await request("/wealth/investments/" + position.id + "/events", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await loadEvents();
      await onEventChanged?.();
      setQuantity("");
      setUnitPrice("");
      setGrossAmount("");
      setFees("0,00");
      setTaxes("0,00");
      setTransactionId("");
      setMessage("Evento registrado. Nenhuma movimentação financeira foi criada automaticamente.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível registrar o evento.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="investment-events">
      <div className="investment-events-heading">
        <strong>Eventos e rendimentos</strong>
        <span>Quantidade atual: {new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 8 }).format(Number(position.quantity))}</span>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {message && <p className="success-message" role="status">{message}</p>}

      <form className="investment-event-form" onSubmit={submit}>
        <label>Evento<select value={eventType} onChange={e => { setEventType(e.target.value as InvestmentEvent["event_type"]); setTransactionId(""); }}>
          <option value="purchase">Compra</option>
          <option value="sale" disabled={Number(position.quantity) <= 0}>Venda</option>
          <option value="dividend">Dividendo</option>
          <option value="interest">Juros / rendimento</option>
        </select></label>
        {(eventType === "purchase" || eventType === "sale") ? (
          <>
            <label>Quantidade<input required inputMode="decimal" value={quantity} onChange={e => setQuantity(e.target.value)} placeholder="Ex.: 2"/></label>
            <label>Preço unitário<input required inputMode="decimal" value={unitPrice} onChange={e => setUnitPrice(e.target.value)} placeholder="0,00"/></label>
          </>
        ) : (
          <label>Valor bruto do rendimento<input required inputMode="decimal" value={grossAmount} onChange={e => setGrossAmount(e.target.value)} placeholder="0,00"/></label>
        )}
        <label>Taxas<input inputMode="decimal" value={fees} onChange={e => setFees(e.target.value)} placeholder="0,00"/></label>
        <label>Impostos / custos<input inputMode="decimal" value={taxes} onChange={e => setTaxes(e.target.value)} placeholder="0,00"/></label>
        <label>Data do evento<input required type="datetime-local" value={occurredAt} onChange={e => setOccurredAt(e.target.value)}/></label>
        <label>Origem<input required maxLength={100} value={source} onChange={e => setSource(e.target.value)}/></label>
        <label className="investment-event-transaction">Transação financeira existente (opcional)
          <select value={transactionId} onChange={e => setTransactionId(e.target.value)}>
            <option value="">Sem vínculo — apenas informativo</option>
            {eligibleTransactions.map(item => <option key={item.id} value={item.id}>{dateLabel(item.occurred_at)} · {item.description} · {money(item.amount, item.currency)}</option>)}
          </select>
        </label>
        <button className="primary-button" disabled={busy}>{busy ? "Registrando…" : "Registrar evento"}</button>
      </form>
      <p className="field-hint">O evento não cria lançamento financeiro. Se vincular uma transação existente, a API confere tipo, moeda e valor líquido para impedir duplicidade.</p>

      <div className="investment-event-history">
        <strong>Histórico</strong>
        {loading ? <p className="muted">Carregando eventos…</p> : events.length === 0 ? (
          <p className="muted">Nenhuma compra, venda ou rendimento registrado.</p>
        ) : events.map(item => (
          <div key={item.id}>
            <span><strong>{labels[item.event_type]}</strong><small>{dateLabel(item.occurred_at)} · {item.source}{item.transaction_id ? " · Transação vinculada" : " · Sem lançamento financeiro"}</small></span>
            <span><strong>{money(item.net_amount, position.currency)}</strong>{item.realized_gain !== null && <small className={Number(item.realized_gain) >= 0 ? "positive" : "negative"}>Resultado realizado {money(item.realized_gain, position.currency)}</small>}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
