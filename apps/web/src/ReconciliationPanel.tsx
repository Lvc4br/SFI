import { useCallback, useEffect, useRef, useState } from "react";
import { dateLabel, money, request } from "./api";

type Account = { id: string; name: string; account_type: string; currency: string };
type Entry = {
  id: string; account_id: string; occurred_at: string; description: string;
  transaction_type: "income" | "expense"; amount: string;
  status: "unmatched" | "matched" | "ignored"; matched_transaction_id: string | null;
};
type Candidate = {
  id: string; description: string; occurred_at: string;
  transaction_type: "income" | "expense"; amount: string;
};
type Summary = {
  account_id: string; total_entries: number; matched: number;
  unmatched: number; ignored: number; unmatched_income: string; unmatched_expense: string;
};
type PdfJob = {
  id: string; task_type: string; status: "queued" | "processing" | "succeeded" | "failed" | "cancelled";
  attempts: number; max_attempts: number; last_error_code: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
};
type PdfExtraction = {
  id: string; job_id: string; extracted_text: string; char_count: number; page_count: number;
  content_sha256: string; parser_version: string; status: "pending_review" | "accepted" | "rejected";
  created_at: string; reviewed_at: string | null;
};
type PdfCandidate = {
  candidate_id: string; line_number: number; occurred_at: string; description: string;
  transaction_type: "income" | "expense"; amount: string; raw_line: string;
};
type PdfImportSummary = {
  import_id: string; rows_processed: number; created: number; skipped: number;
};

export function ReconciliationPanel({ accounts }: { accounts: Account[] }) {
  const eligibleAccounts = accounts.filter(account => account.account_type !== "credit");
  const [accountId, setAccountId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [candidates, setCandidates] = useState<Record<string, Candidate[]>>({});
  const [candidateLoading, setCandidateLoading] = useState<Record<string, boolean>>({});
  const [candidateErrors, setCandidateErrors] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Record<string, string>>({});
  const [filter, setFilter] = useState<"unmatched" | "matched" | "ignored">("unmatched");
  const [busy, setBusy] = useState(false);
  const [entriesLoading, setEntriesLoading] = useState(false);
  const refreshSequence = useRef(0);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const pdfImportEnabled = import.meta.env.VITE_PDF_IMPORT_ENABLED === "true";
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pdfIdempotencyKey, setPdfIdempotencyKey] = useState("");
  const pdfFileInputRef = useRef<HTMLInputElement>(null);
  const [pdfJobs, setPdfJobs] = useState<PdfJob[]>([]);
  const [pdfJob, setPdfJob] = useState<PdfJob | null>(null);
  const [pdfResult, setPdfResult] = useState<PdfExtraction | null>(null);
  const [pdfCandidates, setPdfCandidates] = useState<PdfCandidate[]>([]);
  const [selectedPdfCandidateIds, setSelectedPdfCandidateIds] = useState<string[]>([]);
  const [pdfImportAccountId, setPdfImportAccountId] = useState(accountId);
  const [pdfImportSummary, setPdfImportSummary] = useState<PdfImportSummary | null>(null);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfError, setPdfError] = useState("");
  const [pdfMessage, setPdfMessage] = useState("");

  const refresh = useCallback(async () => {
    const sequence = ++refreshSequence.current;
    setEntriesLoading(true);
    try {
      const [rows, totals] = await Promise.all([
        request<Entry[]>(`/reconciliation/entries?account_id=${encodeURIComponent(accountId)}&status=${filter}&limit=200`),
        request<Summary[]>("/reconciliation/summary"),
      ]);
      if (sequence !== refreshSequence.current) return;
      setEntries(rows);
      setSummaries(totals);
    } finally {
      if (sequence === refreshSequence.current) setEntriesLoading(false);
    }
  }, [accountId, filter]);

  useEffect(() => {
    if (!accountId) return;
    setEntries([]);
    setError("");
    void refresh().catch(e => setError(e instanceof Error ? e.message : "Falha ao carregar conciliação."));
  }, [accountId, refresh]);

  useEffect(() => {
    if (accountId) setPdfImportAccountId(accountId);
  }, [accountId]);

  const loadPdfJobs = useCallback(async () => {
    const rows = await request<PdfJob[]>("/jobs?limit=50");
    const filtered = rows.filter(job => job.task_type === "bank_statement.pdf.extract.v1");
    setPdfJobs(filtered);
  }, []);

  const loadPdfJob = useCallback(async (jobId: string) => {
    const job = await request<PdfJob>("/jobs/" + encodeURIComponent(jobId));
    setPdfJob(job);
    if (job.status === "succeeded") {
      const result = await request<PdfExtraction>("/jobs/" + encodeURIComponent(jobId) + "/pdf-extraction");
      setPdfResult(result);
      setPdfCandidates([]);
      setSelectedPdfCandidateIds([]);
      setPdfImportSummary(null);
      if (result.status === "accepted") {
        const candidates = await request<PdfCandidate[]>(
          "/jobs/" + encodeURIComponent(jobId) + "/pdf-extraction/candidates",
        );
        setPdfCandidates(candidates);
      } else {
        setPdfCandidates([]);
      }
      setSelectedPdfCandidateIds([]);
      setPdfImportSummary(null);
    } else {
      setPdfResult(null);
      setPdfCandidates([]);
      setSelectedPdfCandidateIds([]);
      setPdfImportSummary(null);
    }
    return job;
  }, []);

  useEffect(() => {
    if (!pdfImportEnabled) return;
    void loadPdfJobs().catch(loadError => {
      setPdfError(loadError instanceof Error ? loadError.message : "Não foi possível carregar as tarefas PDF.");
    });
  }, [loadPdfJobs, pdfImportEnabled]);

  useEffect(() => {
    if (!pdfImportEnabled || pdfJob || !pdfJobs.length) return;
    void loadPdfJob(pdfJobs[0].id).catch(loadError => {
      setPdfError(loadError instanceof Error ? loadError.message : "Não foi possível carregar o resultado PDF.");
    });
  }, [loadPdfJob, pdfImportEnabled, pdfJob, pdfJobs]);

  async function submitPdf() {
    if (!pdfFile || !pdfImportEnabled) return;
    if (pdfFile.size === 0 || pdfFile.size > 2 * 1024 * 1024) {
      setPdfError("O PDF precisa ter conteúdo e respeitar o limite de 2 MiB.");
      return;
    }
    const signature = new TextDecoder().decode(await pdfFile.slice(0, 5).arrayBuffer());
    if (signature !== "%PDF-") {
      setPdfError("O arquivo selecionado não possui assinatura PDF válida.");
      return;
    }
    setPdfBusy(true);
    setPdfError("");
    setPdfMessage("");
    try {
      const job = await request<PdfJob>("/jobs/pdf-extractions", {
        method: "POST",
        headers: {
          "Content-Type": "application/pdf",
          "Idempotency-Key": pdfIdempotencyKey || crypto.randomUUID(),
        },
        body: pdfFile,
      });
      setPdfJob(job);
      setPdfJobs(current => [job, ...current.filter(item => item.id !== job.id)]);
      setPdfFile(null);
      setPdfIdempotencyKey("");
      if (pdfFileInputRef.current) pdfFileInputRef.current.value = "";
      setPdfMessage("PDF enviado para processamento. Nenhuma movimentação financeira foi criada.");
      try {
        await loadPdfJob(job.id);
      } catch {
        setPdfError("O PDF foi enviado, mas não foi possível atualizar o status. Use Atualizar processamento.");
      }
    } catch (uploadError) {
      setPdfError(uploadError instanceof Error ? uploadError.message : "Não foi possível enviar o PDF.");
    } finally {
      setPdfBusy(false);
    }
  }

  async function refreshPdfJob() {
    if (!pdfJob) return;
    setPdfBusy(true);
    setPdfError("");
    try {
      const job = await loadPdfJob(pdfJob.id);
      setPdfMessage(job.status === "succeeded"
        ? "Extração concluída. Confira o texto antes de registrar qualquer informação."
        : job.status === "failed"
          ? "O processamento terminou com erro: " + (job.last_error_code ?? "falha não identificada") + "."
          : "Status atualizado.");
      await loadPdfJobs();
    } catch (loadError) {
      setPdfError(loadError instanceof Error ? loadError.message : "Não foi possível atualizar o processamento.");
    } finally {
      setPdfBusy(false);
    }
  }

  async function reviewPdf(decision: "accepted" | "rejected") {
    if (!pdfJob || !pdfResult || pdfResult.status !== "pending_review") return;
    setPdfBusy(true);
    setPdfError("");
    try {
      const result = await request<PdfExtraction>(
        "/jobs/" + encodeURIComponent(pdfJob.id) + "/pdf-extraction/review",
        { method: "POST", body: JSON.stringify({ decision }) },
      );
      setPdfResult(result);
      if (decision === "accepted") {
        try {
          await loadPdfJob(pdfJob.id);
        } catch {
          setPdfError("O texto foi aceito, mas não foi possível preparar os candidatos. Atualize o processamento para tentar novamente.");
        }
      } else {
        setPdfCandidates([]);
        setSelectedPdfCandidateIds([]);
      }
      setPdfMessage(decision === "accepted"
        ? "Texto aceito. Confira e selecione as linhas que deseja enviar à conciliação."
        : "Resultado rejeitado. Nenhuma movimentação foi criada.");
    } catch (reviewError) {
      setPdfError(reviewError instanceof Error ? reviewError.message : "Não foi possível salvar a revisão.");
    } finally {
      setPdfBusy(false);
    }
  }

  async function importPdfCandidates() {
    if (!pdfJob || !pdfResult || pdfResult.status !== "accepted" || !pdfImportAccountId || !selectedPdfCandidateIds.length) return;
    setPdfBusy(true);
    setPdfError("");
    setPdfMessage("");
    try {
      const summary = await request<PdfImportSummary>(
        "/jobs/" + encodeURIComponent(pdfJob.id) + "/pdf-extraction/import",
        {
          method: "POST",
          body: JSON.stringify({
            account_id: pdfImportAccountId,
            candidate_ids: selectedPdfCandidateIds,
          }),
        },
      );
      setPdfImportSummary(summary);
      setPdfMessage(
        summary.created + " linha(s) adicionada(s) à conciliação; " +
        summary.skipped + " ignorada(s) por duplicidade. Nenhuma transação ou saldo foi alterado.",
      );
      setAccountId(pdfImportAccountId);
      setSelectedPdfCandidateIds([]);
      if (pdfImportAccountId === accountId) {
        try {
          await refresh();
        } catch {
          setPdfError("As linhas foram importadas, mas a conciliação não pôde ser atualizada. Atualize a lista.");
        }
      }
    } catch (importError) {
      setPdfError(importError instanceof Error ? importError.message : "Não foi possível importar as linhas selecionadas.");
    } finally {
      setPdfBusy(false);
    }
  }

  useEffect(() => {
    if (!accountId && eligibleAccounts.length) setAccountId(eligibleAccounts[0].id);
  }, [accountId, eligibleAccounts]);

  async function importFile() {
    if (!file || !accountId) return;
    const selectedFile = file;
    const targetAccountId = accountId;
    const extension = selectedFile.name.toLowerCase().split(".").pop();
    if (!["csv", "ofx", "xlsx"].includes(extension ?? "")) {
      setError("Formato inválido. Selecione um arquivo CSV, OFX ou XLSX.");
      return;
    }
    if (selectedFile.size === 0 || selectedFile.size > 2 * 1024 * 1024) {
      setError("O arquivo precisa ter conteúdo e respeitar o limite de 2 MiB.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      const isBinary = extension === "ofx" || extension === "xlsx";
      const endpoint = extension === "ofx" || extension === "xlsx" ? extension : "csv";
      const content = isBinary ? await selectedFile.arrayBuffer() : await selectedFile.text();
      const contentType = endpoint === "ofx" ? "application/x-ofx" : endpoint === "xlsx" ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" : "text/csv; charset=utf-8";
      const result = await request<{ rows_processed: number; created: number; skipped: number }>(
        `/reconciliation/imports/${endpoint}?account_id=${encodeURIComponent(targetAccountId)}&file_name=${encodeURIComponent(selectedFile.name)}`,
        { method: "POST", headers: { "Content-Type": contentType }, body: content },
      );
      setMessage(`Extrato processado: ${result.rows_processed} linhas lidas, ${result.created} novos lançamentos e ${result.skipped} ignorados por duplicidade.`);
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      try {
        await refresh();
      } catch {
        setError("O extrato foi importado, mas a lista não pôde ser atualizada. Atualize a conciliação para conferir os lançamentos.");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível importar o extrato."); }
    finally { setBusy(false); }
  }

  async function loadCandidates(entry: Entry) {
    setError("");
    setCandidates(current => ({ ...current, [entry.id]: [] }));
    setCandidateErrors(current => ({ ...current, [entry.id]: "" }));
    setCandidateLoading(current => ({ ...current, [entry.id]: true }));
    setSelected(current => ({ ...current, [entry.id]: "" }));
    try {
      const rows = await request<Candidate[]>(`/reconciliation/entries/${entry.id}/candidates`);
      setCandidates(current => ({ ...current, [entry.id]: rows }));
    } catch (e) {
      setCandidateErrors(current => ({ ...current, [entry.id]: e instanceof Error ? e.message : "Não foi possível buscar correspondências." }));
    }
    finally { setCandidateLoading(current => ({ ...current, [entry.id]: false })); }
  }

  function candidateDateDifference(entry: Entry, candidate: Candidate) {
    return Math.round(Math.abs(new Date(entry.occurred_at).getTime() - new Date(candidate.occurred_at).getTime()) / 86400000);
  }

  async function match(entry: Entry) {
    const transactionId = selected[entry.id];
    if (!transactionId) return;
    setBusy(true); setError("");
    try {
      await request<Entry>(`/reconciliation/entries/${entry.id}/match`, {
        method: "POST", body: JSON.stringify({ transaction_id: transactionId }),
      });
      setMessage("Lançamento conciliado.");
      try {
        await refresh();
      } catch {
        setError("A conciliação foi concluída, mas a lista não pôde ser atualizada. Atualize a tela para conferir o estado.");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível conciliar."); }
    finally { setBusy(false); }
  }

  async function changeStatus(entry: Entry, action: "ignore" | "unmatch") {
    setBusy(true); setError("");
    try {
      await request<Entry>(`/reconciliation/entries/${entry.id}/${action}`, { method: "POST" });
      setMessage(action === "ignore" ? "Lançamento marcado como ignorado." : "Conciliação desfeita.");
      try {
        await refresh();
      } catch {
        setError("A alteração foi salva, mas a lista não pôde ser atualizada. Atualize a tela para conferir o estado.");
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível atualizar o lançamento."); }
    finally { setBusy(false); }
  }

  const summary = summaries.find(item => item.account_id === accountId);

  return <div className="reconciliation-workspace">
    <div className="section-heading"><div><span className="eyebrow">CONFERÊNCIA DE EXTRATOS</span><h2>Conciliação bancária</h2><p>Compare o extrato do banco com o que já foi registrado no SFI, sem criar despesas duplicadas.</p></div></div>
    <section className="list-panel pdf-import-panel" aria-labelledby="pdf-import-title">
      <div className="section-heading"><div><span className="eyebrow">IMPORTAÇÃO ASSISTIDA</span><h3 id="pdf-import-title">Extrato bancário em PDF</h3><p className="muted">O SFI extrai o texto em um ambiente isolado. Você revisa o resultado; nenhum lançamento ou saldo é alterado automaticamente.</p></div><span className="reconciliation-status">{pdfImportEnabled ? "Disponível no ambiente" : "Em preparação"}</span></div>
      {!pdfImportEnabled ? <p className="pdf-import-disabled">A importação PDF será habilitada após a homologação do armazenamento privado, worker e sandbox neste ambiente.</p> : <>
        <div className="quick-actions pdf-import-actions">
          <label className="filter-field">Arquivo PDF
            <input
              ref={pdfFileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              disabled={pdfBusy}
              onChange={event => {
                const selectedFile = event.target.files?.[0] ?? null;
                setPdfFile(selectedFile);
                setPdfIdempotencyKey(selectedFile ? crypto.randomUUID() : "");
                setPdfError("");
                setPdfMessage("");
              }}
            />
          </label>
          <button className="primary-button" disabled={!pdfFile || pdfBusy} onClick={() => void submitPdf()}>
            {pdfBusy ? "Enviando…" : "Enviar PDF"}
          </button>
          {pdfJob && <button className="secondary-button" disabled={pdfBusy} onClick={() => void refreshPdfJob()}>Atualizar processamento</button>}
        </div>
        {pdfFile && <p className="reconciliation-file-selection" role="status"><strong>Selecionado:</strong> {pdfFile.name} <span>{(pdfFile.size / 1024).toLocaleString("pt-BR",{maximumFractionDigits:1})} KiB</span></p>}
        {pdfJobs.length > 0 && <label className="filter-field pdf-job-picker">Processamentos anteriores
          <select value={pdfJob?.id ?? ""} disabled={pdfBusy} onChange={event => {
            const jobId = event.target.value;
            if (jobId) void loadPdfJob(jobId).catch(loadError => setPdfError(loadError instanceof Error ? loadError.message : "Não foi possível carregar a tarefa."));
          }}>
            {pdfJobs.map(job => <option key={job.id} value={job.id}>{dateLabel(job.created_at)} · {job.status} · {job.id.slice(0,8)}</option>)}
          </select>
        </label>}
        {pdfJob && <div className="pdf-job-status" role="status">
          <strong>Processamento: {pdfJob.status === "queued" ? "Na fila" : pdfJob.status === "processing" ? "Em andamento" : pdfJob.status === "succeeded" ? "Extração concluída" : pdfJob.status === "failed" ? "Falhou" : "Cancelado"}</strong>
          <span>Tentativa {pdfJob.attempts} de {pdfJob.max_attempts}</span>
          {pdfJob.status === "failed" && <small>Código: {pdfJob.last_error_code ?? "não informado"}</small>}
        </div>}
        {pdfResult && <div className="pdf-review-panel">
          <div className="pdf-review-heading"><div><strong>Texto extraído</strong><small>{pdfResult.page_count} página(s) · {pdfResult.char_count.toLocaleString("pt-BR")} caracteres · {pdfResult.parser_version}</small></div><span className="reconciliation-status">{pdfResult.status === "pending_review" ? "Aguardando revisão" : pdfResult.status === "accepted" ? "Revisão aceita" : "Rejeitado"}</span></div>
          <pre className="pdf-extracted-text">{pdfResult.extracted_text || "O PDF não apresentou texto extraível."}</pre>
          {pdfResult.status === "pending_review" && <div className="quick-actions pdf-review-actions">
            <button className="primary-button" disabled={pdfBusy} onClick={() => void reviewPdf("accepted")}>Aceitar revisão</button>
            <button className="secondary-button" disabled={pdfBusy} onClick={() => void reviewPdf("rejected")}>Rejeitar resultado</button>
          </div>}

          <p className="pdf-review-disclaimer">Aceitar a revisão confirma que você conferiu o texto. As linhas selecionadas serão adicionadas à conciliação como itens não conciliados; nenhuma transação ou saldo será criado ou alterado.</p>
          {pdfResult.status === "accepted" && <div className="pdf-candidate-import">
            <div className="pdf-candidate-heading">
              <div><strong>Linhas reconhecidas</strong><small>{pdfCandidates.length} candidata(s) identificada(s) com data, descrição, valor e direção explícita.</small></div>
              {pdfCandidates.length > 0 && <button className="secondary-button" disabled={pdfBusy} onClick={() => setSelectedPdfCandidateIds(current => current.length === pdfCandidates.length ? [] : pdfCandidates.map(item => item.candidate_id))}>{selectedPdfCandidateIds.length === pdfCandidates.length ? "Limpar seleção" : "Selecionar todas"}</button>}
            </div>
            {pdfCandidates.length === 0 ? <p className="pdf-import-disabled">Nenhuma linha compatível foi identificada. O SFI só reconhece valores com sinal (+/−) ou sufixo D/C; linhas ambíguas permanecem fora da importação. Você pode usar CSV/OFX para esse extrato.</p> : <>
              {eligibleAccounts.length === 0 ? <p className="pdf-import-disabled">Cadastre uma conta bancária ou de dinheiro antes de enviar linhas à conciliação.</p> : <label className="filter-field pdf-job-picker">Conta de destino
                <select value={pdfImportAccountId} disabled={pdfBusy} onChange={event => setPdfImportAccountId(event.target.value)}>
                  <option value="">Selecione uma conta</option>
                  {eligibleAccounts.map(account => <option key={account.id} value={account.id}>{account.name}</option>)}
                </select>
              </label>}
              <p className="pdf-review-disclaimer">Confirme que o extrato pertence à conta e à moeda selecionadas. O parser não infere nem converte moedas.</p>
              <div className="pdf-candidate-list">
                {pdfCandidates.map(candidate => <label className="pdf-candidate-row" key={candidate.candidate_id}>
                  <input type="checkbox" checked={selectedPdfCandidateIds.includes(candidate.candidate_id)} disabled={pdfBusy} onChange={event => setSelectedPdfCandidateIds(current => event.target.checked ? [...current, candidate.candidate_id] : current.filter(id => id !== candidate.candidate_id))} />
                  <span><strong>{candidate.description}</strong><small>{dateLabel(candidate.occurred_at)} · Linha {candidate.line_number} · {candidate.transaction_type === "expense" ? "Despesa" : "Receita"}</small></span>
                  <strong>{Number(candidate.amount).toLocaleString("pt-BR",{minimumFractionDigits:2,maximumFractionDigits:2})}</strong>
                </label>)}
              </div>
              <div className="pdf-candidate-footer">
                <span>{selectedPdfCandidateIds.length} de {pdfCandidates.length} selecionada(s)</span>
                <button className="primary-button" disabled={pdfBusy || !pdfImportAccountId || !selectedPdfCandidateIds.length} onClick={() => void importPdfCandidates()}>Enviar selecionadas à conciliação</button>
              </div>
            </>}
            {pdfImportSummary && <p className="pdf-review-disclaimer">Importação {pdfImportSummary.import_id.slice(0,8)} · {pdfImportSummary.rows_processed} linha(s) processada(s) · {pdfImportSummary.created} criada(s) · {pdfImportSummary.skipped} ignorada(s).</p>}
          </div>}
        </div>}
      </>}
      {pdfMessage && <p className="success-message" role="status">{pdfMessage}</p>}
      {pdfError && <p className="form-error" role="alert">{pdfError}</p>}
    </section>
    {eligibleAccounts.length === 0 ? <section className="empty-panel"><h2>Cadastre uma conta bancária primeiro.</h2><p>A conciliação de extratos está disponível para contas correntes, poupanças e dinheiro. Cartões são conferidos na área de faturas.</p></section> : <>
      <section className="list-panel reconciliation-import">
        <div className="section-heading"><div><span className="eyebrow">1 · IMPORTAR</span><h3>Adicionar extrato CSV, OFX ou XLSX</h3><p className="muted">Até 5.000 linhas e 2 MiB. Colunas obrigatórias: date, description, amount. Valor positivo representa entrada; negativo representa saída.</p></div></div>
        <div className="quick-actions">
          <label className="filter-field">Conta<select value={accountId} disabled={busy} onChange={e => setAccountId(e.target.value)}>{eligibleAccounts.map(account => <option key={account.id} value={account.id}>{account.name} · {account.currency}</option>)}</select></label>
          <label className="filter-field">Arquivo CSV/OFX/XLSX<input ref={fileInputRef} disabled={busy} aria-label="Selecionar extrato CSV, OFX ou XLSX" type="file" accept=".csv,text/csv,.ofx,application/x-ofx,.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={e => { setFile(e.target.files?.[0] ?? null); setError(""); setMessage(""); }}/></label>
          <button className="primary-button" disabled={!file || busy} onClick={() => void importFile()}>{busy ? "Processando…" : "Importar extrato"}</button>
        </div>
        {file && <p className="reconciliation-file-selection" role="status"><strong>Arquivo selecionado:</strong> {file.name} <span>{(file.size / 1024).toLocaleString("pt-BR",{maximumFractionDigits:1})} KiB</span>{file.size > 2 * 1024 * 1024 && <em>Acima do limite de 2 MiB.</em>}</p>}
        <p className="muted">Datas podem ser YYYY-MM-DD ou data/hora ISO 8601. CSV UTF-8 com separador vírgula ou ponto e vírgula; OFX/XLSX até 2 MiB. XLSX usa a primeira aba e colunas date, description, amount e external_id opcional. O mesmo arquivo não é importado duas vezes.</p>
      </section>
      {summary && <><div className="reconciliation-summary">
        <article><span>Extrato</span><strong>{summary.total_entries}</strong></article>
        <article><span>Conciliados</span><strong>{summary.matched}</strong></article>
        <article><span>Pendentes</span><strong>{summary.unmatched}</strong></article>
        <article><span>Ignorados</span><strong>{summary.ignored}</strong></article>
        <article><span>Entradas pendentes</span><strong>{money(summary.unmatched_income, eligibleAccounts.find(a => a.id === accountId)?.currency ?? "BRL")}</strong></article>
        <article><span>Saídas pendentes</span><strong>{money(summary.unmatched_expense, eligibleAccounts.find(a => a.id === accountId)?.currency ?? "BRL")}</strong></article>
      </div><section className="reconciliation-progress" aria-label="Progresso da conciliação"><div><strong>Progresso da conferência</strong><span>{summary.total_entries > summary.ignored ? Math.round((summary.matched / (summary.total_entries - summary.ignored)) * 100) : 0}% conciliado</span></div><div className="reconciliation-progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={Math.max(1,summary.total_entries - summary.ignored)} aria-valuenow={Math.min(summary.matched,Math.max(0,summary.total_entries - summary.ignored))} aria-label="Lançamentos conciliados, excluindo ignorados"><span style={{width:(summary.total_entries > summary.ignored ? Math.min(100,summary.matched / (summary.total_entries - summary.ignored) * 100) : 0)+"%"}}/></div><small>{summary.matched} de {Math.max(0,summary.total_entries - summary.ignored)} lançamentos conciliáveis; {summary.ignored} ignorados excluídos do progresso.</small></section></>}
      <div className="reconciliation-list-heading"><div><span className="eyebrow">2 · REVISAR</span><h3>Lançamentos do extrato</h3></div><div className="quick-actions"><button className={filter === "unmatched" ? "primary-button" : "secondary-button"} onClick={() => setFilter("unmatched")}>Pendentes</button><button className={filter === "matched" ? "primary-button" : "secondary-button"} onClick={() => setFilter("matched")}>Conciliados</button><button className={filter === "ignored" ? "primary-button" : "secondary-button"} onClick={() => setFilter("ignored")}>Ignorados</button></div></div>
      {entriesLoading ? <section className="empty-panel reconciliation-loading" role="status"><h2>Carregando lançamentos…</h2><p>Atualizando os registros da conta e do filtro selecionados.</p></section> : entries.length === 0 ? <section className="empty-panel"><h2>Nenhum lançamento nesta lista.</h2><p>Importe um extrato CSV/OFX/XLSX ou escolha outro filtro.</p></section> : <section className="list-panel">
        {entries.map(entry => <article className="reconciliation-entry" key={entry.id}>
          <div className="reconciliation-entry-main"><strong>{entry.description}</strong><small>{dateLabel(entry.occurred_at)} · {entry.transaction_type === "income" ? "Entrada" : "Saída"}</small></div>
          <strong className={entry.transaction_type === "income" ? "amount positive" : "amount"}>{money(entry.amount, eligibleAccounts.find(a => a.id === accountId)?.currency ?? "BRL")}</strong>
          <span className={`reconciliation-status ${entry.status}`}>{entry.status === "matched" ? "Conciliado" : entry.status === "ignored" ? "Ignorado" : "Pendente"}</span>
          {entry.status === "unmatched" ? <div className="reconciliation-entry-actions">
            <button className="secondary-button" disabled={busy || Boolean(candidateLoading[entry.id])} onClick={() => void loadCandidates(entry)}>Buscar correspondências</button>
            {candidateLoading[entry.id] ? <p className="candidate-loading" role="status">Procurando lançamentos compatíveis…</p> : candidates[entry.id] !== undefined ? <div className="reconciliation-candidate-review"><p className="candidate-criteria">Sugestões com mesma conta, valor e tipo, em uma janela de até 3 dias. Confira a descrição e a data antes de confirmar.</p>{candidateErrors[entry.id] ? <p className="form-error" role="alert">{candidateErrors[entry.id]}</p> : candidates[entry.id].length ? <><label className="candidate-select-label">Movimentação correspondente<select aria-label="Movimentação correspondente" value={selected[entry.id] ?? ""} onChange={e => setSelected(current => ({ ...current, [entry.id]: e.target.value }))}><option value="">Selecione uma movimentação</option>{candidates[entry.id].map(candidate => <option key={candidate.id} value={candidate.id}>{candidate.description} · {dateLabel(candidate.occurred_at)} · {money(candidate.amount, eligibleAccounts.find(a => a.id === accountId)?.currency ?? "BRL")} · {candidateDateDifference(entry,candidate)} dia(s) de diferença</option>)}</select></label><button className="primary-button" disabled={!selected[entry.id] || busy} onClick={() => void match(entry)}>Confirmar conciliação</button></> : <p className="candidate-empty">Nenhuma sugestão automática encontrada. Confira a movimentação manualmente ou mantenha o item pendente.</p>}</div> : null}
            <button className="text-action" disabled={busy} onClick={() => void changeStatus(entry, "ignore")}>Ignorar</button>
          </div> : entry.status === "matched" ? <button className="text-action" disabled={busy} onClick={() => void changeStatus(entry, "unmatch")}>Desfazer conciliação</button> : null}
        </article>)}
      </section>}
    </>}
    {message && <p className="success-message" role="status">{message}</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
  </div>;
}
