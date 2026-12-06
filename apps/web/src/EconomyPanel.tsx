import { useCallback, useEffect, useMemo, useState } from "react";
import { request } from "./api";

type Observation = {
  observation_date: string;
  value: string;
  source_name: string;
  source_series_code: string;
  source_url: string;
  retrieved_at: string;
};
type Indicator = {
  code: string;
  name: string;
  description: string;
  unit: string;
  frequency: string;
  source_name: string;
  source_series_code: string;
  source_url: string;
  latest: Observation | null;
};
type RefreshResult = {
  code: string;
  refreshed: boolean;
  updated_observations: number;
  message: string;
  latest: Observation | null;
};

function formatValue(value: string, unit: string) {
  const formatted = new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  }).format(Number(value));
  return formatted + " " + unit;
}

function formatObservationDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit", month: "short", year: "numeric",
  }).format(new Date(value + "T12:00:00"));
}

export function EconomyPanel() {
  const [indicators, setIndicators] = useState<Indicator[]>([]);
  const [selectedCode, setSelectedCode] = useState("selic");
  const [observations, setObservations] = useState<Observation[]>([]);
  const [loading, setLoading] = useState(true);
  const [seriesLoading, setSeriesLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selected = indicators.find(item => item.code === selectedCode) ?? null;

  const loadIndicators = useCallback(async () => {
    const rows = await request<Indicator[]>("/economy/indicators");
    setIndicators(rows);
    if (!rows.some(item => item.code === selectedCode) && rows.length) {
      setSelectedCode(rows[0].code);
    }
  }, [selectedCode]);

  const loadSeries = useCallback(async (code: string) => {
    setSeriesLoading(true);
    setObservations([]);
    try {
      const rows = await request<Observation[]>(
        "/economy/indicators/" + code + "/series?limit=120",
      );
      setObservations(rows);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível carregar o histórico.");
    } finally {
      setSeriesLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    request<Indicator[]>("/economy/indicators")
      .then(rows => {
        if (!active) return;
        setIndicators(rows);
        if (rows.length) {
          setSelectedCode(current => rows.some(item => item.code === current) ? current : rows[0].code);
        }
      })
      .catch(e => {
        if (active) setError(e instanceof Error ? e.message : "Não foi possível carregar os indicadores.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (selectedCode) void loadSeries(selectedCode);
  }, [selectedCode, loadSeries]);

  async function refreshSelected() {
    if (!selected) return;
    setRefreshing(true);
    setError("");
    setMessage("");
    try {
      const result = await request<RefreshResult>(
        "/economy/indicators/" + selected.code + "/refresh?limit=120",
        { method: "POST" },
      );
      setMessage(result.message);
      await loadIndicators();
      await loadSeries(selected.code);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível atualizar a série oficial.");
    } finally {
      setRefreshing(false);
    }
  }

  const chart = useMemo(() => {
    const values = observations.slice().reverse();
    if (values.length < 2) return null;
    const numeric = values.map(row => Number(row.value));
    const min = Math.min(...numeric);
    const max = Math.max(...numeric);
    const range = max - min || 1;
    const width = 720;
    const height = 220;
    const left = 18;
    const right = width - 18;
    const top = 18;
    const bottom = height - 24;
    const points = numeric.map((value, index) => {
      const x = left + (index / (numeric.length - 1)) * (right - left);
      const y = bottom - ((value - min) / range) * (bottom - top);
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    return { points, min, max, first: values[0].observation_date, last: values[values.length - 1].observation_date };
  }, [observations]);

  return (
    <section className="economy-panel">
      <div className="section-heading">
        <div>
          <span className="eyebrow">INDICADORES OFICIAIS</span>
          <h2>Economia brasileira</h2>
          <p>Consulte séries históricas do Banco Central do Brasil. Os indicadores são referências econômicas, não recomendações de investimento.</p>
        </div>
        <button className="primary-button" onClick={() => void refreshSelected()} disabled={!selected || refreshing || loading}>
          {refreshing ? "Atualizando…" : "↻ Atualizar série"}
        </button>
      </div>

      {error && <div className="notice error" role="alert">{error}</div>}
      {message && <p className="success-message" role="status">{message}</p>}

      {loading ? <section className="empty-panel"><p>Carregando indicadores oficiais…</p></section> : (
        <>
          <div className="economy-indicator-grid">
            {indicators.map(indicator => (
              <button
                type="button"
                key={indicator.code}
                className={selectedCode === indicator.code ? "economy-indicator-card active" : "economy-indicator-card"}
                onClick={() => { setSelectedCode(indicator.code); setMessage(""); setError(""); }}
                aria-pressed={selectedCode === indicator.code}
              >
                <span>{indicator.name}</span>
                <strong>{indicator.latest ? formatValue(indicator.latest.value, indicator.unit) : "Sem dados"}</strong>
                <small>{indicator.latest ? "Referência de " + formatObservationDate(indicator.latest.observation_date) : indicator.frequency + " · " + indicator.unit}</small>
              </button>
            ))}
          </div>

          {selected && <section className="economy-detail-panel">
            <header className="economy-detail-heading">
              <div>
                <span className="eyebrow">{selected.frequency.toUpperCase()} · SGS {selected.source_series_code}</span>
                <h3>{selected.name}</h3>
                <p>{selected.description}</p>
              </div>
              {selected.latest && <div className="economy-latest-value">
                <strong>{formatValue(selected.latest.value, selected.unit)}</strong>
                <span>Última observação · {formatObservationDate(selected.latest.observation_date)}</span>
              </div>}
            </header>

            <div className="economy-chart-heading">
              <strong>Histórico recente</strong>
              <span>{observations.length} observações · até 120 registros</span>
            </div>
            {seriesLoading ? <p className="muted">Carregando histórico…</p> : observations.length === 0 ? (
              <div className="empty-panel economy-empty">
                <p>Esta série ainda não foi carregada. Use “Atualizar série” para consultar os dados oficiais.</p>
              </div>
            ) : chart ? (
              <div className="economy-chart">
                <div className="economy-chart-scale"><span>{formatValue(String(chart.max), selected.unit)}</span><span>{formatValue(String(chart.min), selected.unit)}</span></div>
                <svg viewBox="0 0 720 220" role="img" aria-label={"Histórico de " + selected.name}>
                  <line x1="18" y1="18" x2="702" y2="18"/>
                  <line x1="18" y1="116" x2="702" y2="116"/>
                  <line x1="18" y1="196" x2="702" y2="196"/>
                  <polyline points={chart.points}/>
                </svg>
                <div className="economy-chart-dates"><span>{formatObservationDate(chart.first)}</span><span>{formatObservationDate(chart.last)}</span></div>
              </div>
            ) : <p className="muted">São necessárias ao menos duas observações para desenhar a série.</p>}

            <div className="economy-history">
              <div className="economy-chart-heading"><strong>Últimas observações</strong><span>Fonte: {selected.source_name}</span></div>
              <div className="economy-history-list">
                {observations.slice(0, 12).map(row => (
                  <div key={row.observation_date}>
                    <span>{formatObservationDate(row.observation_date)}</span>
                    <strong>{formatValue(row.value, selected.unit)}</strong>
                  </div>
                ))}
              </div>
            </div>
            <footer className="economy-source">
              <span>Fonte oficial · {selected.source_name}</span>
              <a href={selected.source_url} target="_blank" rel="noreferrer">Abrir série no Banco Central ↗</a>
            </footer>
          </section>}
        </>
      )}
    </section>
  );
}
