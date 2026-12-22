import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { money, request } from "./api";

type Account = { id: string; name: string; account_type: string; currency: string };
type Category = { id: string; name: string; category_type: string };
type CreditCard = { id: string; account_id: string; name: string; credit_limit: string; closing_day: number; due_day: number; timezone: string };
type Invoice = { id: string; credit_card_id: string; period_start: string; period_end: string; due_date: string; total_amount: string; paid_amount: string; outstanding_amount: string; credit_amount: string; status: "open"|"closed"|"partially_paid"|"paid"|"credited"|"overdue" };
type InvoiceLine = { id: string; purchase_id: string; installment_number: number; amount: string; reversed_amount: string; net_amount: string; description: string; purchased_at: string; category_id: string | null };
const dateText = (value: string) => new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", year: "numeric" }).format(new Date(value));

export function CreditCardsPanel({ accounts, categories, onRefresh }: { accounts: Account[]; categories: Category[]; onRefresh: () => Promise<void> }) {
  const [cards,setCards]=useState<CreditCard[]>([]);
  const [selectedId,setSelectedId]=useState("");
  const [invoices,setInvoices]=useState<Invoice[]>([]);
  const [invoiceLoading,setInvoiceLoading]=useState(false);
  const [expandedInvoiceId,setExpandedInvoiceId]=useState("");
  const [invoiceLines,setInvoiceLines]=useState<Record<string,InvoiceLine[]>>({});
  const [busy,setBusy]=useState(false);
  const [reversalBusyId,setReversalBusyId]=useState("");
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const [name,setName]=useState("");
  const [accountId,setAccountId]=useState("");
  const [limit,setLimit]=useState("");
  const [closingDay,setClosingDay]=useState("25");
  const [dueDay,setDueDay]=useState("5");
  const [purchaseDescription,setPurchaseDescription]=useState("");
  const [purchaseAmount,setPurchaseAmount]=useState("");
  const [installments,setInstallments]=useState("1");
  const [purchaseCategory,setPurchaseCategory]=useState("");
  const [purchaseDate,setPurchaseDate]=useState(()=>{
    const now=new Date();
    return [now.getFullYear(),String(now.getMonth()+1).padStart(2,"0"),String(now.getDate()).padStart(2,"0")].join("-");
  });
  const [paymentSources,setPaymentSources]=useState<Record<string,string>>({});
  const [paymentAmounts,setPaymentAmounts]=useState<Record<string,string>>({});
  const invoiceLoadSequence=useRef(0);
  const reversalIdempotencyKeys=useRef<Record<string,string>>({});
  const loadCards=useCallback(async()=>{
    const result=await request<CreditCard[]>("/credit-cards");
    setCards(result);
    setSelectedId(current=>result.some(card=>card.id===current)?current:(result[0]?.id??""));
  },[]);
  const loadInvoices=useCallback(async(cardId:string)=>{
    const sequence=++invoiceLoadSequence.current;
    if(!cardId){setInvoices([]);setInvoiceLoading(false);return;}
    setInvoices([]);
    setInvoiceLoading(true);
    try{
      const result=await request<Invoice[]>("/credit-cards/"+cardId+"/invoices");
      if(sequence===invoiceLoadSequence.current)setInvoices(result);
    }finally{
      if(sequence===invoiceLoadSequence.current)setInvoiceLoading(false);
    }
  },[]);
  useEffect(()=>{void loadCards().catch(e=>setError(e instanceof Error?e.message:"Não foi possível carregar os cartões."));},[loadCards]);
  useEffect(()=>{void loadInvoices(selectedId).catch(e=>setError(e instanceof Error?e.message:"Não foi possível carregar as faturas."));},[loadInvoices,selectedId]);

  async function toggleInvoiceDetails(invoiceId:string){
    if(expandedInvoiceId===invoiceId){setExpandedInvoiceId("");return;}
    setExpandedInvoiceId(invoiceId);
    if(invoiceLines[invoiceId])return;
    try{
      const lines=await request<InvoiceLine[]>("/credit-cards/"+selectedId+"/invoices/"+invoiceId+"/installments");
      setInvoiceLines(current=>({...current,[invoiceId]:lines}));
    }catch(e){setError(e instanceof Error?e.message:"Não foi possível carregar os itens da fatura.");}
  }
  async function createCard(event:FormEvent){
    event.preventDefault();setBusy(true);setError("");setMessage("");
    try{
      const created=await request<CreditCard>("/credit-cards",{method:"POST",body:JSON.stringify({
        account_id:accountId,name:name.trim(),credit_limit:limit.replace(",","."),
        closing_day:Number(closingDay),due_day:Number(dueDay),
        timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||"America/Sao_Paulo",
      })});
      setName("");setLimit("");setMessage("Cartão cadastrado.");setInvoices([]);setExpandedInvoiceId("");setInvoiceLoading(true);setSelectedId(created.id);
      try{await loadCards();setSelectedId(created.id);}
      catch{setError("O cartão foi cadastrado, mas a lista não pôde ser atualizada. Atualize a área de cartões.");}
    }catch(e){setError(e instanceof Error?e.message:"Não foi possível cadastrar o cartão.");}
    finally{setBusy(false);}
  }
  async function createPurchase(event:FormEvent){
    event.preventDefault();if(!selectedId)return;
    setBusy(true);setError("");setMessage("");
    try{
      await request("/credit-cards/"+selectedId+"/purchases",{method:"POST",body:JSON.stringify({
        description:purchaseDescription.trim(),amount:purchaseAmount.replace(",","."),
        installments_count:Number(installments),category_id:purchaseCategory||null,
        purchased_at:new Date(purchaseDate+"T12:00:00").toISOString(),
        idempotency_key:crypto.randomUUID(),
      })});
      setPurchaseDescription("");setPurchaseAmount("");setInstallments("1");
      setMessage("Compra registrada e distribuída nas faturas.");
      try{await loadInvoices(selectedId);await onRefresh();}
      catch{setError("A compra foi registrada, mas a atualização das faturas ou do saldo não terminou. Atualize os dados para conferir.");}
    }catch(e){setError(e instanceof Error?e.message:"Não foi possível registrar a compra.");}
    finally{setBusy(false);}
  }

  async function reversePurchase(item:InvoiceLine){
    if(!selectedId)return;
    const confirmed=window.confirm(
      "Estornar integralmente \""+item.description+"\"? O valor será creditado no cartão e os pagamentos bancários já feitos não serão desfeitos."
    );
    if(!confirmed)return;
    const idempotencyKey=reversalIdempotencyKeys.current[item.purchase_id]??crypto.randomUUID();
    reversalIdempotencyKeys.current[item.purchase_id]=idempotencyKey;
    setBusy(true);setReversalBusyId(item.purchase_id);setError("");setMessage("");
    try{
      await request(
        "/credit-cards/"+selectedId+"/purchases/"+item.purchase_id+"/reverse?idempotency_key="+encodeURIComponent(idempotencyKey),
        {method:"POST",body:JSON.stringify({reason:"Estorno solicitado pelo usuário"})}
      );
      delete reversalIdempotencyKeys.current[item.purchase_id];
      setMessage("Estorno registrado. O histórico original foi preservado e os créditos foram aplicados às faturas de origem.");
      setInvoiceLines({});
      try{await loadInvoices(selectedId);await onRefresh();}
      catch{setError("O estorno foi registrado, mas a atualização dos saldos não terminou. Atualize os dados para conferir.");}
    }catch(e){setError(e instanceof Error?e.message:"Não foi possível estornar a compra.");}
    finally{setBusy(false);setReversalBusyId("");}
  }
  async function payInvoice(event:FormEvent,invoice:Invoice){
    event.preventDefault();const source=paymentSources[invoice.id]||"";
    const amount=paymentAmounts[invoice.id]||invoice.outstanding_amount;
    if(!source){setError("Selecione a conta que fará o pagamento.");return;}
    setBusy(true);setError("");setMessage("");
    try{
      await request("/credit-cards/"+selectedId+"/invoices/"+invoice.id+"/payments",{method:"POST",body:JSON.stringify({
        source_account_id:source,amount:amount.replace(",","."),
        paid_at:new Date().toISOString(),idempotency_key:crypto.randomUUID(),
      })});
      setMessage("Pagamento registrado.");
      try{await loadInvoices(selectedId);await onRefresh();}
      catch{setError("O pagamento foi registrado, mas a atualização das faturas ou do saldo não terminou. Atualize os dados para conferir.");}
    }catch(e){setError(e instanceof Error?e.message:"Não foi possível pagar a fatura.");}
    finally{setBusy(false);}
  }
  const selected=cards.find(card=>card.id===selectedId);
  const selectedAccount=accounts.find(account=>account.id===selected?.account_id);
  const invoiceTotals=invoices.reduce((totals,invoice)=>({
    total:totals.total+(Number(invoice.total_amount)||0),
    paid:totals.paid+(Number(invoice.paid_amount)||0),
    outstanding:totals.outstanding+(Number(invoice.outstanding_amount)||0),
    credit:totals.credit+(Number(invoice.credit_amount)||0),
  }),{total:0,paid:0,outstanding:0,credit:0});
  const pendingInvoiceCount=invoices.filter(invoice=>Number(invoice.outstanding_amount)>0).length;
  const invoiceCurrency=selectedAccount?.currency||"BRL";
  const creditAccounts=accounts.filter(account=>account.account_type==="credit");
  const cashAccounts=accounts.filter(account=>account.account_type!=="credit");
  const statusLabel:Record<Invoice["status"],string>={open:"Em aberto",closed:"Fechada",partially_paid:"Parcialmente paga",paid:"Paga",credited:"Com crédito",overdue:"Atrasada"};

  return <section className="credit-cards-page">
    <div className="section-heading"><div><span className="eyebrow">CRÉDITO E PARCELAMENTOS</span><h2>Cartões e faturas</h2><p>Registre compras, acompanhe parcelas e pague suas faturas sem duplicar despesas.</p></div></div>
    {error&&<p className="form-error" role="alert">{error}</p>}
    {message&&<p className="success-message" role="status">{message}</p>}
    <div className="credit-card-layout">
      <article className="feature-card"><span className="eyebrow">NOVO CARTÃO</span><h3>Cadastrar cartão</h3>
        {creditAccounts.length===0?<p>Primeiro, cadastre uma conta do tipo “Cartão de crédito” no Perfil.</p>:
        <form className="credit-card-form" onSubmit={createCard}>
          <label>Conta de crédito<select required value={accountId} onChange={e=>setAccountId(e.target.value)}><option value="">Selecione</option>{creditAccounts.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
          <label>Nome do cartão<input required maxLength={80} value={name} onChange={e=>setName(e.target.value)} placeholder="Ex.: Cartão principal"/></label>
          <label>Limite total (R$)<input required inputMode="decimal" value={limit} onChange={e=>setLimit(e.target.value)} placeholder="0,00"/></label>
          <div className="credit-card-days"><label>Fecha dia<input type="number" min="1" max="31" required value={closingDay} onChange={e=>setClosingDay(e.target.value)}/></label><label>Vence dia<input type="number" min="1" max="31" required value={dueDay} onChange={e=>setDueDay(e.target.value)}/></label></div>
          <button className="primary-button" disabled={busy||!accountId}>Cadastrar cartão</button>
        </form>}
      </article>
      <article className="feature-card"><span className="eyebrow">SEUS CARTÕES</span><h3>Cartões cadastrados</h3>
        {cards.length===0?<p>Nenhum cartão cadastrado. Vincule uma conta de crédito para começar.</p>:
        <div className="credit-card-selector">{cards.map(card=><button type="button" key={card.id} className={selectedId===card.id?"credit-card-option selected":"credit-card-option"} onClick={()=>{setInvoices([]);setExpandedInvoiceId("");setError("");setInvoiceLoading(true);setSelectedId(card.id)}}><span>{card.name}</span><strong>{money(card.credit_limit)}</strong><small>Fecha dia {card.closing_day} · Vence dia {card.due_day}</small></button>)}</div>}
      </article>
    </div>
    {selected&&<>
      {!invoiceLoading&&<section className="credit-card-overview" aria-label="Resumo das faturas do cartão selecionado">
        <article><span className="eyebrow">LIMITE CADASTRADO</span><strong>{money(selected.credit_limit,invoiceCurrency)}</strong><small>Limite informado no cadastro do cartão</small></article>
        <article><span className="eyebrow">PENDENTE NAS FATURAS</span><strong>{money(invoiceTotals.outstanding,invoiceCurrency)}</strong><small>{pendingInvoiceCount} {pendingInvoiceCount===1?"fatura com valor pendente":"faturas com valor pendente"}</small></article>
        <article><span className="eyebrow">PAGO NAS FATURAS</span><strong>{money(invoiceTotals.paid,invoiceCurrency)}</strong><small>Pagamentos registrados nas faturas listadas</small></article>
        <article><span className="eyebrow">CRÉDITO NAS FATURAS</span><strong>{money(invoiceTotals.credit,invoiceCurrency)}</strong><small>Crédito excedente vinculado às faturas originais</small></article>
      </section>}
      <article className="feature-card credit-purchase-panel"><span className="eyebrow">NOVA MOVIMENTAÇÃO</span><h3>Registrar compra no {selected.name}</h3>
        <form className="credit-card-form credit-purchase-form" onSubmit={createPurchase}>
          <label>Descrição<input required maxLength={160} value={purchaseDescription} onChange={e=>setPurchaseDescription(e.target.value)} placeholder="Ex.: Notebook"/></label>
          <label>Valor total (R$)<input required inputMode="decimal" value={purchaseAmount} onChange={e=>setPurchaseAmount(e.target.value)} placeholder="0,00"/></label>
          <label>Parcelas<select value={installments} onChange={e=>setInstallments(e.target.value)}>{Array.from({length:48},(_,i)=><option key={i+1} value={i+1}>{i+1}x</option>)}</select></label>
          <label>Categoria<select value={purchaseCategory} onChange={e=>setPurchaseCategory(e.target.value)}><option value="">Sem categoria</option>{categories.filter(c=>c.category_type==="expense").map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>Data da compra<input type="date" required value={purchaseDate} onChange={e=>setPurchaseDate(e.target.value)}/></label>
          <button className="primary-button" disabled={busy}>Registrar compra</button>
        </form>
        <p className="field-hint">A compra entra como uma única despesa; as parcelas são distribuídas nas faturas. O pagamento da fatura é uma transferência, não uma nova despesa.</p>
      </article>
      <div className="section-heading"><div><span className="eyebrow">CICLOS DE COBRANÇA</span><h2>Faturas</h2></div></div>
      {invoiceLoading?<section className="empty-panel compact-empty" role="status"><p>Carregando faturas do cartão…</p></section>:invoices.length===0?<section className="empty-panel compact-empty"><p>Nenhuma fatura foi retornada para este cartão. Registre uma compra para iniciar o acompanhamento.</p></section>:
      <section className="invoice-grid">{invoices.map(invoice=><article className="invoice-card" key={invoice.id}>
        <div className="invoice-heading"><div><span className="eyebrow">VENCIMENTO</span><h3>{dateText(invoice.due_date)}</h3></div><span className={"invoice-status "+invoice.status}>{statusLabel[invoice.status]}</span></div>
        <p className="muted">Período: {dateText(invoice.period_start)} — {dateText(invoice.period_end)}</p>
        <button className="text-action invoice-details-toggle" type="button" onClick={()=>void toggleInvoiceDetails(invoice.id)}>{expandedInvoiceId===invoice.id?"Ocultar itens":"Ver itens da fatura"}</button>
        {expandedInvoiceId===invoice.id&&<div className="invoice-lines">{(invoiceLines[invoice.id]||[]).map(item=><div className="invoice-line" key={item.id}><span>{item.description}<small>{item.installment_number}ª parcela · {dateText(item.purchased_at)}</small><small>{Number(item.reversed_amount)>0?"Crédito aplicado: "+money(item.reversed_amount)+" · Líquido: "+money(item.net_amount):"Valor original: "+money(item.amount)}</small></span><div className="invoice-line-actions"><strong>{money(item.net_amount)}</strong><button className="text-action" type="button" disabled={busy||Number(item.reversed_amount)>0} onClick={()=>void reversePurchase(item)}>{reversalBusyId===item.purchase_id?"Estornando…":Number(item.reversed_amount)>0?"Estornada":"Estornar compra"}</button></div></div>)}</div>}
        <div className="invoice-totals"><div><span>Total líquido</span><strong>{money(invoice.total_amount)}</strong></div><div><span>Pago</span><strong>{money(invoice.paid_amount)}</strong></div><div><span>Pendente</span><strong>{money(invoice.outstanding_amount)}</strong></div>{Number(invoice.credit_amount)>0&&<div><span>Crédito da fatura</span><strong>{money(invoice.credit_amount)}</strong></div>}</div>
        {Number(invoice.outstanding_amount)>0&&<form className="invoice-payment-form" onSubmit={e=>void payInvoice(e,invoice)}>
          <label>Conta para pagamento<select required value={paymentSources[invoice.id]||""} onChange={e=>setPaymentSources(current=>({...current,[invoice.id]:e.target.value}))}><option value="">Selecione</option>{cashAccounts.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
          <label>Valor do pagamento<input inputMode="decimal" value={paymentAmounts[invoice.id]??invoice.outstanding_amount} onChange={e=>setPaymentAmounts(current=>({...current,[invoice.id]:e.target.value}))}/></label>
          <button className="secondary-button" disabled={busy||cashAccounts.length===0}>Registrar pagamento</button>
        </form>}
      </article>)}</section>}
    </>}
  </section>;
}
