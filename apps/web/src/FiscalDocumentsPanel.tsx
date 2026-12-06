import { useCallback, useEffect, useState } from "react";
import { dateLabel, money, request } from "./api";
import { FiscalReturnItemReview } from "./FiscalReturnItemReview";

type Account = { id: string; name: string; account_type: string; currency: string };
type Category = { id: string; name: string; category_type: string };
type PantryProduct = { id: string; name: string; base_unit: "un" | "kg" | "g" | "l" | "ml" };
type CatalogVariant = { id: string; variant_name: string };
type CatalogProduct = { id: string; name: string; variants: CatalogVariant[] };
type FiscalItem = {
  id: string; line_number: number; product_code: string | null; description: string;
  ncm: string | null; cfop: string | null; unit: string | null;
  quantity: string; unit_price: string; total_amount: string; stock_imported: boolean;
  stock_consumed: boolean; price_recorded: boolean;
};
type FiscalReturnCandidate = {
  original_document_item_id: string; line_number: number; description: string;
  product_id: string; product_name: string; base_unit: PantryProduct["base_unit"];
  original_quantity: string; already_returned: string; remaining_quantity: string;
};
type FiscalReturnReview = {
  id: string; return_document_item_id: string; original_document_item_id: string;
  product_id: string; target_lot_id: string | null;
  decision: "quarantined" | "restocked" | "discarded"; quantity: string;
  input_quantity: string; input_unit: PantryProduct["base_unit"]; review_note: string | null;
  received_at: string; reviewed_at: string; resolved_at: string | null;
};
type FiscalDocument = {
  id: string; access_key: string; document_model: string; authorization_status: string | null;
  purpose_code: string | null; referenced_access_key: string | null;
  file_name: string; issuer_name: string; issuer_tax_id: string | null;
  recipient_name: string | null; recipient_tax_id: string | null;
  document_number: string; series: string | null; issue_at: string;
  total_amount: string; currency: string;
  status: "pending_review" | "confirmed" | "rejected";
  transaction_id: string | null; transaction_type: string | null;
  review_note: string | null; confirmed_at: string | null; created_at: string;
  updated_at: string; items?: FiscalItem[];
};

export function FiscalDocumentsPanel({
  accounts, categories, onRefresh,
}: {
  accounts: Account[];
  categories: Category[];
  onRefresh?: () => Promise<void>;
}) {
  const eligibleAccounts = accounts.filter(item => item.account_type !== "credit" && item.currency === "BRL");
  const [documents, setDocuments] = useState<FiscalDocument[]>([]);
  const [pantryProducts, setPantryProducts] = useState<PantryProduct[]>([]);
  const [catalogProducts, setCatalogProducts] = useState<CatalogProduct[]>([]);
  const [priceProductByItem, setPriceProductByItem] = useState<Record<string, string>>({});
  const [priceVariantByItem, setPriceVariantByItem] = useState<Record<string, string>>({});
  const [stockProductByItem, setStockProductByItem] = useState<Record<string, string>>({});
  const [stockUnitByItem, setStockUnitByItem] = useState<Record<string, PantryProduct["base_unit"] | "">>({});
  const [stockExpiryByItem, setStockExpiryByItem] = useState<Record<string, string>>({});
  const [returnCandidatesByItem, setReturnCandidatesByItem] = useState<Record<string, FiscalReturnCandidate[]>>({});
  const [returnReviews, setReturnReviews] = useState<FiscalReturnReview[]>([]);
  const [selected, setSelected] = useState<FiscalDocument | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [accountId, setAccountId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [transactionType, setTransactionType] = useState<"expense" | "income">("expense");
  const [rejectReason, setRejectReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    const [rows, products, catalog, reviews] = await Promise.all([
      request<FiscalDocument[]>("/fiscal-documents?status=all&limit=100"),
      request<PantryProduct[]>("/pantry/products"),
      request<CatalogProduct[]>("/catalog/products?limit=100"),
      request<FiscalReturnReview[]>("/pantry/fiscal-returns"),
    ]);
    setDocuments(rows);
    setPantryProducts(products);
    setCatalogProducts(catalog);
    setReturnReviews(reviews);
  }, []);

  async function loadReturnCandidates(document: FiscalDocument) {
    if (document.purpose_code !== "4") {
      setReturnCandidatesByItem({});
      return;
    }
    const rows = await Promise.all((document.items ?? []).map(async item => {
      const candidates = await request<FiscalReturnCandidate[]>(
        "/pantry/fiscal-return-items/" + item.id + "/candidates",
      );
      return [item.id, candidates] as const;
    }));
    setReturnCandidatesByItem(Object.fromEntries(rows));
  }

  useEffect(() => {
    void refresh().catch(e => setError(e instanceof Error ? e.message : "Falha ao carregar notas fiscais."));
  }, [refresh]);

  useEffect(() => {
    if (!accountId && eligibleAccounts.length) setAccountId(eligibleAccounts[0].id);
  }, [accountId, eligibleAccounts]);

  async function upload() {
    if (!file) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const xml = await file.text();
      const result = await request<FiscalDocument>(
        `/fiscal-documents/nfe?file_name=${encodeURIComponent(file.name)}`,
        { method: "POST", headers: { "Content-Type": "application/xml; charset=utf-8" }, body: xml },
      );
      setSelected(result);
      await loadReturnCandidates(result);
      setFile(null);
      setMessage(result.purpose_code === "4"
        ? "Devolução fiscal identificada e vinculada à chave original. Aguarda o fluxo específico de revisão."
        : result.status === "pending_review"
          ? "NF-e importada para revisão. Nenhuma movimentação foi criada."
          : "Esta NF-e já estava importada.");
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível importar o XML."); }
    finally { setBusy(false); }
  }

  async function openDocument(id: string) {
    setError("");
    try {
      const detail = await request<FiscalDocument>(`/fiscal-documents/${id}`);
      setSelected(detail);
      await loadReturnCandidates(detail);
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível abrir a NF-e."); }
  }

  async function confirm() {
    if (!selected || !accountId) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const detail = await request<FiscalDocument>(`/fiscal-documents/${selected.id}/confirm`, {
        method: "POST",
        body: JSON.stringify({
          account_id: accountId,
          transaction_type: transactionType,
          category_id: categoryId || null,
        }),
      });
      setSelected(detail);
      setMessage("NF-e confirmada e movimentação criada uma única vez.");
      await refresh();
      await onRefresh?.();
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível confirmar a NF-e."); }
    finally { setBusy(false); }
  }


  const compatibleUnits = (baseUnit: PantryProduct["base_unit"]): PantryProduct["base_unit"][] => {
    if (baseUnit === "kg") return ["kg", "g"];
    if (baseUnit === "g") return ["g", "kg"];
    if (baseUnit === "l") return ["l", "ml"];
    if (baseUnit === "ml") return ["ml", "l"];
    return ["un"];
  };

  const fiscalUnit = (value: string | null): PantryProduct["base_unit"] | null => {
    const normalized = value?.trim().toUpperCase();
    const units: Record<string, PantryProduct["base_unit"]> = {
      UN: "un", UND: "un", UNID: "un", PC: "un", "PÇ": "un",
      KG: "kg", KGS: "kg", G: "g", GR: "g", L: "l", LT: "l", ML: "ml", MLT: "ml",
    };
    return normalized ? units[normalized] ?? null : null;
  };

  async function importItem(item: FiscalItem) {
    if (!selected || selected.status !== "confirmed" || selected.transaction_type !== "expense") return;
    const productId = stockProductByItem[item.id];
    const product = pantryProducts.find(row => row.id === productId);
    if (!product) {
      setError("Associe manualmente este item a um produto da Despensa antes de importar.");
      return;
    }
    const mappedUnit = fiscalUnit(item.unit);
    const allowedUnits = compatibleUnits(product.base_unit);
    if (mappedUnit && !allowedUnits.includes(mappedUnit)) {
      setError("A unidade fiscal não é compatível com a unidade-base do produto. Escolha outro produto.");
      return;
    }
    const unit = stockUnitByItem[item.id] || (mappedUnit && allowedUnits.includes(mappedUnit) ? mappedUnit : "");
    if (!unit || !allowedUnits.includes(unit)) {
      setError("Selecione manualmente uma unidade compatível para este item.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      await request("/pantry/fiscal-items/" + item.id + "/receive", {
        method: "POST",
        body: JSON.stringify({
          product_id: product.id,
          unit,
          expires_on: stockExpiryByItem[item.id] || null,
          lot_code: "NF-" + selected.document_number + "-" + item.line_number,
          occurred_at: selected.issue_at,
        }),
      });
      setMessage(item.description + " adicionado à Despensa.");
      await openDocument(selected.id);
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível adicionar o item ao estoque."); }
    finally { setBusy(false); }
  }




  async function consumeItem(item: FiscalItem) {
    if (!selected || selected.status !== "confirmed" || selected.transaction_type !== "income") return;
    const productId = stockProductByItem[item.id];
    const product = pantryProducts.find(row => row.id === productId);
    if (!product) {
      setError("Associe manualmente este item a um produto da Despensa antes de dar baixa.");
      return;
    }
    const mappedUnit = fiscalUnit(item.unit);
    const allowedUnits = compatibleUnits(product.base_unit);
    if (mappedUnit && !allowedUnits.includes(mappedUnit)) {
      setError("A unidade fiscal não é compatível com a unidade-base do produto. Escolha outro produto.");
      return;
    }
    const unit = stockUnitByItem[item.id] || (mappedUnit && allowedUnits.includes(mappedUnit) ? mappedUnit : "");
    if (!unit || !allowedUnits.includes(unit)) {
      setError("Selecione manualmente uma unidade compatível para este item.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      await request("/pantry/fiscal-items/" + item.id + "/consume", {
        method: "POST",
        body: JSON.stringify({
          product_id: product.id,
          unit,
          occurred_at: selected.issue_at,
        }),
      });
      setMessage(item.description + " baixado da Despensa pela saída fiscal.");
      await openDocument(selected.id);
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível dar baixa no estoque."); }
    finally { setBusy(false); }
  }

  async function mapPrice(item: FiscalItem) {
    if (!selected || selected.status !== "confirmed" || selected.transaction_type !== "expense") return;
    const productId = priceProductByItem[item.id];
    const variantId = priceVariantByItem[item.id];
    if (!productId || !variantId) {
      setError("Selecione explicitamente o produto e a apresentação do catálogo.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      await request(
        `/fiscal-documents/${selected.id}/items/${item.id}/catalog-price`,
        {
          method: "POST",
          body: JSON.stringify({ product_id: productId, variant_id: variantId }),
        },
      );
      setMessage(item.description + " registrado no histórico de preços.");
      await openDocument(selected.id);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Não foi possível registrar o preço fiscal.");
    } finally { setBusy(false); }
  }

  async function reject() {
    if (!selected || !rejectReason.trim()) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const detail = await request<FiscalDocument>(`/fiscal-documents/${selected.id}/reject`, {
        method: "POST", body: JSON.stringify({ reason: rejectReason.trim() }),
      });
      setSelected(detail);
      setMessage("Documento rejeitado; nenhuma movimentação foi criada.");
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Não foi possível rejeitar a NF-e."); }
    finally { setBusy(false); }
  }

  const typeCategories = categories.filter(item => item.category_type === transactionType);
  const statusLabel = (status: FiscalDocument["status"]) =>
    status === "confirmed" ? "Confirmada" : status === "rejected" ? "Rejeitada" : "Aguardando revisão";

  return <section className="fiscal-documents-panel">
    <div className="section-heading">
      <div><span className="eyebrow">DOCUMENTOS FISCAIS</span><h3>Notas fiscais eletrônicas</h3><p className="muted">Importe XML de NF-e/NFC-e, revise os itens e só então transforme o documento em movimentação.</p></div>
    </div>
    <div className="list-panel fiscal-upload">
      <label className="filter-field">Arquivo XML da NF-e<input type="file" accept=".xml,application/xml,text/xml" onChange={e => setFile(e.target.files?.[0] ?? null)}/></label>
      <button className="primary-button" disabled={!file || busy} onClick={() => void upload()}>{busy ? "Processando…" : "Importar XML"}</button>
      <small className="muted">Até 2 MiB · NF-e modelo 55 ou NFC-e modelo 65 · XML UTF-8</small>
    </div>
    <div className="fiscal-documents-grid">
      <section className="list-panel fiscal-document-list" aria-label="Notas fiscais importadas">
        {documents.length === 0 ? <div className="empty-list"><h3>Nenhuma nota fiscal importada</h3><p>Os documentos enviados ficam aguardando sua revisão.</p></div> : documents.map(document => <button
          key={document.id}
          className={selected?.id === document.id ? "fiscal-document-option active" : "fiscal-document-option"}
          onClick={() => void openDocument(document.id)}
        >
          <span><strong>{document.issuer_name}</strong><small>NF {document.document_number} · {dateLabel(document.issue_at)}</small></span>
          <span className={`fiscal-document-status ${document.status}`}>{statusLabel(document.status)}</span>
          <b>{money(document.total_amount, document.currency)}</b>
        </button>)}
      </section>
      <section className="list-panel fiscal-document-detail">
        {!selected ? <div className="empty-list"><h3>Selecione uma nota fiscal</h3><p>Confira emitente, valor e produtos antes de confirmar.</p></div> : <>
          <div className="fiscal-document-heading">
            <div><span className="eyebrow">NF-e {selected.document_model}</span><h3>{selected.issuer_name}</h3><small>{selected.document_number}{selected.series ? ` · Série ${selected.series}` : ""} · {dateLabel(selected.issue_at)}</small></div>
            <strong>{money(selected.total_amount, selected.currency)}</strong>
          </div>
          <div className="fiscal-document-metadata">
            <span>Chave: {selected.access_key}</span>
            <span>Emitente: {selected.issuer_tax_id ?? "Não informado"}</span>
            <span>Destinatário: {selected.recipient_name ?? "Não informado"}</span>
            <span>Protocolo: {selected.authorization_status ?? "Não incluído no XML"}</span>
            <span>Status: {statusLabel(selected.status)}</span>
            <span>Finalidade: {selected.purpose_code === "4" ? "Devolução" : selected.purpose_code === "1" ? "Normal" : selected.purpose_code === "2" ? "Complementar" : selected.purpose_code === "3" ? "Ajuste" : "Não informada"}</span>
            {selected.referenced_access_key && <span>Documento original: {selected.referenced_access_key}</span>}
          </div>
          <h4>Itens identificados</h4>
          <div className="fiscal-item-list">{(selected.items ?? []).map(item => {
            const selectedProduct = pantryProducts.find(row => row.id === stockProductByItem[item.id]);
            const options = selectedProduct ? compatibleUnits(selectedProduct.base_unit) : [];
            const mappedUnit = fiscalUnit(item.unit);
            const unitCompatible = !mappedUnit || options.includes(mappedUnit);
            const selectedUnit = stockUnitByItem[item.id] || (mappedUnit && unitCompatible ? mappedUnit : "");
            return <article key={item.id}>
              <div><strong>{item.description}</strong><small>{item.product_code ?? "Sem código"}{item.ncm ? ` · NCM ${item.ncm}` : ""} · {item.quantity} {item.unit ?? ""}</small></div>
              <strong>{money(item.total_amount, selected.currency)}</strong>
              {selected.status === "confirmed" && selected.transaction_type === "expense" && (item.stock_imported
                ? <span className="fiscal-stock-imported">Adicionado à Despensa</span>
                : pantryProducts.length === 0
                  ? <small className="muted">Cadastre um produto na Despensa para importar este item.</small>
                  : <div className="fiscal-stock-form">
                      <select aria-label={"Produto de estoque para " + item.description} value={selectedProduct?.id || ""} onChange={e => {
                        const product = pantryProducts.find(row => row.id === e.target.value);
                        setStockProductByItem(v => ({...v,[item.id]:e.target.value}));
                        const unit = fiscalUnit(item.unit);
                        setStockUnitByItem(v => ({...v,[item.id]:product && unit && compatibleUnits(product.base_unit).includes(unit) ? unit : ""}));
                      }}>
                        <option value="">Selecione um produto</option>
                        {pantryProducts.map(product=><option key={product.id} value={product.id}>{product.name} · {product.base_unit}</option>)}
                      </select>
                      <select aria-label={"Unidade para " + item.description} value={selectedUnit} onChange={e=>setStockUnitByItem(v=>({...v,[item.id]:e.target.value as PantryProduct["base_unit"]}))} disabled={!selectedProduct || !unitCompatible}>
                        <option value="">Selecione a unidade</option>
                        {options.map(unit=><option key={unit} value={unit}>{unit}</option>)}
                      </select>
                      {selectedProduct && !unitCompatible && <small role="alert" className="form-error">Unidade fiscal {mappedUnit} incompatível com {selectedProduct.base_unit}. Escolha outro produto.</small>}
                      <input aria-label={"Validade para " + item.description} type="date" value={stockExpiryByItem[item.id]||""} onChange={e=>setStockExpiryByItem(v=>({...v,[item.id]:e.target.value}))}/>
                      <button className="secondary-button" disabled={busy || !selectedProduct || !selectedUnit || !unitCompatible} onClick={()=>void importItem(item)}>Adicionar ao estoque</button>
                    </div>
              )}

              {selected.status === "confirmed" && selected.transaction_type === "income" && (item.stock_consumed
                ? <span className="fiscal-stock-imported">Saída registrada na Despensa</span>
                : pantryProducts.length === 0
                  ? <small className="muted">Cadastre um produto na Despensa para registrar a saída fiscal.</small>
                  : <div className="fiscal-stock-form">
                      <select aria-label={"Produto de estoque para saída de " + item.description} value={selectedProduct?.id || ""} onChange={e => {
                        const product = pantryProducts.find(row => row.id === e.target.value);
                        setStockProductByItem(v => ({...v,[item.id]:e.target.value}));
                        const unit = fiscalUnit(item.unit);
                        setStockUnitByItem(v => ({...v,[item.id]:product && unit && compatibleUnits(product.base_unit).includes(unit) ? unit : ""}));
                      }}>
                        <option value="">Selecione um produto da Despensa</option>
                        {pantryProducts.map(product=><option key={product.id} value={product.id}>{product.name} · {product.base_unit}</option>)}
                      </select>
                      <select aria-label={"Unidade da saída para " + item.description} value={selectedUnit} onChange={e=>setStockUnitByItem(v=>({...v,[item.id]:e.target.value as PantryProduct["base_unit"]}))} disabled={!selectedProduct || !unitCompatible}>
                        <option value="">Selecione a unidade</option>
                        {options.map(unit=><option key={unit} value={unit}>{unit}</option>)}
                      </select>
                      {selectedProduct && !unitCompatible && <small role="alert" className="form-error">Unidade fiscal {mappedUnit} incompatível com {selectedProduct.base_unit}. Escolha outro produto.</small>}
                      <button className="secondary-button" disabled={busy || !selectedProduct || !selectedUnit || !unitCompatible} onClick={()=>void consumeItem(item)}>Dar baixa no estoque</button>
                    </div>
              )}
              {selected.status === "confirmed" && selected.transaction_type === "expense" && (item.price_recorded
                ? <span className="fiscal-stock-imported">Preço registrado no histórico</span>
                : catalogProducts.length === 0
                  ? <small className="muted">Cadastre um produto e uma apresentação no Catálogo para registrar o preço.</small>
                  : <div className="fiscal-stock-form fiscal-price-form">
                      <select aria-label={"Produto do catálogo para " + item.description} value={priceProductByItem[item.id] || ""} onChange={e => {
                        setPriceProductByItem(v => ({...v, [item.id]: e.target.value}));
                        setPriceVariantByItem(v => ({...v, [item.id]: ""}));
                      }}>
                        <option value="">Selecione um produto do catálogo</option>
                        {catalogProducts.map(product => <option key={product.id} value={product.id}>{product.name}</option>)}
                      </select>
                      <select aria-label={"Apresentação do catálogo para " + item.description} value={priceVariantByItem[item.id] || ""} onChange={e => setPriceVariantByItem(v => ({...v, [item.id]: e.target.value}))}>
                        <option value="">Selecione a apresentação</option>
                        {catalogProducts.find(product => product.id === priceProductByItem[item.id])?.variants.map(variant => <option key={variant.id} value={variant.id}>{variant.variant_name}</option>)}
                      </select>
                      <button className="secondary-button" disabled={busy || !priceProductByItem[item.id] || !priceVariantByItem[item.id]} onClick={() => void mapPrice(item)}>Registrar preço no histórico</button>
                    </div>
              )}
              {selected.status === "pending_review" && selected.purpose_code === "4" && (
                <FiscalReturnItemReview
                  item={item}
                  candidates={returnCandidatesByItem[item.id] ?? []}
                  review={returnReviews.find(row => row.return_document_item_id === item.id)}
                  onRefresh={async () => {
                    await refresh();
                    await openDocument(selected.id);
                  }}
                />
              )}
            </article>;
          })}</div>
          {selected.status === "pending_review" && selected.purpose_code === "4" ? <p className="muted">Devolução fiscal identificada. A confirmação financeira comum permanece bloqueada. Revise cada item vinculando-o à saída original e decida entre quarentena, reintegração ou descarte.</p> : selected.status === "pending_review" ? <>
            <div className="fiscal-confirm-form">
              <label>Conta de pagamento<select value={accountId} onChange={e => setAccountId(e.target.value)}><option value="">Selecione</option>{eligibleAccounts.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <label>Tipo de movimentação<select value={transactionType} onChange={e => {setTransactionType(e.target.value as "expense" | "income");setCategoryId("");}}><option value="expense">Despesa</option><option value="income">Receita</option></select></label>
              <label>Categoria (opcional)<select value={categoryId} onChange={e => setCategoryId(e.target.value)}><option value="">Sem categoria</option>{typeCategories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <button className="primary-button" disabled={!accountId || busy} onClick={() => void confirm()}>Confirmar e criar movimentação</button>
            </div>
            <div className="fiscal-reject-form"><input value={rejectReason} onChange={e => setRejectReason(e.target.value)} placeholder="Motivo para rejeitar o documento"/><button className="secondary-button" disabled={!rejectReason.trim() || busy} onClick={() => void reject()}>Rejeitar</button></div>
          </> : selected.review_note ? <p className="muted">Motivo: {selected.review_note}</p> : selected.transaction_id ? <p className="success-message">Movimentação vinculada: {selected.transaction_id}</p> : null}
        </>}
      </section>
    </div>
    {message && <p className="success-message" role="status">{message}</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
  </section>;
}
