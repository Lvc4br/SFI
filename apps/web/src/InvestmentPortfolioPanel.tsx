import { useCallback, useEffect, useState, type FormEvent } from "react";
import { dateLabel, money, request } from "./api";
import { InvestmentEventsPanel } from "./InvestmentEventsPanel";

type LegacyInvestmentItem = {
  id: string;
  name: string;
  item_type: "asset" | "liability";
  category: string;
  currency: string;
};

type CurrencyPerformance = {
  currency: string;
  nominal_xirr_percent: string | null;
  nominal_status: string;
  positions_included: number;
  positions_excluded: number;
  real_xirr_percent: string | null;
  real_status: string;
  real_as_of_date: string | null;
  ipca_series_code: string | null;
};
type PerformancePosition = {
  position_id: string; name: string; currency: string; tracking_start_date: string;
  quantity_at_end: string; valuation_date: string | null; price_age_days: number | null;
  nominal_xirr_percent: string | null; nominal_status: string;
  real_xirr_percent: string | null; real_status: string; real_valuation_date: string | null;
  market_value_terminal: string | null; market_value_status: string;
  cost_basis_remaining: string; unrealized_gain: string | null;
  realized_gain: string; income_net: string; event_count: number;
};
type Performance = { as_of_date: string; real_as_of_date: string | null; positions: PerformancePosition[]; by_currency: CurrencyPerformance[] };

type Position = {
  id: string;
  patrimony_item_id: string;
  name: string;
  symbol: string | null;
  asset_type: string;
  market: string | null;
  currency: string;
  quantity: string;
  tracking_start_date: string;
  average_cost_unit: string;
  current_price_unit: string;
  price_date: string;
  price_source: string;
  cost_basis: string;
  market_value: string;
  unrealized_gain: string;
  unrealized_return_percent: string | null;
};

type Valuation = {
  id: string;
  unit_price: string;
  price_date: string;
  source: string;
  source_url: string | null;
  recorded_at: string;
};

const moneyInput = (value: string) => value.trim().includes(",")
  ? value.trim().replace(/\./g, "").replace(",", ".")
  : value.trim();

function localDate() {
  const now = new Date();
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}

function quantityLabel(value: string) {
  return new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 8 }).format(Number(value));
}

function xirrLabel(value: string | null) {
  if (value === null) return "Indisponível";
  return new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Number(value)) + "% a.a.";
}

function performanceStatusLabel(value: string) {
  const labels: Record<string, string> = {
    calculated: "Calculado", partial_data: "Dados parciais", no_valid_positions: "Sem posições válidas",
    insufficient_cashflows: "Fluxos insuficientes", insufficient_period: "Período insuficiente",
    no_root: "Sem solução matemática", multiple_roots: "Mais de uma solução",
    non_convergent: "Não convergiu", stale_price: "Preço desatualizado", no_valuation: "Sem avaliação",
    ipca_incomplete: "IPCA incompleto", unsupported_currency: "Moeda sem índice compatível",
    tracking_not_started: "Acompanhamento ainda não iniciado",
  };
  return labels[value] ?? value;
}

function percentageLabel(value: string | null) {
  if (value === null) return "Sem custo médio";
  return new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Number(value)) + "%";
}

export function InvestmentPortfolioPanel({
  legacyItems,
  onRefresh,
}: {
  legacyItems: LegacyInvestmentItem[];
  onRefresh?: () => Promise<void>;
}) {
  const [positions, setPositions] = useState<Position[]>([]);
  const [performance, setPerformance] = useState<Performance | null>(null);
  const [performanceLoading, setPerformanceLoading] = useState(true);
  const [performanceDate, setPerformanceDate] = useState(localDate());
  const [history, setHistory] = useState<Valuation[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [legacyItemId, setLegacyItemId] = useState("");
  const [name, setName] = useState("");
  const [symbol, setSymbol] = useState("");
  const [assetType, setAssetType] = useState("stock");
  const [market, setMarket] = useState("B3");
  const [currency, setCurrency] = useState("BRL");
  const [quantity, setQuantity] = useState("");
  const [averageCost, setAverageCost] = useState("");
  const [currentPrice, setCurrentPrice] = useState("");
  const [priceDate, setPriceDate] = useState(localDate());
  const [trackingStartDate, setTrackingStartDate] = useState(localDate());
  const [priceSource, setPriceSource] = useState("Informado manualmente");
  const [priceSourceUrl, setPriceSourceUrl] = useState("");
  const [updatePrice, setUpdatePrice] = useState("");
  const [updateDate, setUpdateDate] = useState(localDate());
  const [updateSource, setUpdateSource] = useState("Informado manualmente");
  const [updateSourceUrl, setUpdateSourceUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selected = positions.find(item => item.id === selectedId) ?? null;
  const linkedPatrimonyIds = new Set(positions.map(item => item.patrimony_item_id));
  const availableLegacyItems = legacyItems.filter(
    item => item.item_type === "asset" && item.category === "investment"
      && !linkedPatrimonyIds.has(item.id),
  );

  const loadPositions = useCallback(async () => {
    const rows = await request<Position[]>("/wealth/investments");
    setPositions(rows);
    if (rows.length && !rows.some(item => item.id === selectedId)) {
      setSelectedId(rows[0].id);
    }
    if (!rows.length) setSelectedId("");
    return rows;
  }, [selectedId]);

  const loadHistory = useCallback(async (positionId: string) => {
    const rows = await request<Valuation[]>(
      "/wealth/investments/" + positionId + "/valuations?limit=30",
    );
    setHistory(rows);
  }, []);

  const loadPerformance = useCallback(async (asOfDate: string) => {
    setPerformanceLoading(true);
    try {
      const result = await request<Performance>(
        "/wealth/investments/performance?as_of_date=" + encodeURIComponent(asOfDate),
      );
      setPerformance(result);
    } finally {
      setPerformanceLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    loadPerformance(localDate()).catch(e => {
      if (active) setError(e instanceof Error ? e.message : "Não foi possível calcular o desempenho.");
    });
    request<Position[]>("/wealth/investments")
      .then(rows => {
        if (!active) return;
        setPositions(rows);
        if (rows.length) setSelectedId(rows[0].id);
      })
      .catch(e => {
        if (active) setError(e instanceof Error ? e.message : "Não foi possível carregar a carteira.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [loadPerformance]);

  useEffect(() => {
    if (!selectedId) {
      setHistory([]);
      return;
    }
    let active = true;
    loadHistory(selectedId).catch(e => {
      if (active) setError(e instanceof Error ? e.message : "Não foi possível carregar o histórico de avaliações.");
    });
    return () => { active = false; };
  }, [selectedId, loadHistory]);

  async function submit(action: () => Promise<void>, success: string) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
      await loadPositions();
      await loadPerformance(performanceDate);
      await onRefresh?.();
      setMessage(success);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível concluir a operação.");
    } finally {
      setBusy(false);
    }
  }

  async function createPosition(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await submit(async () => {
      const created = await request<Position>("/wealth/investments", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          symbol: symbol.trim() || null,
          asset_type: assetType,
          market: market.trim() || null,
          currency: currency.trim().toUpperCase(),
          quantity: moneyInput(quantity),
          tracking_start_date: trackingStartDate,
          average_cost_unit: moneyInput(averageCost),
          current_price_unit: moneyInput(currentPrice),
          price_date: priceDate,
          price_source: priceSource.trim(),
          price_source_url: priceSourceUrl.trim() || null,
          patrimony_item_id: legacyItemId || null,
          idempotency_key: crypto.randomUUID(),
        }),
      });
      setSelectedId(created.id);
      setName("");
      setSymbol("");
      setQuantity("");
      setAverageCost("");
      setCurrentPrice("");
      setPriceSourceUrl("");
      setLegacyItemId("");
    }, "Posição registrada e vinculada ao patrimônio.");
  }

  async function recordPrice(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    await submit(async () => {
      await request("/wealth/investments/" + selected.id + "/valuations", {
        method: "POST",
        body: JSON.stringify({
          unit_price: moneyInput(updatePrice),
          price_date: updateDate,
          source: updateSource.trim(),
          source_url: updateSourceUrl.trim() || null,
          idempotency_key: crypto.randomUUID(),
        }),
      });
      setUpdatePrice("");
      setUpdateSourceUrl("");
      await loadHistory(selected.id);
    }, "Avaliação registrada no histórico.");
  }

  return (
    <section className="investment-portfolio">
      <div className="section-heading">
        <div>
          <span className="eyebrow">CARTEIRA INFORMATIVA</span>
          <h3>Posições de investimento</h3>
          <p>Cadastre posições e avaliações informadas manualmente. Não há cotação em tempo real nem execução de ordens.</p>
        </div>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {message && <p className="success-message" role="status">{message}</p>}

      <div className="investment-portfolio-grid">
        <article className="feature-card">
          <span className="eyebrow">NOVA POSIÇÃO</span>
          <h3>Registrar investimento</h3>
          <form className="transaction-form" onSubmit={createPosition}>
            <label>Nome do ativo<input required maxLength={120} value={name} onChange={e => setName(e.target.value)} placeholder="Ex.: ETF Ibovespa"/></label>
            <label>Ticker (opcional)<input maxLength={24} value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="Ex.: BOVA11"/></label>
            <label>Classe<select value={assetType} onChange={e => setAssetType(e.target.value)}>
              <option value="stock">Ação</option><option value="etf">ETF</option><option value="reit">FII</option><option value="fixed_income">Renda fixa</option><option value="fund">Fundo</option><option value="crypto">Criptoativo</option><option value="other">Outro</option>
            </select></label>
            <label>Mercado / emissor<input maxLength={60} value={market} onChange={e => setMarket(e.target.value)} placeholder="Ex.: B3 ou emissor"/></label>
            <label>Moeda<input required minLength={3} maxLength={3} pattern="[A-Za-z]{3}" value={currency} onChange={e => setCurrency(e.target.value.toUpperCase())}/></label>
            <label>Quantidade<input required inputMode="decimal" value={quantity} onChange={e => setQuantity(e.target.value)} placeholder="Ex.: 10"/></label>
            <label>Custo médio por unidade<input required inputMode="decimal" value={averageCost} onChange={e => setAverageCost(e.target.value)} placeholder="0,00"/></label>
            <label>Preço de referência por unidade<input required inputMode="decimal" value={currentPrice} onChange={e => setCurrentPrice(e.target.value)} placeholder="0,00"/></label>
            <label>Início do acompanhamento<input required type="date" value={trackingStartDate} onChange={e => setTrackingStartDate(e.target.value)}/></label>
            <label>Data do preço<input required type="date" value={priceDate} onChange={e => setPriceDate(e.target.value)}/></label>
            <label>Origem do preço<input required maxLength={100} value={priceSource} onChange={e => setPriceSource(e.target.value)} placeholder="Informado manualmente"/></label>
            <label>Link da fonte (opcional)<input type="url" maxLength={500} value={priceSourceUrl} onChange={e => setPriceSourceUrl(e.target.value)} placeholder="https://"/></label>
            {availableLegacyItems.length > 0 && <label>Vincular ativo patrimonial existente (opcional)<select value={legacyItemId} onChange={e => setLegacyItemId(e.target.value)}>
              <option value="">Criar novo item patrimonial</option>
              {availableLegacyItems.map(item => <option key={item.id} value={item.id}>{item.name} · {item.currency}</option>)}
            </select></label>}
            <button className="primary-button" disabled={busy}>Adicionar à carteira</button>
          </form>
        </article>

        <article className="feature-card">
          <span className="eyebrow">MINHAS POSIÇÕES</span>
          <h3>Carteira</h3>
          {loading ? <p className="muted">Carregando posições…</p> : positions.length === 0 ? (
            <p className="muted">Nenhuma posição cadastrada. Adicione seu primeiro investimento ao lado.</p>
          ) : (
            <div className="investment-position-list">
              {positions.map(position => (
                <button type="button" key={position.id} className={selectedId === position.id ? "investment-position-row active" : "investment-position-row"} onClick={() => setSelectedId(position.id)} aria-pressed={selectedId === position.id}>
                  <span><strong>{position.symbol || position.name}</strong><small>{position.name} · {quantityLabel(position.quantity)} unidades · {dateLabel(position.price_date + "T12:00:00")}</small></span>
                  <span><strong>{money(position.market_value, position.currency)}</strong><small className={Number(position.unrealized_gain) >= 0 ? "positive" : "negative"}>{money(position.unrealized_gain, position.currency)} · {percentageLabel(position.unrealized_return_percent)}</small></span>
                </button>
              ))}
            </div>
          )}
          {selected && (
            <div className="investment-position-detail">
              <div className="investment-detail-metrics">
                <div><span>Custo estimado</span><strong>{money(selected.cost_basis, selected.currency)}</strong></div>
                <div><span>Valor de referência</span><strong>{money(selected.market_value, selected.currency)}</strong></div>
                <div><span>Resultado nominal</span><strong className={Number(selected.unrealized_gain) >= 0 ? "positive" : "negative"}>{money(selected.unrealized_gain, selected.currency)}</strong></div>
              </div>
              <p className="field-hint">Acompanhamento desde {dateLabel(selected.tracking_start_date + "T12:00:00")}. Preço de {dateLabel(selected.price_date + "T12:00:00")} · {selected.price_source}. Resultado não realizado, sem proventos, taxas ou impostos.</p>
              <form className="investment-price-form" onSubmit={recordPrice}>
                <strong>Atualizar preço de referência</strong>
                <label>Novo preço unitário<input required inputMode="decimal" value={updatePrice} onChange={e => setUpdatePrice(e.target.value)} placeholder="0,00"/></label>
                <label>Data da avaliação<input required type="date" value={updateDate} onChange={e => setUpdateDate(e.target.value)}/></label>
                <label>Origem<input required maxLength={100} value={updateSource} onChange={e => setUpdateSource(e.target.value)}/></label>
                <label>Link da fonte (opcional)<input type="url" maxLength={500} value={updateSourceUrl} onChange={e => setUpdateSourceUrl(e.target.value)} placeholder="https://"/></label>
                <button className="primary-button" disabled={busy}>Registrar avaliação</button>
              </form>
              <div className="investment-history">
                <strong>Histórico de avaliações</strong>
                {history.length === 0 ? <p className="muted">Nenhuma avaliação registrada.</p> : history.map(row => (
                  <div key={row.id}><span>{dateLabel(row.price_date + "T12:00:00")} · {row.source}</span><strong>{money(row.unit_price, selected.currency)}</strong></div>
                ))}
              </div>
              <InvestmentEventsPanel position={selected} onEventChanged={async () => { await loadPositions(); await loadPerformance(performanceDate); await onRefresh?.(); }}/>
            </div>
          )}
        </article>
      </div>
      <section className="investment-performance">
        <div className="investment-events-heading"><strong>Desempenho da carteira</strong><span>Retorno ponderado pelo dinheiro · XIRR</span></div>
        <form className="investment-performance-date" onSubmit={event => { event.preventDefault(); void loadPerformance(performanceDate).catch(e => setError(e instanceof Error ? e.message : "Não foi possível recalcular o histórico.")); }}>
          <label>Data de referência<input type="date" value={performanceDate} onChange={event => setPerformanceDate(event.target.value)} required /></label>
          <button className="primary-button" type="submit" disabled={performanceLoading}>Recalcular desempenho</button>
          {performance && <span className="field-hint">Resultado até {dateLabel(performance.as_of_date + "T12:00:00")}</span>}
        </form>
        {performanceLoading ? <p className="muted">Calculando desempenho…</p> : !performance || performance.by_currency.length === 0 ? (
          <p className="muted">Cadastre uma posição para iniciar o acompanhamento.</p>
        ) : (
          <>
            {performance.by_currency.map(item => (
              <div className="investment-performance-row" key={item.currency}>
                <strong>{item.currency}</strong>
                <div><span>Nominal</span><strong>{xirrLabel(item.nominal_xirr_percent)}</strong><small>{performanceStatusLabel(item.nominal_status)} · {item.positions_included} incluídas · {item.positions_excluded} excluídas</small></div>
                <div><span>Real · IPCA</span><strong>{xirrLabel(item.real_xirr_percent)}</strong><small>{performanceStatusLabel(item.real_status)}{item.real_as_of_date ? " · até " + dateLabel(item.real_as_of_date + "T12:00:00") : ""}{item.ipca_series_code ? " · SGS " + item.ipca_series_code : ""}</small></div>
              </div>
            ))}
            <div className="investment-performance-details">
              <strong>Resultado por posição</strong>
              {performance.positions.map(item => (
                <article className="investment-performance-position" key={item.position_id}>
                  <header><strong>{item.name}</strong><span>{item.currency} · desde {dateLabel(item.tracking_start_date + "T12:00:00")}</span></header>
                  <div className="investment-detail-metrics">
                    <div><span>Quantidade na data</span><strong>{quantityLabel(item.quantity_at_end)}</strong></div>
                    <div><span>Custo-base remanescente</span><strong>{money(item.cost_basis_remaining, item.currency)}</strong></div>
                    <div><span>Valor terminal</span><strong>{item.market_value_terminal === null ? "Indisponível" : money(item.market_value_terminal, item.currency)}</strong></div>
                    <div><span>Resultado não realizado</span><strong className={item.unrealized_gain === null ? "" : Number(item.unrealized_gain) >= 0 ? "positive" : "negative"}>{item.unrealized_gain === null ? "Indisponível" : money(item.unrealized_gain, item.currency)}</strong></div>
                    <div><span>Resultado realizado</span><strong>{money(item.realized_gain, item.currency)}</strong></div>
                    <div><span>Rendimentos líquidos</span><strong>{money(item.income_net, item.currency)}</strong></div>
                  </div>
                  <p className="field-hint">XIRR nominal: {xirrLabel(item.nominal_xirr_percent)} · {performanceStatusLabel(item.nominal_status)}. XIRR real: {xirrLabel(item.real_xirr_percent)} · {performanceStatusLabel(item.real_status)}.</p>
                  <small className="field-hint">Preço: {item.valuation_date ? dateLabel(item.valuation_date + "T12:00:00") + " · " + item.price_age_days + " dias" : performanceStatusLabel(item.market_value_status)} · {item.event_count} eventos considerados.</small>
                </article>
              ))}
            </div>
          </>
        )}
        <p className="field-hint">A consulta histórica considera somente eventos e avaliações até a data escolhida. A rentabilidade real usa IPCA mensal e pode ter defasagem de publicação. Valores indisponíveis não são estimados.</p>
      </section>
      <p className="field-hint">Os valores são referências informadas pelo usuário. Não representam cotação ao vivo, recomendação de investimento ou ordem enviada a uma corretora. A posição fica vinculada ao patrimônio para não duplicar o valor total.</p>
    </section>
  );
}
