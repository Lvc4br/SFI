import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { dateLabel, request } from "./api";

type PantryLot = {
  id: string;
  lot_code: string | null;
  expires_on: string | null;
  quantity_remaining: string;
  unit_cost: string | null;
  created_at: string;
};
type PantryProduct = {
  id: string;
  name: string;
  base_unit: "un" | "kg" | "g" | "l" | "ml";
  minimum_quantity: string;
  location: string | null;
  current_quantity: string;
  available_quantity: string;
  expired_quantity: string;
  low_stock: boolean;
  lots: PantryLot[];
};
type PantryExpiryAlert = {
  product_id: string;
  product_name: string;
  base_unit: PantryProduct["base_unit"];
  lot_id: string;
  lot_code: string | null;
  expires_on: string;
  quantity_remaining: string;
  days_until_expiry: number;
  status: "expired" | "expiring";
};
type PantryNotificationPreferences = {
  low_stock_enabled: boolean;
  expiry_enabled: boolean;
  restock_enabled: boolean;
  expiry_window_days: number;
  consumption_window_days: number;
  lead_time_days: number;
  target_stock_days: number;
};
type PantryRestockEstimate = {
  product_id: string;
  product_name: string;
  base_unit: PantryProduct["base_unit"];
  available_quantity: string;
  minimum_quantity: string;
  average_daily_consumption: string;
  consumption_operations: number;
  days_until_stockout: string | null;
  recommended_quantity: string | null;
  lead_time_days: number;
  target_stock_days: number;
  status: "insufficient_history" | "reorder_now" | "upcoming" | "adequate";
};
type StockMode = "in" | "out" | "discard" | "adjust";

const defaultNotificationPreferences: PantryNotificationPreferences = {
  low_stock_enabled: true,
  expiry_enabled: true,
  restock_enabled: true,
  expiry_window_days: 30,
  consumption_window_days: 30,
  lead_time_days: 7,
  target_stock_days: 30,
};

const unitLabels: Record<PantryProduct["base_unit"], string> = {
  un: "un.", kg: "kg", g: "g", l: "L", ml: "ml",
};

const compatibleUnits = (baseUnit: PantryProduct["base_unit"]): PantryProduct["base_unit"][] => {
  if (baseUnit === "kg") return ["kg", "g"];
  if (baseUnit === "g") return ["g", "kg"];
  if (baseUnit === "l") return ["l", "ml"];
  if (baseUnit === "ml") return ["ml", "l"];
  return ["un"];
};
const decimalInput = (value: string) => value.includes(",") ? value.replace(/\./g, "").replace(",", ".") : value;
const today = () => {
  const value = new Date();
  return [value.getFullYear(), String(value.getMonth() + 1).padStart(2, "0"), String(value.getDate()).padStart(2, "0")].join("-");
};

export function PantryPanel() {
  const [products, setProducts] = useState<PantryProduct[]>([]);
  const [alerts, setAlerts] = useState<PantryExpiryAlert[]>([]);
  const [restockEstimates, setRestockEstimates] = useState<PantryRestockEstimate[]>([]);
  const [preferences, setPreferences] = useState<PantryNotificationPreferences>(defaultNotificationPreferences);
  const [settingsBusy, setSettingsBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [name, setName] = useState("");
  const [unit, setUnit] = useState<PantryProduct["base_unit"]>("un");
  const [minimum, setMinimum] = useState("0");
  const [location, setLocation] = useState("");
  const [modes, setModes] = useState<Record<string, StockMode>>({});
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [stockUnits, setStockUnits] = useState<Record<string, PantryProduct["base_unit"]>>({});
  const [expiry, setExpiry] = useState<Record<string, string>>({});
  const [lotCodes, setLotCodes] = useState<Record<string, string>>({});
  const [unitCosts, setUnitCosts] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      setError("");
      const savedPreferences = await request<PantryNotificationPreferences>("/pantry/notification-preferences");
      const [data, expiryAlerts, estimates] = await Promise.all([
        request<PantryProduct[]>("/pantry/products"),
        request<PantryExpiryAlert[]>(`/pantry/alerts?days=${savedPreferences.expiry_window_days}`),
        request<PantryRestockEstimate[]>("/pantry/restock-estimates"),
      ]);
      setPreferences(savedPreferences);
      setProducts(data);
      setAlerts(expiryAlerts);
      setRestockEstimates(estimates);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível carregar a despensa.");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function saveNotificationPreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSettingsBusy(true); setError(""); setSuccess("");
    try {
      const saved = await request<PantryNotificationPreferences>(
        "/pantry/notification-preferences",
        { method: "PUT", body: JSON.stringify(preferences) },
      );
      setPreferences(saved);
      setSuccess("Preferências de alertas salvas.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível salvar as preferências.");
    } finally { setSettingsBusy(false); }
  }

  async function createProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setSuccess("");
    try {
      await request<PantryProduct>("/pantry/products", {
        method: "POST",
        body: JSON.stringify({
          name, base_unit: unit, minimum_quantity: decimalInput(minimum || "0"),
          location: location.trim() || null,
        }),
      });
      setName(""); setMinimum("0"); setLocation("");
      setSuccess("Produto adicionado à despensa.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível cadastrar o produto.");
    } finally { setBusy(false); }
  }

  async function submitStock(event: FormEvent<HTMLFormElement>, product: PantryProduct) {
    event.preventDefault();
    const mode = modes[product.id] || "in";
    const quantity = quantities[product.id] || "";
    if (!quantity) return;
    setBusy(true); setError(""); setSuccess("");
    const operationKey = "pantry-" + crypto.randomUUID();
    const occurredAt = new Date().toISOString();
    const payload = mode === "adjust" ? {
      quantity_delta: decimalInput(quantity),
      unit: stockUnits[product.id] || product.base_unit,
      reason: notes[product.id] || "",
      lot_id: null,
      idempotency_key: operationKey,
      occurred_at: occurredAt,
    } : {
      quantity: decimalInput(quantity),
      unit: stockUnits[product.id] || product.base_unit,
      note: notes[product.id] || null,
      idempotency_key: operationKey,
      occurred_at: occurredAt,
      ...(mode === "in" ? {
        expires_on: expiry[product.id] || null,
        lot_code: lotCodes[product.id] || null,
        unit_cost: unitCosts[product.id] ? decimalInput(unitCosts[product.id]) : null,
      } : {}),
    };
    const endpoint = mode === "discard"
      ? `/pantry/products/${product.id}/discard-expired`
      : mode === "adjust"
        ? `/pantry/products/${product.id}/adjustments`
        : `/pantry/products/${product.id}/stock-${mode}`;
    try {
      await request<PantryProduct>(endpoint, {
        method: "POST", body: JSON.stringify(payload),
      });
      setQuantities(current => ({ ...current, [product.id]: "" }));
      setExpiry(current => ({ ...current, [product.id]: "" }));
      setLotCodes(current => ({ ...current, [product.id]: "" }));
      setUnitCosts(current => ({ ...current, [product.id]: "" }));
      setNotes(current => ({ ...current, [product.id]: "" }));
      setSuccess(mode === "in" ? "Entrada de estoque registrada." : mode === "out" ? "Consumo registrado pelo lote que vence primeiro." : mode === "discard" ? "Descarte dos lotes vencidos registrado." : "Ajuste de inventário registrado.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível movimentar o estoque.");
    } finally { setBusy(false); }
  }

  const lowStockProducts = preferences.low_stock_enabled
    ? products.filter(product => product.low_stock && Number(product.minimum_quantity) > 0)
    : [];
  const actionableRestock = preferences.restock_enabled
    ? restockEstimates.filter(item => item.status !== "adequate")
    : [];

  return <section className="pantry-panel">
    <div className="section-heading planning-subheading">
      <div><span className="eyebrow">DESPENSA E VALIDADE</span><h2>Estoque doméstico</h2><p>Controle quantidades, lotes e vencimentos. O consumo prioriza o lote que vence primeiro.</p></div>
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {success && <p className="success-message" role="status">{success}</p>}
    <form className="pantry-create-form" onSubmit={createProduct}>
      <label>Produto<input required maxLength={120} value={name} onChange={e=>setName(e.target.value)} placeholder="Ex.: Arroz"/></label>
      <label>Unidade<select value={unit} onChange={e=>setUnit(e.target.value as PantryProduct["base_unit"])}><option value="un">Unidade</option><option value="kg">Quilograma</option><option value="g">Grama</option><option value="l">Litro</option><option value="ml">Mililitro</option></select></label>
      <label>Estoque mínimo<input inputMode="decimal" value={minimum} onChange={e=>setMinimum(e.target.value)} placeholder="0"/></label>
      <label>Local<input maxLength={80} value={location} onChange={e=>setLocation(e.target.value)} placeholder="Ex.: Armário"/></label>
      <button className="primary-button" disabled={busy || !name.trim()}>＋ Adicionar produto</button>
    </form>
    <section className="pantry-notification-settings">
      <header><strong>Preferências de alertas</strong><span>Os avisos são exibidos dentro do SFI.</span></header>
      <form onSubmit={saveNotificationPreferences}>
        <label><input type="checkbox" checked={preferences.low_stock_enabled} onChange={e=>setPreferences(v=>({...v,low_stock_enabled:e.target.checked}))}/> Estoque mínimo</label>
        <label><input type="checkbox" checked={preferences.expiry_enabled} onChange={e=>setPreferences(v=>({...v,expiry_enabled:e.target.checked}))}/> Validade de lotes</label>
        <label><input type="checkbox" checked={preferences.restock_enabled} onChange={e=>setPreferences(v=>({...v,restock_enabled:e.target.checked}))}/> Estimativa de reposição</label>
        <label>Alertar validade em até (dias)<input type="number" min="1" max="365" value={preferences.expiry_window_days} onChange={e=>setPreferences(v=>({...v,expiry_window_days:Number(e.target.value)}))}/></label>
        <label>Histórico de consumo (dias)<input type="number" min="7" max="180" value={preferences.consumption_window_days} onChange={e=>setPreferences(v=>({...v,consumption_window_days:Number(e.target.value)}))}/></label>
        <label>Prazo de reposição (dias)<input type="number" min="1" max="90" value={preferences.lead_time_days} onChange={e=>setPreferences(v=>({...v,lead_time_days:Number(e.target.value)}))}/></label>
        <label>Estoque desejado (dias)<input type="number" min="1" max="180" value={preferences.target_stock_days} onChange={e=>setPreferences(v=>({...v,target_stock_days:Number(e.target.value)}))}/></label>
        <button className="secondary-button" disabled={settingsBusy}>Salvar preferências</button>
      </form>
    </section>
    {lowStockProducts.length > 0 && <section className="pantry-alerts pantry-low-stock-alerts" aria-label="Alertas de estoque mínimo">
      <header><strong>Estoque abaixo do mínimo</strong><span>{lowStockProducts.length} {lowStockProducts.length === 1 ? "produto precisa" : "produtos precisam"} de reposição</span></header>
      {lowStockProducts.map(product=><article key={product.id}>
        <div><strong>{product.name}</strong><small>{product.location || "Local não definido"}</small></div>
        <span className="low-stock-value">{product.available_quantity} / {product.minimum_quantity} {unitLabels[product.base_unit]}</span>
      </article>)}
    </section>}
    {preferences.expiry_enabled && alerts.length > 0 && <section className="pantry-alerts" aria-label="Alertas de validade">
      <header><strong>Validade dos próximos {preferences.expiry_window_days} dias</strong><span>{alerts.length} {alerts.length === 1 ? "lote" : "lotes"} precisam de atenção</span></header>
      {alerts.map(alert=><article key={alert.lot_id}>
        <div><strong>{alert.product_name}</strong><small>{alert.lot_code || "Lote sem código"} · {alert.quantity_remaining} {unitLabels[alert.base_unit]}</small></div>
        <span className={alert.status === "expired" ? "expired" : "expiring"}>{alert.status === "expired" ? "Vencido há " + Math.abs(alert.days_until_expiry) + (Math.abs(alert.days_until_expiry) === 1 ? " dia" : " dias") : alert.days_until_expiry === 0 ? "Vence hoje" : "Vence em " + alert.days_until_expiry + " dias"}</span>
      </article>)}
    </section>}
    {preferences.restock_enabled && actionableRestock.length > 0 && <section className="pantry-alerts pantry-restock-alerts" aria-label="Estimativas de reposição">
      <header><strong>Previsão de reposição</strong><span>Estimativa baseada no consumo registrado</span></header>
      {actionableRestock.map(item=><article key={item.product_id}>
        <div><strong>{item.product_name}</strong><small>
          {item.status === "insufficient_history"
            ? "Sem histórico de consumo suficiente para estimar a reposição"
            : `Consumo médio: ${item.average_daily_consumption} ${unitLabels[item.base_unit]}/dia · estoque para ${item.days_until_stockout} dias`}
        </small></div>
        <span className={item.status === "reorder_now" ? "expired" : "expiring"}>
          {item.status === "reorder_now" ? `Repor agora: ${item.recommended_quantity} ${unitLabels[item.base_unit]}` : item.status === "upcoming" ? `Repor ${item.recommended_quantity} ${unitLabels[item.base_unit]}` : "Sem estimativa"}
        </span>
      </article>)}
    </section>}
    {!products.length ? <section className="empty-panel compact-empty"><p>Cadastre os produtos que deseja acompanhar. Depois, registre entradas com validade e consumo.</p></section> :
      <section className="pantry-grid">{products.map(product=>{ const mode = modes[product.id] || "in"; return <article className="pantry-card" key={product.id}>
        <header className="pantry-card-header"><div><h3>{product.name}</h3><span>{product.location || "Local não definido"} · mínimo {product.minimum_quantity} {unitLabels[product.base_unit]}</span></div>
          <span className={product.low_stock?"pantry-status low":"pantry-status"}>{product.low_stock?"Estoque baixo":"Estoque adequado"}</span>
        </header>
        <div className="pantry-metrics">
          <div><span>Estoque total</span><strong>{product.current_quantity} {unitLabels[product.base_unit]}</strong></div>
          <div><span>Disponível</span><strong>{product.available_quantity} {unitLabels[product.base_unit]}</strong></div>
          <div><span>Vencido</span><strong className={Number(product.expired_quantity)>0?"negative":""}>{product.expired_quantity} {unitLabels[product.base_unit]}</strong></div>
        </div>
        {product.lots.length>0 && <div className="pantry-lots"><strong>Lotes e validade</strong>{product.lots.map(lot=><div className="pantry-lot" key={lot.id}><span>{lot.lot_code || "Lote sem código"}</span><span>{lot.quantity_remaining} {unitLabels[product.base_unit]}</span><span>{lot.expires_on ? dateLabel(lot.expires_on+"T12:00:00") : "Sem validade"}</span>{lot.expires_on && lot.expires_on<today() && <em>Vencido</em>}</div>)}</div>}
        <form className="pantry-stock-form" onSubmit={e=>void submitStock(e,product)}>
          <div className="type-switch"><button type="button" className={mode==="in"?"selected":""} onClick={()=>setModes(current=>({...current,[product.id]:"in"}))}>Entrada</button><button type="button" className={mode==="out"?"selected":""} onClick={()=>setModes(current=>({...current,[product.id]:"out"}))}>Consumo</button><button type="button" className={mode==="discard"?"selected":""} onClick={()=>setModes(current=>({...current,[product.id]:"discard"}))}>Descarte</button><button type="button" className={mode==="adjust"?"selected":""} onClick={()=>setModes(current=>({...current,[product.id]:"adjust"}))}>Ajuste</button></div>
          <label>{mode==="adjust"?"Variação (+/-)":"Quantidade"}<input required inputMode="decimal" value={quantities[product.id]||""} onChange={e=>setQuantities(v=>({...v,[product.id]:e.target.value}))} placeholder={mode==="adjust"?"+0,500 ou -0,500":"0,000"}/></label>
          <label>Unidade informada<select value={stockUnits[product.id] || product.base_unit} onChange={e=>setStockUnits(v=>({...v,[product.id]:e.target.value as PantryProduct["base_unit"]}))}>{compatibleUnits(product.base_unit).map(value=><option key={value} value={value}>{unitLabels[value]}</option>)}</select></label>
          {mode==="in" && <>
            <label>Validade (opcional)<input type="date" value={expiry[product.id]||""} onChange={e=>setExpiry(v=>({...v,[product.id]:e.target.value}))}/></label>
            <label>Código do lote<input maxLength={60} value={lotCodes[product.id]||""} onChange={e=>setLotCodes(v=>({...v,[product.id]:e.target.value}))} placeholder="Opcional"/></label>
            <label>Custo por unidade base<input inputMode="decimal" value={unitCosts[product.id]||""} onChange={e=>setUnitCosts(v=>({...v,[product.id]:e.target.value}))} placeholder="Opcional"/></label>
          </>}
          <label>{mode==="adjust"?"Motivo do ajuste":"Observação"}<input maxLength={240} required={mode==="adjust"} value={notes[product.id]||""} onChange={e=>setNotes(v=>({...v,[product.id]:e.target.value}))} placeholder={mode==="adjust"?"Ex.: Correção após contagem":"Opcional"}/></label>
          <button className="secondary-button" disabled={busy || !quantities[product.id] || (mode==="discard" && Number(product.expired_quantity)<=0) || (mode==="adjust" && !notes[product.id]?.trim())}>{mode==="in"?"Registrar entrada":mode==="out"?"Registrar consumo":mode==="discard"?"Descartar vencidos":"Registrar ajuste"}</button>
        </form>
      </article>;})}</section>}
  </section>;
}
