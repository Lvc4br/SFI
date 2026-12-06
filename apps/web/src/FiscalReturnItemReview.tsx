import { useEffect, useState } from "react";
import { request } from "./api";

type Unit = "un" | "kg" | "g" | "l" | "ml";
type FiscalItem = { id: string; description: string; quantity: string; unit: string | null };
type Candidate = {
  original_document_item_id: string;
  line_number: number;
  description: string;
  product_id: string;
  product_name: string;
  base_unit: Unit;
  original_quantity: string;
  already_returned: string;
  remaining_quantity: string;
};
type Review = {
  id: string;
  return_document_item_id: string;
  original_document_item_id: string;
  product_id: string;
  target_lot_id: string | null;
  decision: "quarantined" | "restocked" | "discarded";
  quantity: string;
  input_quantity: string;
  input_unit: Unit;
  review_note: string | null;
  received_at: string;
  reviewed_at: string;
  resolved_at: string | null;
};

function localDateTimeNow() {
  const date = new Date();
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

function fiscalUnit(value: string | null): Unit | null {
  const normalized = value?.trim().toUpperCase();
  const units: Record<string, Unit> = {
    UN: "un", UND: "un", UNID: "un", PC: "un", "PÇ": "un",
    KG: "kg", KGS: "kg", G: "g", GR: "g",
    L: "l", LT: "l", ML: "ml", MLT: "ml",
  };
  return normalized ? units[normalized] ?? null : null;
}

function compatibleUnits(baseUnit: Unit): Unit[] {
  if (baseUnit === "kg") return ["kg", "g"];
  if (baseUnit === "g") return ["g", "kg"];
  if (baseUnit === "l") return ["l", "ml"];
  if (baseUnit === "ml") return ["ml", "l"];
  return ["un"];
}

export function FiscalReturnItemReview({
  item, candidates, review, onRefresh,
}: {
  item: FiscalItem;
  candidates: Candidate[];
  review?: Review;
  onRefresh: () => Promise<void>;
}) {
  const [originalItemId, setOriginalItemId] = useState("");
  const [unit, setUnit] = useState<Unit | "">("");
  const [decision, setDecision] = useState<"quarantined" | "restocked" | "discarded">("quarantined");
  const [receivedAt, setReceivedAt] = useState(localDateTimeNow);
  const [lotMode, setLotMode] = useState<"original" | "new">("original");
  const [expiresOn, setExpiresOn] = useState("");
  const [expiryVerified, setExpiryVerified] = useState(false);
  const [lotCode, setLotCode] = useState("");
  const [note, setNote] = useState("");
  const [resolveDecision, setResolveDecision] = useState<"restocked" | "discarded">("restocked");
  const [resolveLotMode, setResolveLotMode] = useState<"original" | "new">("original");
  const [resolveExpiresOn, setResolveExpiresOn] = useState("");
  const [resolveExpiryVerified, setResolveExpiryVerified] = useState(false);
  const [resolveLotCode, setResolveLotCode] = useState("");
  const [resolveNote, setResolveNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selectedCandidate = candidates.find(row => row.original_document_item_id === originalItemId);
  const unitOptions = selectedCandidate ? compatibleUnits(selectedCandidate.base_unit) : [];

  useEffect(() => {
    if (!originalItemId && candidates.length) setOriginalItemId(candidates[0].original_document_item_id);
  }, [candidates, originalItemId]);

  useEffect(() => {
    if (!selectedCandidate) {
      setUnit("");
      return;
    }
    const mapped = fiscalUnit(item.unit);
    const options = compatibleUnits(selectedCandidate.base_unit);
    setUnit(mapped && options.includes(mapped) ? mapped : selectedCandidate.base_unit);
  }, [selectedCandidate?.original_document_item_id, selectedCandidate?.base_unit, item.unit]);

  async function submitReview() {
    if (!selectedCandidate || !unit) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const payload: Record<string, unknown> = {
        original_document_item_id: originalItemId,
        unit,
        decision,
        received_at: new Date(receivedAt).toISOString(),
        note: note.trim() || null,
      };
      if (decision === "restocked") {
        payload.lot_mode = lotMode;
        payload.expires_on = expiresOn || null;
        payload.expiry_verified = expiryVerified;
        payload.lot_code = lotCode.trim() || null;
      }
      await request("/pantry/fiscal-return-items/" + item.id + "/review", {
        method: "POST", body: JSON.stringify(payload),
      });
      setMessage(decision === "quarantined"
        ? "Devolução em quarentena. O saldo disponível não foi alterado."
        : decision === "restocked"
          ? "Produto reintegrado ao estoque com rastreabilidade."
          : "Devolução descartada, sem entrada no estoque.");
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível revisar a devolução.");
    } finally { setBusy(false); }
  }

  async function resolveQuarantine() {
    if (!review) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const payload: Record<string, unknown> = {
        decision: resolveDecision,
        note: resolveNote.trim() || null,
      };
      if (resolveDecision === "restocked") {
        payload.lot_mode = resolveLotMode;
        payload.expires_on = resolveExpiresOn || null;
        payload.expiry_verified = resolveExpiryVerified;
        payload.lot_code = resolveLotCode.trim() || null;
      }
      await request("/pantry/fiscal-returns/" + review.id + "/resolve", {
        method: "POST", body: JSON.stringify(payload),
      });
      setMessage(resolveDecision === "restocked"
        ? "Quarentena resolvida: produto reintegrado ao estoque."
        : "Quarentena resolvida: produto descartado sem entrada no estoque.");
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível resolver a quarentena.");
    } finally { setBusy(false); }
  }

  return (
    <div className="fiscal-return-review">
      <div className="fiscal-return-review-heading">
        <strong>Revisão da devolução</strong>
        {review && <span className={"fiscal-return-state " + review.decision}>
          {review.decision === "quarantined" ? "Em quarentena" : review.decision === "restocked" ? "Reintegrada" : "Descartada"}
        </span>}
      </div>

      {review ? <>
        <p className="fiscal-return-review-summary">
          Quantidade: {review.input_quantity} {review.input_unit}
          {review.review_note ? " · " + review.review_note : ""}
        </p>
        {review.decision === "quarantined" ? (
          <div className="fiscal-return-resolution">
            <p className="muted">Este item permanece fora do estoque disponível até uma decisão explícita.</p>
            <label>Decisão final
              <select value={resolveDecision} onChange={e => setResolveDecision(e.target.value as "restocked" | "discarded")}>
                <option value="restocked">Reintegrar ao estoque</option>
                <option value="discarded">Descartar</option>
              </select>
            </label>
            {resolveDecision === "restocked" && <>
              <label>Destino do lote
                <select value={resolveLotMode} onChange={e => setResolveLotMode(e.target.value as "original" | "new")}>
                  <option value="original">Lote original (se único e válido)</option>
                  <option value="new">Criar novo lote de retorno</option>
                </select>
              </label>
              {resolveLotMode === "new" && <>
                <label>Código do novo lote (opcional)<input value={resolveLotCode} maxLength={60} onChange={e => setResolveLotCode(e.target.value)} placeholder="Gerado automaticamente se vazio"/></label>
                <label>Validade do novo lote<input type="date" value={resolveExpiresOn} onChange={e => setResolveExpiresOn(e.target.value)}/></label>
              </>}
              <label className="fiscal-return-checkbox"><input type="checkbox" checked={resolveExpiryVerified} onChange={e => setResolveExpiryVerified(e.target.checked)}/> Confirmei a condição do produto e verifiquei a validade</label>
            </>}
            {resolveDecision === "discarded" && <label>Motivo do descarte<input value={resolveNote} onChange={e => setResolveNote(e.target.value)} maxLength={240}/></label>}
            <button className="secondary-button" disabled={busy || (resolveDecision === "restocked" && !resolveExpiryVerified) || (resolveDecision === "discarded" && !resolveNote.trim())} onClick={() => void resolveQuarantine()}>
              {busy ? "Salvando…" : "Resolver quarentena"}
            </button>
          </div>
        ) : (
          <p className="fiscal-return-review-summary">
            {review.decision === "restocked"
              ? "A entrada foi registrada com vínculo à saída e ao documento fiscal original."
              : "O item foi descartado e não aumentou o saldo da Despensa."}
          </p>
        )}
      </> : candidates.length === 0 ? (
        <p className="muted">Nenhum item da NF-e original possui uma saída de estoque concluída e rastreável.</p>
      ) : (
        <div className="fiscal-return-review-form">
          <label>Item da venda original
            <select value={originalItemId} onChange={e => setOriginalItemId(e.target.value)}>
              <option value="">Selecione o item original</option>
              {candidates.map(candidate => (
                <option key={candidate.original_document_item_id} value={candidate.original_document_item_id} disabled={Number(candidate.remaining_quantity) <= 0}>
                  {candidate.description} · {candidate.product_name} · disponível: {candidate.remaining_quantity} {candidate.base_unit}
                </option>
              ))}
            </select>
          </label>
          {selectedCandidate && <>
            <p className="fiscal-return-review-summary">
              Produto vinculado: <strong>{selectedCandidate.product_name}</strong> · já devolvido {selectedCandidate.already_returned} de {selectedCandidate.original_quantity} {selectedCandidate.base_unit}
            </p>
            <div className="fiscal-return-fields">
              <label>Unidade da devolução
                <select value={unit} onChange={e => setUnit(e.target.value as Unit)}>
                  <option value="">Selecione</option>
                  {unitOptions.map(option => <option key={option} value={option}>{option}</option>)}
                </select>
              </label>
              <label>Recebido em<input type="datetime-local" value={receivedAt} onChange={e => setReceivedAt(e.target.value)}/></label>
              <label>Condição do produto
                <select value={decision} onChange={e => setDecision(e.target.value as "quarantined" | "restocked" | "discarded")}>
                  <option value="quarantined">Quarentena — precisa de inspeção</option>
                  <option value="restocked">Aprovado para reintegração</option>
                  <option value="discarded">Impróprio — descartar</option>
                </select>
              </label>
            </div>
            {decision === "restocked" && <>
              <label>Destino do lote
                <select value={lotMode} onChange={e => setLotMode(e.target.value as "original" | "new")}>
                  <option value="original">Lote original (se único e válido)</option>
                  <option value="new">Novo lote de retorno</option>
                </select>
              </label>
              {lotMode === "new" && <>
                <label>Código do novo lote (opcional)<input value={lotCode} maxLength={60} onChange={e => setLotCode(e.target.value)} placeholder="Gerado automaticamente se vazio"/></label>
                <label>Validade do novo lote<input type="date" value={expiresOn} onChange={e => setExpiresOn(e.target.value)}/></label>
              </>}
              <label className="fiscal-return-checkbox"><input type="checkbox" checked={expiryVerified} onChange={e => setExpiryVerified(e.target.checked)}/> Confirmei a condição do produto e verifiquei a validade</label>
            </>}
            {(decision === "quarantined" || decision === "discarded") && <label>
              {decision === "quarantined" ? "Motivo da quarentena" : "Motivo do descarte"}
              <input value={note} onChange={e => setNote(e.target.value)} maxLength={240}/>
            </label>}
            <button className="secondary-button" disabled={busy || !unit || !receivedAt || (decision === "restocked" && !expiryVerified) || ((decision === "quarantined" || decision === "discarded") && !note.trim())} onClick={() => void submitReview()}>
              {busy ? "Salvando…" : "Registrar revisão da devolução"}
            </button>
          </>}
        </div>
      )}
      {message && <p className="success-message" role="status">{message}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  );
}
