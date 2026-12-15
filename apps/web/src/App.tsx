import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ApiError, dateLabel, money, navigation, parseMoney, readTheme, request } from "./api";
import { createRequestSequence, loadAuxiliaryDashboardResources } from "./dashboard-loading.js";
import { CatalogPanel } from "./CatalogPanel";
import { CreditCardsPanel } from "./CreditCardsPanel";
import { FiscalDocumentsPanel } from "./FiscalDocumentsPanel";
import { PantryPanel } from "./PantryPanel";
import { WealthPanel } from "./WealthPanel";
import { ReconciliationPanel } from "./ReconciliationPanel";
import { EconomyPanel } from "./EconomyPanel";

type Theme = "light" | "dark";
type Section = "inicio" | "movimentacoes" | "cartoes" | "patrimonio" | "reconciliacao" | "economia" | "planejar" | "perfil";
type User = { id: string; email: string; is_active: boolean; created_at: string };
type BrowserSessionResponse = { expires_in: number; user: User };
type AccountBalance = { account_id: string; name: string; account_type: string; currency: string; opening_balance: string; income_total: string; expense_total: string; balance: string; balance_kind: string };
type CurrencyTotal = { currency: string; income_total: string; expense_total: string; net_flow: string };
type Summary = { start_date: string; end_date: string; reporting_basis: "historical"|"adjusted"; totals_by_currency: CurrencyTotal[]; account_balances: AccountBalance[]; spending_by_category: {category_id:string;category_name:string;currency:string;amount:string}[] };
type Transaction = { id: string; transfer_id:string|null; reversal_of_transaction_id:string|null; account_id: string; category_id: string|null; transaction_type: "income"|"expense"; amount: string; currency: string; description: string; occurred_at: string; created_at: string };
type Account = { id:string; name:string; account_type:string; currency:string; opening_balance:string; created_at:string };
type Category = { id:string; name:string; category_type:string; created_at:string };
type Recurrence = {id:string;account_id:string;category_id:string|null;transaction_type:"income"|"expense";amount:string;currency:string;description:string;frequency:"weekly"|"monthly"|"yearly";interval_count:number;start_date:string;end_date:string|null;is_active:boolean;created_at:string};
type TransferHistory = {id:string;source_account_id:string;destination_account_id:string;amount:string;currency:string;description:string;occurred_at:string;created_at:string;is_reversed:boolean;reversal_id:string|null;reversed_at:string|null};
type Forecast = {start_date:string;end_date:string;occurrences:{recurrence_id:string;account_id:string;account_name:string;category_id:string|null;transaction_type:"income"|"expense";amount:string;currency:string;description:string;due_date:string}[];totals_by_currency:{currency:string;income_total:string;expense_total:string;net_flow:string}[]};
type Budget = {id:string;category_id:string;category_name:string;period:string;currency:string;limit_amount:string;spent_amount:string;remaining_amount:string;usage_percent:string;status:"within_limit"|"reached_limit"|"over_limit";created_at:string};
type ShoppingItem = {id:string;shopping_list_id:string;category_id:string|null;catalog_product_id:string|null;catalog_variant_id:string|null;name:string;quantity:string;estimated_unit_price:string|null;target_unit_price:string|null;actual_total:string|null;is_completed:boolean;expense_transaction_id:string|null;completed_at:string|null;created_at:string};
type CatalogVariant = {id:string;product_id:string;variant_name:string;package_quantity:string;package_unit:string;is_active:boolean};
type CatalogProduct = {id:string;name:string;variants:CatalogVariant[]};
type CatalogPriceSuggestion = {observation_count:number;median_package_price:string|null;latest_package_price:string|null};
type ShoppingList = {id:string;name:string;created_at:string;estimated_total:string;actual_total:string;projected_total:string;budget_limit:string|null;budget_remaining:string|null;is_over_budget:boolean;completed_items:number;items:ShoppingItem[]};
type TransactionPage = {items:Transaction[];total:number;limit:number;offset:number};
type ManagementTarget = {kind:"account"|"category"|"budget";id:string;title:string;label:string;value:string};

function App(){
  const [theme,setTheme]=useState<Theme>(readTheme); const [section,setSection]=useState<Section>("inicio"); const [mobileMoreOpen,setMobileMoreOpen]=useState(false); const mobileMoreRef=useRef<HTMLDivElement|null>(null);
  const [user,setUser]=useState<User|null>(null); const [authReady,setAuthReady]=useState(false);
  const [authMode,setAuthMode]=useState<"login"|"register">("login"); const [email,setEmail]=useState(""); const [password,setPassword]=useState("");
  const [authBusy,setAuthBusy]=useState(false); const [authError,setAuthError]=useState(""); const [showAuthPassword,setShowAuthPassword]=useState(false);
  const initialResetToken=typeof window==="undefined"?"":new URLSearchParams(window.location.search).get("token")??"";
  const [authPanel,setAuthPanel]=useState<"credentials"|"forgot"|"reset">(initialResetToken?"reset":"credentials");
  const [forgotEmail,setForgotEmail]=useState(""); const [resetToken,setResetToken]=useState(initialResetToken);
  const [resetPassword,setResetPassword]=useState(""); const [resetPasswordConfirm,setResetPasswordConfirm]=useState("");
  const [recoveryBusy,setRecoveryBusy]=useState(false); const [recoveryError,setRecoveryError]=useState(""); const [recoveryMessage,setRecoveryMessage]=useState("");
  const [summary,setSummary]=useState<Summary|null>(null); const [previousSummary,setPreviousSummary]=useState<Summary|null>(null); const [reportingBasis,setReportingBasis]=useState<"historical"|"adjusted">("historical"); const [dashboardPeriod,setDashboardPeriod]=useState(()=>{const now=new Date();return now.getFullYear()+"-"+String(now.getMonth()+1).padStart(2,"0")}); const [transactions,setTransactions]=useState<Transaction[]>([]); const [budgets,setBudgets]=useState<Budget[]>([]);
  const [accounts,setAccounts]=useState<Account[]>([]); const [categories,setCategories]=useState<Category[]>([]); const [transfers,setTransfers]=useState<TransferHistory[]>([]); const [recurrences,setRecurrences]=useState<Recurrence[]>([]); const [forecast,setForecast]=useState<Forecast|null>(null);
  const [dataBusy,setDataBusy]=useState(false); const [dataError,setDataError]=useState("");
  const [auxiliaryDataBusy,setAuxiliaryDataBusy]=useState(false); const [auxiliaryDataError,setAuxiliaryDataError]=useState("");
  const [showBalance,setShowBalance]=useState(true);
  const [accountOpen,setAccountOpen]=useState(false); const [accountName,setAccountName]=useState(""); const [accountType,setAccountType]=useState("checking"); const [openingBalance,setOpeningBalance]=useState("0"); const [accountError,setAccountError]=useState(""); const [accountSaving,setAccountSaving]=useState(false);
  const [formOpen,setFormOpen]=useState(false); const [formType,setFormType]=useState<"income"|"expense">("expense");
  const [amount,setAmount]=useState(""); const [occurredAt,setOccurredAt]=useState(()=>{const now=new Date();return new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,16)}); const [description,setDescription]=useState(""); const [accountId,setAccountId]=useState(""); const [categoryId,setCategoryId]=useState(""); const [formError,setFormError]=useState(""); const [saving,setSaving]=useState(false);
  const [csvFile,setCsvFile]=useState<File|null>(null); const [csvImportBusy,setCsvImportBusy]=useState(false); const [csvImportMessage,setCsvImportMessage]=useState(""); const [csvImportError,setCsvImportError]=useState(""); const [movementSearch,setMovementSearch]=useState(""); const [movementType,setMovementType]=useState("all"); const [movementAccount,setMovementAccount]=useState("all"); const [movementCategory,setMovementCategory]=useState("all"); const [movementStartDate,setMovementStartDate]=useState(""); const [movementEndDate,setMovementEndDate]=useState(""); const [movementMinAmount,setMovementMinAmount]=useState(""); const [movementMaxAmount,setMovementMaxAmount]=useState(""); const [activeTransactionFilters,setActiveTransactionFilters]=useState(""); const [transactionTotal,setTransactionTotal]=useState(0); const [hasMore,setHasMore]=useState(false); const [loadingMore,setLoadingMore]=useState(false);
  const [passwordOpen,setPasswordOpen]=useState(false); const [currentPassword,setCurrentPassword]=useState(""); const [newPassword,setNewPassword]=useState(""); const [passwordError,setPasswordError]=useState(""); const [passwordSaving,setPasswordSaving]=useState(false); const [authMessage,setAuthMessage]=useState("");
  const [categoryOpen,setCategoryOpen]=useState(false); const [categoryName,setCategoryName]=useState(""); const [categoryType,setCategoryType]=useState<"income"|"expense">("expense"); const [categoryError,setCategoryError]=useState(""); const [categorySaving,setCategorySaving]=useState(false);
  const [transferOpen,setTransferOpen]=useState(false); const [transferSource,setTransferSource]=useState(""); const [transferDestination,setTransferDestination]=useState(""); const [transferAmount,setTransferAmount]=useState(""); const [transferDescription,setTransferDescription]=useState(""); const [transferError,setTransferError]=useState(""); const [transferSaving,setTransferSaving]=useState(false);
  const [recurrenceOpen,setRecurrenceOpen]=useState(false); const [recurrenceType,setRecurrenceType]=useState<"income"|"expense">("expense"); const [recurrenceAmount,setRecurrenceAmount]=useState(""); const [recurrenceDescription,setRecurrenceDescription]=useState(""); const [recurrenceAccount,setRecurrenceAccount]=useState(""); const [recurrenceCategory,setRecurrenceCategory]=useState(""); const [recurrenceFrequency,setRecurrenceFrequency]=useState<"weekly"|"monthly"|"yearly">("monthly"); const [recurrenceStart,setRecurrenceStart]=useState(()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")}); const [recurrenceError,setRecurrenceError]=useState(""); const [recurrenceSaving,setRecurrenceSaving]=useState(false);
  const [budgetOpen,setBudgetOpen]=useState(false); const [budgetCategory,setBudgetCategory]=useState(""); const [budgetLimit,setBudgetLimit]=useState(""); const [budgetError,setBudgetError]=useState(""); const [budgetSaving,setBudgetSaving]=useState(false);
  const [shoppingLists,setShoppingLists]=useState<ShoppingList[]>([]); const [shoppingListName,setShoppingListName]=useState(""); const [shoppingListBudget,setShoppingListBudget]=useState("");
  const [shoppingBudgetDrafts,setShoppingBudgetDrafts]=useState<Record<string,string>>({});
  const [catalogProducts,setCatalogProducts]=useState<CatalogProduct[]>([]);
  const [shoppingCatalogProduct,setShoppingCatalogProduct]=useState("");
  const [shoppingCatalogVariant,setShoppingCatalogVariant]=useState("");
  const [shoppingPriceHint,setShoppingPriceHint]=useState("");
  const [shoppingSuggestionBusy,setShoppingSuggestionBusy]=useState(false);
  const [shoppingItemName,setShoppingItemName]=useState(""); const [shoppingQuantity,setShoppingQuantity]=useState("1"); const [shoppingEditingItem,setShoppingEditingItem]=useState<ShoppingItem|null>(null);
  const [shoppingEstimate,setShoppingEstimate]=useState(""); const [shoppingTargetPrice,setShoppingTargetPrice]=useState(""); const [shoppingCategory,setShoppingCategory]=useState("");
  const [shoppingAccount,setShoppingAccount]=useState(""); const [shoppingActualValues,setShoppingActualValues]=useState<Record<string,string>>({});
  const [shoppingError,setShoppingError]=useState(""); const [shoppingBusy,setShoppingBusy]=useState(false);
  const [detailTransaction,setDetailTransaction]=useState<Transaction|null>(null); const [detailBusy,setDetailBusy]=useState(false); const [detailError,setDetailError]=useState("");
  const [managementTarget,setManagementTarget]=useState<ManagementTarget|null>(null); const [managementBusy,setManagementBusy]=useState(false); const [managementError,setManagementError]=useState("");

  useEffect(()=>{document.documentElement.dataset.theme=theme;try{localStorage.setItem("sfi-theme",theme)}catch{}},[theme]);
  useEffect(()=>{
    if(!mobileMoreOpen)return;
    mobileMoreRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
    const closeOutside=(event:PointerEvent)=>{
      if(event.target instanceof Node&&!mobileMoreRef.current?.contains(event.target))setMobileMoreOpen(false);
    };
    const closeOnEscape=(event:KeyboardEvent)=>{
      if(event.key!=="Escape")return;
      setMobileMoreOpen(false);
      mobileMoreRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    };
    document.addEventListener("pointerdown",closeOutside);
    document.addEventListener("keydown",closeOnEscape);
    return ()=>{
      document.removeEventListener("pointerdown",closeOutside);
      document.removeEventListener("keydown",closeOnEscape);
    };
  },[mobileMoreOpen]);
  const activeModalKey=accountOpen?"account":transferOpen?"transfer":recurrenceOpen?"recurrence":passwordOpen?"password":categoryOpen?"category":budgetOpen?"budget":managementTarget?"management":detailTransaction?"detail":formOpen?"transaction":"";
  useEffect(()=>{
    if(!activeModalKey)return;
    const dialog=document.querySelector<HTMLElement>('[role="dialog"][aria-modal="true"]');
    if(!dialog)return;
    const previousFocus=document.activeElement instanceof HTMLElement?document.activeElement:null;
    const selector='a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
    const getFocusable=()=>Array.from(dialog.querySelectorAll<HTMLElement>(selector)).filter(element=>element.getAttribute("aria-hidden")!=="true"&&element.offsetParent!==null);
    const focusables=getFocusable();
    (focusables[0]??dialog).focus();
    const onKeyDown=(event:KeyboardEvent)=>{
      if(event.key==="Escape"){
        event.preventDefault();
        const close=dialog.querySelector<HTMLButtonElement>('button[aria-label="Fechar"]');
        close?.click();
        return;
      }
      if(event.key!=="Tab")return;
      const current=getFocusable();
      if(current.length===0){event.preventDefault();dialog.focus();return;}
      const first=current[0],last=current[current.length-1];
      if(event.shiftKey&&(document.activeElement===first||!dialog.contains(document.activeElement))){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&(document.activeElement===last||!dialog.contains(document.activeElement))){event.preventDefault();first.focus();}
    };
    document.addEventListener("keydown",onKeyDown);
    return ()=>{
      document.removeEventListener("keydown",onKeyDown);
      if(previousFocus?.isConnected)previousFocus.focus();
    };
  },[activeModalKey]);
  const loadDataSequence=useRef(0);
  const auxiliaryDataSequence=useRef(createRequestSequence());
  const movementRequestSequence=useRef(0);
  const activeTransactionFiltersRef=useRef("");
  const loadAuxiliaryData=useCallback(async()=>{
    const sequence=auxiliaryDataSequence.current.next();
    setAuxiliaryDataBusy(true);setAuxiliaryDataError("");
    try{
      const {shoppingLists:lists,catalogProducts:products}=await loadAuxiliaryDashboardResources<ShoppingList[],CatalogProduct[]>(request);
      if(!auxiliaryDataSequence.current.isCurrent(sequence))return;
      setShoppingLists(lists);
      setShoppingBudgetDrafts(current=>{const next={...current};for(const list of lists)if(next[list.id]===undefined)next[list.id]=list.budget_limit??"";return next});
      setCatalogProducts(products);
    }catch(error){
      if(!auxiliaryDataSequence.current.isCurrent(sequence))return;
      const message=error instanceof Error?error.message:"Não foi possível atualizar listas e catálogo.";
      setAuxiliaryDataError(message);
      if(error instanceof Error&&"status" in error&&(error as Error&{status?:number}).status===401){
        setDataError("Sua sessão expirou. Entre novamente para continuar.");
        setUser(null);
      }
    }finally{
      if(auxiliaryDataSequence.current.isCurrent(sequence))setAuxiliaryDataBusy(false);
    }
  },[]);
  const loadData=useCallback(async()=>{
    const sequence=++loadDataSequence.current;
    movementRequestSequence.current+=1;
    setLoadingMore(false);
    setDataBusy(true);setDataError("");
    void loadAuxiliaryData();
    try{
      const now=new Date(),[selectedYear,selectedMonth]=dashboardPeriod.split("-").map(Number);
      const start=new Date(selectedYear,selectedMonth-1,1),periodEnd=new Date(selectedYear,selectedMonth,0);
      const previousStart=new Date(selectedYear,selectedMonth-2,1),previousEnd=new Date(selectedYear,selectedMonth-1,0);
      const date=(d:Date)=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
      const period=dashboardPeriod;
      const forecastEnd=new Date(now);forecastEnd.setDate(forecastEnd.getDate()+30);
      const [s,ps,t,a,c,b,r,f,tr]=await Promise.all([
        request<Summary>("/finance/summary?start_date="+date(start)+"&end_date="+date(periodEnd)+"&basis="+reportingBasis),
        request<Summary>("/finance/summary?start_date="+date(previousStart)+"&end_date="+date(previousEnd)+"&basis="+reportingBasis),
        request<TransactionPage>("/finance/transactions/page?"+(()=>{const params=new URLSearchParams(activeTransactionFiltersRef.current);params.set("limit","200");params.set("offset","0");return params.toString()})()),
        request<Account[]>("/finance/accounts"),request<Category[]>("/finance/categories"),
        request<Budget[]>("/finance/budgets?period="+period),
        request<Recurrence[]>("/finance/recurrences?active_only=false"),
        request<Forecast>("/finance/cash-flow/forecast?start_date="+date(now)+"&end_date="+date(forecastEnd)),
        request<TransferHistory[]>("/finance/transfers?limit=100&offset=0")
      ]);
      if(sequence!==loadDataSequence.current)return;
      setSummary(s);setPreviousSummary(ps);setTransactions(t.items);setTransactionTotal(t.total);setHasMore(t.offset+t.items.length<t.total);setAccounts(a);setCategories(c);setBudgets(b);setRecurrences(r);setForecast(f);setTransfers(tr);setShoppingAccount(current=>current||a.find(x=>x.account_type!=="credit")?.id||a[0]?.id||"");setTransferSource(current=>current||a.find(x=>x.account_type!=="credit")?.id||"");setTransferDestination(current=>current||a.find(x=>x.account_type!=="credit"&&x.id!==a.find(y=>y.account_type!=="credit")?.id)?.id||"");setAccountId(current=>current||a[0]?.id||"");
    }catch(error){if(sequence===loadDataSequence.current){const message=error instanceof Error?error.message:"Erro ao carregar seus dados.";setDataError("Não foi possível atualizar os dados financeiros. Os valores exibidos podem estar desatualizados. "+message);if(error instanceof ApiError&&error.status===401)setUser(null)}}
    finally{if(sequence===loadDataSequence.current)setDataBusy(false)}
  },[reportingBasis,dashboardPeriod,loadAuxiliaryData]);
  useEffect(()=>{
    request<User>("/auth/me").then(setUser).catch(()=>setUser(null)).finally(()=>setAuthReady(true));
  },[]);
  useEffect(()=>{if(user)void loadData()},[user,loadData]);

  async function submitAuth(event:FormEvent){
    event.preventDefault();setAuthBusy(true);setAuthError("");setAuthMessage("");
    try{const data=await request<BrowserSessionResponse>("/auth/session/"+(authMode==="login"?"login":"register"),{method:"POST",body:JSON.stringify({email,password})},false);setUser(data.user);setPassword("")}
    catch(error){setAuthError(error instanceof Error?error.message:"Não foi possível entrar.")}
    finally{setAuthBusy(false)}
  }
  async function submitForgotPassword(event:FormEvent){
    event.preventDefault();setRecoveryBusy(true);setRecoveryError("");setRecoveryMessage("");
    try{
      const result=await request<{message:string}>("/auth/password/forgot",{method:"POST",body:JSON.stringify({email:forgotEmail})},false);
      setRecoveryMessage(result.message);
    }catch(error){setRecoveryError(error instanceof Error?error.message:"Não foi possível solicitar a redefinição.")}
    finally{setRecoveryBusy(false)}
  }
  async function submitPasswordReset(event:FormEvent){
    event.preventDefault();setRecoveryError("");setRecoveryMessage("");
    if(!resetToken){setRecoveryError("O link de redefinição está incompleto ou inválido.");return}
    if(resetPassword!==resetPasswordConfirm){setRecoveryError("As senhas não coincidem.");return}
    setRecoveryBusy(true);
    try{
      const result=await request<{message:string}>("/auth/password/reset",{method:"POST",body:JSON.stringify({token:resetToken,new_password:resetPassword})},false);
      setUser(null);setSummary(null);setTransactions([]);
      setPassword("");setResetPassword("");setResetPasswordConfirm("");setResetToken("");
      setAuthMode("login");setAuthPanel("credentials");setAuthMessage(result.message);setRecoveryMessage("");
      if(typeof window!=="undefined")window.history.replaceState({},"",window.location.pathname);
    }catch(error){setRecoveryError(error instanceof Error?error.message:"Não foi possível redefinir a senha.")}
    finally{setRecoveryBusy(false)}
  }
  async function logout(){try{await request<void>("/auth/session/logout",{method:"POST"},false)}catch{}setUser(null);setSummary(null);setTransactions([])}
  async function submitAccount(event:FormEvent){
    event.preventDefault();setAccountError("");setAccountSaving(true);
    const opening=Number(openingBalance.replace(/\./g,"").replace(",","."));
    if(!accountName.trim()){setAccountError("Informe um nome para a conta.");setAccountSaving(false);return}
    if(!Number.isFinite(opening)||opening<0){setAccountError("Informe um saldo inicial válido.");setAccountSaving(false);return}
    try{await request<Account>("/finance/accounts",{method:"POST",body:JSON.stringify({name:accountName.trim(),account_type:accountType,currency:"BRL",opening_balance:opening.toFixed(2)})});setAccountOpen(false);setAccountName("");setOpeningBalance("0");await loadData()}
    catch(error){setAccountError(error instanceof Error?error.message:"Não foi possível cadastrar a conta.")}
    finally{setAccountSaving(false)}
  }
  async function loadMoreTransactions(){
    if(loadingMore||!hasMore)return;
    const sequence=movementRequestSequence.current;
    setLoadingMore(true);
    try{
      const params=new URLSearchParams(activeTransactionFilters);
      params.set("limit","200");params.set("offset",String(transactions.length));
      const next=await request<TransactionPage>("/finance/transactions/page?"+params.toString());
      if(sequence!==movementRequestSequence.current)return;
      setTransactions(current=>[...current,...next.items]);setTransactionTotal(next.total);setHasMore(next.offset+next.items.length<next.total);
    }catch(error){if(sequence===movementRequestSequence.current)setDataError(error instanceof Error?error.message:"Não foi possível carregar mais movimentações.")}
    finally{if(sequence===movementRequestSequence.current)setLoadingMore(false)}
  }

  async function saveManagement(event:FormEvent){
    event.preventDefault();if(!managementTarget)return;
    setManagementBusy(true);setManagementError("");
    try{
      const value=managementTarget.value.trim();
      if(!value)throw new Error("Informe um valor válido.");
      if(managementTarget.kind==="budget"){
        const amount=parseMoney(value);
        if(!Number.isFinite(amount)||amount<=0)throw new Error("Informe um limite maior que zero.");
        await request<Budget>("/finance/budgets/"+managementTarget.id,{method:"PATCH",body:JSON.stringify({limit_amount:amount.toFixed(2)})});
      }else{
        await request(managementTarget.kind==="account"?"/finance/accounts/"+managementTarget.id:"/finance/categories/"+managementTarget.id,{method:"PATCH",body:JSON.stringify({name:value})});
      }
      setManagementTarget(null);await loadData();
    }catch(error){setManagementError(error instanceof Error?error.message:"Não foi possível salvar a alteração.")}
    finally{setManagementBusy(false)}
  }
  async function deleteManaged(kind:"account"|"category"|"budget",id:string,label:string){
    if(!window.confirm("Excluir "+label+"? Esta ação não pode ser desfeita."))return;
    setDataError("");
    try{
      await request<void>("/finance/"+(kind==="budget"?"budgets":kind==="account"?"accounts":"categories")+"/"+id,{method:"DELETE"});
      await loadData();
    }catch(error){setDataError(error instanceof Error?error.message:"Não foi possível excluir o registro.")}
  }

  async function openTransactionDetails(item:Transaction){
    setDetailTransaction(item);setDetailBusy(true);setDetailError("");
    try{
      const detail=await request<Transaction>("/finance/transactions/detail/"+item.id);
      setDetailTransaction(detail);
    }catch(error){setDetailError(error instanceof Error?error.message:"Não foi possível carregar os detalhes.")}
    finally{setDetailBusy(false)}
  }

  async function createShoppingList(event:FormEvent){
    event.preventDefault();setShoppingError("");
    if(!shoppingListName.trim()){setShoppingError("Informe o nome da lista.");return}
    const budget=shoppingListBudget.trim()?parseMoney(shoppingListBudget):null;
    if(budget!==null&&(!Number.isFinite(budget)||budget<0)){setShoppingError("Informe um orçamento válido.");return}
    setShoppingBusy(true);
    try{
      const created=await request<ShoppingList>("/planning/shopping-lists",{method:"POST",body:JSON.stringify({name:shoppingListName.trim(),budget_limit:budget===null?null:budget.toFixed(2)})});
      setShoppingListName("");setShoppingListBudget("");setShoppingLists(current=>[created,...current]);
      await loadData();
    }catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível criar a lista.")}
    finally{setShoppingBusy(false)}
  }
  async function saveShoppingBudget(listId:string){
    const raw=shoppingBudgetDrafts[listId]??"";
    const budget=raw.trim()?parseMoney(raw):null;
    if(budget!==null&&(!Number.isFinite(budget)||budget<0)){setShoppingError("Informe um orçamento válido.");return}
    setShoppingBusy(true);setShoppingError("");
    try{
      await request<ShoppingList>("/planning/shopping-lists/"+listId,{method:"PATCH",body:JSON.stringify({budget_limit:budget===null?null:budget.toFixed(2)})});
      await loadData();
    }catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível atualizar o orçamento.")}
    finally{setShoppingBusy(false)}
  }

  async function addShoppingItem(event:FormEvent,listId:string){
    event.preventDefault();setShoppingError("");
    if(Boolean(shoppingCatalogProduct)!==Boolean(shoppingCatalogVariant)){
      setShoppingError("Selecione produto e apresentação do catálogo juntos.");return;
    }
    const quantity=Number(shoppingQuantity.replace(",","."));
    const estimate=shoppingEstimate.trim()?parseMoney(shoppingEstimate):null;
    const target=shoppingTargetPrice.trim()?parseMoney(shoppingTargetPrice):null;
    if(!shoppingItemName.trim()||!Number.isFinite(quantity)||quantity<=0||(estimate!==null&&(!Number.isFinite(estimate)||estimate<0))||(target!==null&&(!Number.isFinite(target)||target<0))){
      setShoppingError("Confira o nome, a quantidade e o preço estimado.");return;
    }
    setShoppingBusy(true);
    try{
      const editing=shoppingEditingItem?.shopping_list_id===listId;
      const endpoint="/planning/shopping-lists/"+listId+"/items"+(editing?"/"+shoppingEditingItem.id:"");
      await request<ShoppingItem>(endpoint,{method:editing?"PATCH":"POST",body:JSON.stringify({
        name:shoppingItemName.trim(),quantity:quantity.toFixed(3),estimated_unit_price:estimate===null?null:estimate.toFixed(2),target_unit_price:target===null?null:target.toFixed(2),category_id:shoppingCategory||null,catalog_product_id:shoppingCatalogProduct||null,catalog_variant_id:shoppingCatalogVariant||null
      })});
      setShoppingItemName("");setShoppingQuantity("1");setShoppingEstimate("");setShoppingTargetPrice("");setShoppingCategory("");setShoppingCatalogProduct("");setShoppingCatalogVariant("");setShoppingPriceHint("");setShoppingEditingItem(null);
      await loadData();
    }catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível adicionar o item.")}
    finally{setShoppingBusy(false)}
  }

  function selectShoppingCatalogProduct(productId:string){
    setShoppingCatalogProduct(productId);
    setShoppingCatalogVariant("");
    setShoppingEstimate("");
    setShoppingPriceHint("");
    const product=catalogProducts.find(item=>item.id===productId);
    if(product)setShoppingItemName(product.name);
  }

  async function selectShoppingCatalogVariant(variantId:string){
    setShoppingCatalogVariant(variantId);
    setShoppingPriceHint("");
    if(!shoppingCatalogProduct||!variantId)return;
    setShoppingSuggestionBusy(true);
    try{
      const suggestion=await request<CatalogPriceSuggestion>(
        `/catalog/products/${shoppingCatalogProduct}/variants/${variantId}/price-suggestion?window_days=90`
      );
      const value=suggestion.median_package_price??suggestion.latest_package_price;
      if(value!==null){
        setShoppingEstimate(value);
        setShoppingPriceHint(
          `Sugestão de ${money(value)} por embalagem, baseada em ${suggestion.observation_count} registro(s) dos últimos 90 dias.`
        );
      }else{
        setShoppingPriceHint("Ainda não há histórico de preço para esta apresentação. Informe sua estimativa.");
      }
    }catch(error){
      setShoppingPriceHint(error instanceof Error?error.message:"Não foi possível consultar o histórico de preços.");
    }finally{setShoppingSuggestionBusy(false)}
  }

  async function completeShoppingItem(item:ShoppingItem){
    setShoppingError("");
    const actual=parseMoney(shoppingActualValues[item.id]||"");
    if(!shoppingAccount){setShoppingError("Cadastre ou selecione uma conta financeira.");return}
    if(!Number.isFinite(actual)||actual<=0){setShoppingError("Informe o valor efetivamente pago.");return}
    setShoppingBusy(true);
    try{
      await request<ShoppingItem>("/planning/shopping-lists/"+item.shopping_list_id+"/items/"+item.id+"/complete",{method:"POST",body:JSON.stringify({
        account_id:shoppingAccount,actual_total:actual.toFixed(2),occurred_at:new Date().toISOString(),idempotency_key:crypto.randomUUID()
      })});
      setShoppingActualValues(current=>{const next={...current};delete next[item.id];return next});
      if(shoppingEditingItem?.id===item.id){setShoppingEditingItem(null);setShoppingItemName("");setShoppingQuantity("1");setShoppingEstimate("");setShoppingCategory("")}
      await loadData();
    }catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível registrar a compra.")}
    finally{setShoppingBusy(false)}
  }
  async function deleteShoppingItem(item:ShoppingItem){
    if(!window.confirm("Remover este item da lista?"))return;
    setShoppingBusy(true);setShoppingError("");
    try{await request<void>("/planning/shopping-lists/"+item.shopping_list_id+"/items/"+item.id,{method:"DELETE"});if(shoppingEditingItem?.id===item.id)setShoppingEditingItem(null);await loadData()}
    catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível remover o item.")}
    finally{setShoppingBusy(false)}
  }
  async function deleteShoppingList(list:ShoppingList){
    if(!window.confirm("Excluir a lista \""+list.name+"\"?"))return;
    setShoppingBusy(true);setShoppingError("");
    try{
      await request<void>("/planning/shopping-lists/"+list.id,{method:"DELETE"});
      if(shoppingEditingItem?.shopping_list_id===list.id){setShoppingEditingItem(null);setShoppingItemName("");setShoppingQuantity("1");setShoppingEstimate("");setShoppingCategory("")}
      await loadData();
    }catch(error){setShoppingError(error instanceof Error?error.message:"Não foi possível excluir a lista.")}
    finally{setShoppingBusy(false)}
  }

  async function importTransactionsCsv(){
    if(!csvFile)return;
    setCsvImportBusy(true);setCsvImportMessage("");setCsvImportError("");
    try{
      const result=await request<{rows_processed:number;created:number;skipped:number}>(
        "/finance/transactions/import-csv",
        {method:"POST",headers:{"Content-Type":"text/csv; charset=utf-8"},body:await csvFile.text()}
      );
      setCsvImportMessage(`${result.created} movimentação(ões) importada(s); ${result.skipped} já existia(m).`);
      setCsvFile(null);
      const picker=document.getElementById("csv-import-file") as HTMLInputElement|null;
      if(picker)picker.value="";
      await loadData();
    }catch(error){setCsvImportError(error instanceof Error?error.message:"Não foi possível importar o CSV.");}
    finally{setCsvImportBusy(false);}
  }

  async function applyMovementFilters(){
    setDataError("");
    const params=new URLSearchParams();
    if(movementSearch.trim())params.set("search",movementSearch.trim());
    if(movementType!=="all")params.set("transaction_type",movementType);
    if(movementAccount!=="all")params.set("account_id",movementAccount);
    if(movementCategory!=="all")params.set("category_id",movementCategory);
    if(movementStartDate)params.set("start_at",new Date(movementStartDate+"T00:00:00").toISOString());
    if(movementEndDate)params.set("end_at",new Date(movementEndDate+"T23:59:59.999").toISOString());
    if(movementMinAmount.trim()){const amount=parseMoney(movementMinAmount);if(!Number.isFinite(amount)||amount<=0){setDataError("Informe um valor mínimo maior que zero.");return}params.set("min_amount",amount.toFixed(2))}
    if(movementMaxAmount.trim()){const amount=parseMoney(movementMaxAmount);if(!Number.isFinite(amount)||amount<=0){setDataError("Informe um valor máximo maior que zero.");return}params.set("max_amount",amount.toFixed(2))}
    if(movementStartDate&&movementEndDate&&movementEndDate<movementStartDate){setDataError("A data final não pode ser anterior à data inicial.");return}
    if(movementMinAmount.trim()&&movementMaxAmount.trim()&&parseMoney(movementMaxAmount)<parseMoney(movementMinAmount)){setDataError("O valor máximo não pode ser menor que o mínimo.");return}
    const sequence=++movementRequestSequence.current;
    const filters=params.toString();
    params.set("limit","200");params.set("offset","0");
    setLoadingMore(true);
    try{
      const page=await request<TransactionPage>("/finance/transactions/page?"+params.toString());
      if(sequence!==movementRequestSequence.current)return;
      activeTransactionFiltersRef.current=filters;
      setActiveTransactionFilters(filters);
      setTransactions(page.items);setTransactionTotal(page.total);setHasMore(page.offset+page.items.length<page.total);
    }catch(error){if(sequence===movementRequestSequence.current)setDataError(error instanceof Error?error.message:"Não foi possível aplicar os filtros.")}
    finally{if(sequence===movementRequestSequence.current)setLoadingMore(false)}
  }
  async function clearMovementFilters(){
    const sequence=++movementRequestSequence.current;
    setLoadingMore(true);setDataError("");
    try{
      const page=await request<TransactionPage>("/finance/transactions/page?limit=200&offset=0");
      if(sequence!==movementRequestSequence.current)return;
      setMovementSearch("");setMovementType("all");setMovementAccount("all");setMovementCategory("all");setMovementStartDate("");setMovementEndDate("");setMovementMinAmount("");setMovementMaxAmount("");
      activeTransactionFiltersRef.current="";
      setActiveTransactionFilters("");
      setTransactions(page.items);setTransactionTotal(page.total);setHasMore(page.offset+page.items.length<page.total);
    }catch(error){if(sequence===movementRequestSequence.current)setDataError(error instanceof Error?error.message:"Não foi possível limpar os filtros.")}
    finally{if(sequence===movementRequestSequence.current)setLoadingMore(false)}
  }

  async function submitTransfer(event:FormEvent){
    event.preventDefault();setTransferError("");
    const value=Number(transferAmount.replace(/\./g,"").replace(",","."));
    if(!Number.isFinite(value)||value<=0){setTransferError("Informe um valor maior que zero.");return}
    if(!transferSource||!transferDestination||transferSource===transferDestination){setTransferError("Selecione contas diferentes para origem e destino.");return}
    if(!transferDescription.trim()){setTransferError("Informe uma descrição.");return}
    setTransferSaving(true);
    try{
      await request("/finance/transfers",{method:"POST",body:JSON.stringify({source_account_id:transferSource,destination_account_id:transferDestination,amount:value.toFixed(2),description:transferDescription.trim(),occurred_at:new Date().toISOString(),idempotency_key:crypto.randomUUID()})});
      setTransferOpen(false);setTransferAmount("");setTransferDescription("");await loadData();
    }catch(error){setTransferError(error instanceof Error?error.message:"Não foi possível realizar a transferência.")}
    finally{setTransferSaving(false)}
  }
  async function reverseTransaction(item:Transaction){
    if(item.transfer_id||item.reversal_of_transaction_id)return;
    if(transactions.some(entry=>entry.reversal_of_transaction_id===item.id))return;
    if(!window.confirm("Deseja desfazer esta movimentação? O SFI registrará um lançamento compensatório e manterá o histórico original."))return;
    try{await request("/finance/transactions/"+item.id+"/reverse?idempotency_key="+crypto.randomUUID(),{method:"POST"});await loadData()}
    catch(error){setDataError(error instanceof Error?error.message:"Não foi possível desfazer a movimentação.")}
  }

  async function reverseTransfer(item:TransferHistory){
    if(item.is_reversed)return;
    if(!window.confirm("Deseja desfazer esta transferência? O SFI registrará lançamentos compensatórios no histórico."))return;
    try{await request("/finance/transfers/"+item.id+"/reverse?idempotency_key="+crypto.randomUUID(),{method:"POST"});await loadData()}
    catch(error){setDataError(error instanceof Error?error.message:"Não foi possível desfazer a transferência.")}
  }

  async function submitRecurrence(event:FormEvent){
    event.preventDefault();setRecurrenceError("");
    const value=Number(recurrenceAmount.replace(/\./g,"").replace(",","."));
    if(!Number.isFinite(value)||value<=0){setRecurrenceError("Informe um valor maior que zero.");return}
    if(!recurrenceAccount){setRecurrenceError("Selecione uma conta.");return}
    if(!recurrenceDescription.trim()){setRecurrenceError("Informe uma descrição.");return}
    setRecurrenceSaving(true);
    try{
      await request<Recurrence>("/finance/recurrences",{method:"POST",body:JSON.stringify({account_id:recurrenceAccount,category_id:recurrenceCategory||null,transaction_type:recurrenceType,amount:value.toFixed(2),description:recurrenceDescription.trim(),idempotency_key:crypto.randomUUID(),frequency:recurrenceFrequency,interval_count:1,start_date:recurrenceStart,end_date:null})});
      setRecurrenceOpen(false);setRecurrenceAmount("");setRecurrenceDescription("");setRecurrenceCategory("");await loadData();
    }catch(error){setRecurrenceError(error instanceof Error?error.message:"Não foi possível criar a recorrência.")}
    finally{setRecurrenceSaving(false)}
  }
  async function toggleRecurrence(item:Recurrence){
    try{await request<Recurrence>("/finance/recurrences/"+item.id,{method:"PATCH",body:JSON.stringify({is_active:!item.is_active})});await loadData()}
    catch(error){setDataError(error instanceof Error?error.message:"Não foi possível atualizar a recorrência.")}
  }

  async function submitPasswordChange(event:FormEvent){
    event.preventDefault();setPasswordError("");
    if(newPassword.length<8||newPassword.length>128){setPasswordError("A nova senha deve ter entre 8 e 128 caracteres.");return}
    setPasswordSaving(true);
    try{
      await request<void>("/auth/change-password",{method:"POST",body:JSON.stringify({current_password:currentPassword,new_password:newPassword})});
      setUser(null);setPasswordOpen(false);setCurrentPassword("");setNewPassword("");setAuthMode("login");setAuthMessage("Senha atualizada. Entre novamente com sua nova senha.");
    }catch(error){setPasswordError(error instanceof Error?error.message:"Não foi possível alterar a senha.")}
    finally{setPasswordSaving(false)}
  }

  async function submitCategory(event:FormEvent){
    event.preventDefault();setCategoryError("");
    if(!categoryName.trim()){setCategoryError("Informe um nome para a categoria.");return}
    setCategorySaving(true);
    try{
      await request<Category>("/finance/categories",{method:"POST",body:JSON.stringify({name:categoryName.trim(),category_type:categoryType})});
      setCategoryOpen(false);setCategoryName("");await loadData();
    }catch(error){setCategoryError(error instanceof Error?error.message:"Não foi possível criar a categoria.")}
    finally{setCategorySaving(false)}
  }

  async function submitBudget(event:FormEvent){
    event.preventDefault();setBudgetError("");
    const value=Number(budgetLimit.replace(/\./g,"").replace(",","."));
    if(!budgetCategory){setBudgetError("Selecione uma categoria de despesa.");return}
    if(!Number.isFinite(value)||value<=0){setBudgetError("Informe um limite maior que zero.");return}
    setBudgetSaving(true);
    const period=dashboardPeriod;
    try{
      await request<Budget>("/finance/budgets",{method:"POST",body:JSON.stringify({category_id:budgetCategory,period,currency:"BRL",limit_amount:value.toFixed(2)})});
      setBudgetOpen(false);setBudgetCategory("");setBudgetLimit("");await loadData();
    }catch(error){setBudgetError(error instanceof Error?error.message:"Não foi possível salvar o orçamento.")}
    finally{setBudgetSaving(false)}
  }

  async function submitTransaction(event:FormEvent){
    event.preventDefault();setFormError("");
    const parsed=parseMoney(amount);
    if(!Number.isFinite(parsed)||parsed<=0){setFormError("Informe um valor maior que zero.");return}
    if(!accountId){setFormError("Crie uma conta antes de lançar uma movimentação.");return}
    setSaving(true);
    try{
      await request<Transaction>("/finance/transactions",{method:"POST",body:JSON.stringify({
        account_id:accountId,category_id:categoryId||null,transaction_type:formType,amount:parsed.toFixed(2),
        description:description.trim(),occurred_at:new Date(occurredAt).toISOString(),idempotency_key:crypto.randomUUID()
      })});
      setFormOpen(false);setAmount("");setDescription("");setCategoryId("");{const now=new Date();setOccurredAt(new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,16))}await loadData();
    }catch(error){setFormError(error instanceof Error?error.message:"Não foi possível salvar.")}
    finally{setSaving(false)}
  }
  const totals=summary?.totals_by_currency.find(x=>x.currency==="BRL");
  const previousTotals=previousSummary?.totals_by_currency.find(x=>x.currency==="BRL");
  const upcomingOccurrences=useMemo(()=>[...(forecast?.occurrences??[])].sort((a,b)=>a.due_date.localeCompare(b.due_date)).slice(0,4),[forecast]);
  const upcomingTotals=useMemo(()=>[...(forecast?.totals_by_currency??[])].map(total=>({...total,income:total.income_total,expense:total.expense_total,net:total.net_flow,count:forecast?.occurrences.filter(item=>item.currency===total.currency).length??0})).sort((a,b)=>a.currency.localeCompare(b.currency)),[forecast]);
  const budgetTotals=useMemo(()=>{const totals=new Map<string,{currency:string;limit:number;spent:number;remaining:number;count:number;overLimit:number}>();for(const item of budgets){const current=totals.get(item.currency)??{currency:item.currency,limit:0,spent:0,remaining:0,count:0,overLimit:0};current.limit+=Number(item.limit_amount)||0;current.spent+=Number(item.spent_amount)||0;current.remaining+=Number(item.remaining_amount)||0;current.count+=1;if(item.status==="over_limit")current.overLimit+=1;totals.set(item.currency,current)}return [...totals.values()].map(item=>({...item,usage:item.limit>0?item.spent/item.limit*100:0})).sort((a,b)=>a.currency.localeCompare(b.currency))},[budgets]);
  const attentionBudgets=useMemo(()=>budgets.filter(item=>item.status==="over_limit"||item.status==="reached_limit").slice(0,3),[budgets]);
  const periodOptions=useMemo(()=>Array.from({length:12},(_,index)=>{const now=new Date();const date=new Date(now.getFullYear(),now.getMonth()-index,1);return {value:date.getFullYear()+"-"+String(date.getMonth()+1).padStart(2,"0"),label:new Intl.DateTimeFormat("pt-BR",{month:"long",year:"numeric"}).format(date)}}),[]);
  const selectedPeriodLabel=periodOptions.find(item=>item.value===dashboardPeriod)?.label??dashboardPeriod;

  const visibleTransactions=useMemo(()=>transactions.filter(item=>(movementType==="all"||item.transaction_type===movementType)&&(movementAccount==="all"||item.account_id===movementAccount)&&(movementCategory==="all"||item.category_id===movementCategory)&&(`${item.description} ${item.currency}`).toLocaleLowerCase("pt-BR").includes(movementSearch.toLocaleLowerCase("pt-BR"))),[transactions,movementType,movementAccount,movementCategory,movementSearch]);
  const totalBalance=useMemo(()=>summary?.account_balances.filter(x=>x.currency==="BRL"&&x.account_type!=="credit").reduce((sum,x)=>sum+Number(x.balance),0)??0,[summary]);
  const nonBrlCashAccountCount=useMemo(()=>accounts.filter(item=>item.currency!=="BRL"&&item.account_type!=="credit").length,[accounts]);
  const spendingBreakdown=useMemo(()=>{
    const items=(summary?.spending_by_category??[]).filter(item=>item.currency==="BRL");
    const total=items.reduce((sum,item)=>sum+Math.max(0,Number(item.amount)||0),0);
    return items.sort((a,b)=>Number(b.amount)-Number(a.amount)).slice(0,5).map(item=>({
      ...item,
      share:total>0?Math.round((Math.max(0,Number(item.amount)||0)/total)*100):0,
    }));
  },[summary]);
  const accountOverview=useMemo(()=>(summary?.account_balances??[])
    .filter(item=>item.currency==="BRL"&&item.account_type!=="credit")
    .sort((a,b)=>Math.abs(Number(b.balance))-Math.abs(Number(a.balance)))
    .slice(0,4),[summary]);
  const maxAccountMagnitude=useMemo(()=>Math.max(1,...accountOverview.map(item=>Math.abs(Number(item.balance)||0))),[accountOverview]);
  const title=navigation.find(x=>x.id===section)?.label??"Início";

  if(!authReady)return <div className="auth-loading">Preparando seu espaço financeiro…</div>;
  if(authPanel==="reset")return <main className="auth-page"><div className="auth-card">
    <a className="brand auth-brand" href="/"><span className="brand-mark">s</span><span>SFI</span></a>
    <span className="eyebrow">SEGURANÇA DA SUA CONTA</span>
    <h1>Redefinir sua senha</h1>
    <p className="auth-intro">Escolha uma nova senha para voltar a acessar seu espaço financeiro.</p>
    <form onSubmit={submitPasswordReset} className="auth-form">
      <label htmlFor="reset-password">Nova senha</label><input id="reset-password" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={resetPassword} onChange={e=>setResetPassword(e.target.value)} placeholder="De 8 a 128 caracteres"/>
      <label htmlFor="reset-password-confirm">Confirmar nova senha</label><input id="reset-password-confirm" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={resetPasswordConfirm} onChange={e=>setResetPasswordConfirm(e.target.value)} placeholder="Digite a senha novamente"/>
      {recoveryError&&<p className="form-error" role="alert">{recoveryError}</p>}
      <button className="primary-button auth-submit" disabled={recoveryBusy}>{recoveryBusy?"Aguarde…":"Salvar nova senha"}</button>
    </form>
    <p className="auth-switch"><button type="button" onClick={()=>{setAuthPanel("credentials");setRecoveryError("");if(typeof window!=="undefined")window.history.replaceState({},"",window.location.pathname)}}>Voltar para entrar</button></p>
  </div></main>;
  if(!user&&authPanel==="forgot")return <main className="auth-page"><div className="auth-card">
    <a className="brand auth-brand" href="/"><span className="brand-mark">s</span><span>SFI</span></a>
    <span className="eyebrow">RECUPERAÇÃO DE ACESSO</span>
    <h1>Esqueceu sua senha?</h1>
    <p className="auth-intro">Informe seu e-mail. Se houver uma conta cadastrada, enviaremos um link para redefinir a senha.</p>
    <form onSubmit={submitForgotPassword} className="auth-form">
      <label htmlFor="forgot-email">E-mail</label><input id="forgot-email" type="email" autoComplete="email" required value={forgotEmail} onChange={e=>setForgotEmail(e.target.value)} placeholder="voce@exemplo.com"/>
      {recoveryError&&<p className="form-error" role="alert">{recoveryError}</p>}
      {recoveryMessage&&<p className="form-success" role="status">{recoveryMessage}</p>}
      <button className="primary-button auth-submit" disabled={recoveryBusy}>{recoveryBusy?"Aguarde…":"Enviar instruções"}</button>
    </form>
    <p className="auth-switch"><button type="button" onClick={()=>{setAuthPanel("credentials");setRecoveryError("");setRecoveryMessage("")}}>Voltar para entrar</button></p>
  </div></main>;
  if(!user)return <main className="auth-page"><div className="auth-card">
    <a className="brand auth-brand" href="/"><span className="brand-mark">s</span><span>SFI</span></a>
    <span className="eyebrow">SUA VIDA FINANCEIRA, COM CLAREZA</span>
    <h1>{authMode==="login"?"Que bom ter você de volta.":"Vamos começar?"}</h1>
    <p className="auth-intro">{authMode==="login"?"Entre para acompanhar e organizar seu dinheiro.":"Crie seu acesso para organizar suas contas e movimentações."}</p>
    <form onSubmit={submitAuth} className="auth-form">
      <label htmlFor="email">E-mail</label><input id="email" type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="voce@exemplo.com"/>
      <label htmlFor="password">Senha</label><div className="password-field"><input id="password" type={showAuthPassword?"text":"password"} autoComplete={authMode==="login"?"current-password":"new-password"} required minLength={8} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)} placeholder={authMode==="register"?"De 8 a 128 caracteres":"Sua senha"}/><button className="password-toggle" type="button" aria-controls="password" aria-pressed={showAuthPassword} aria-label={showAuthPassword?"Ocultar senha":"Mostrar senha"} onClick={()=>setShowAuthPassword(value=>!value)}>{showAuthPassword?"Ocultar":"Mostrar"}</button></div>
      <small className="field-hint">A senha deve ter entre 8 e 128 caracteres.</small>
      {authError&&<p className="form-error" role="alert">{authError}</p>}{authMessage&&<p className="form-success" role="status">{authMessage}</p>}
      <button className="primary-button auth-submit" disabled={authBusy}>{authBusy?"Aguarde…":authMode==="login"?"Entrar":"Criar minha conta"}</button>
      {authMode==="login"&&<p className="auth-switch"><button type="button" onClick={()=>{setForgotEmail(email);setAuthPanel("forgot");setRecoveryError("");setRecoveryMessage("")}}>Esqueci minha senha</button></p>}
    </form>
    <p className="auth-switch">{authMode==="login"?"Ainda não tem acesso?":"Já tem uma conta?"} <button onClick={()=>{setAuthMode(v=>v==="login"?"register":"login");setAuthPanel("credentials");setAuthError("")}}>{authMode==="login"?"Criar conta":"Entrar"}</button></p>
    <small className="auth-note">Seus dados financeiros são privados e vinculados à sua conta.</small>
  </div></main>;

  return <div className="app-frame">
    <aside className="sidebar" aria-label="Navegação principal">
      <a className="brand" href="/"><span className="brand-mark">s</span><span>SFI</span></a><span className="nav-caption">MENU</span>
      <nav className="nav-list">{navigation.map(item=><button key={item.id} className={section===item.id?"nav-item active":"nav-item"} onClick={()=>setSection(item.id)} aria-current={section===item.id?"page":undefined}><span className="nav-icon" aria-hidden="true">{item.icon}</span>{item.label}</button>)}</nav>
      <div className="sidebar-bottom"><div className="connection"><span className={"connection-dot "+(dataError?"offline":dataBusy?"syncing":"online")}/><span>{dataError?"Sem sincronização":dataBusy?"Sincronizando…":"Conta conectada"}</span></div>
        <button className="theme-button" onClick={()=>setTheme(v=>v==="light"?"dark":"light")}><span aria-hidden="true">{theme==="light"?"◐":"☼"}</span>Tema {theme==="light"?"escuro":"claro"}</button>
        <button className="theme-button" onClick={logout}><span aria-hidden="true">↪</span>Sair da conta</button>
      </div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div className="mobile-brand"><span className="brand-mark">s</span><strong>SFI</strong></div><div className="breadcrumb">Seu espaço financeiro <span>/</span><strong>{title}</strong></div>
        <div className="top-actions"><span className="user-email">{user.email}</span><button className="icon-button desktop-theme" aria-label="Alternar tema" onClick={()=>setTheme(v=>v==="light"?"dark":"light")}>{theme==="light"?"◐":"☼"}</button></div>
      </header>
      <div className="page-content">
        <section className="welcome"><div><span className="eyebrow">VISÃO GERAL</span><h1>{section==="inicio"?"Seu dinheiro, com mais clareza.":title}</h1><p>{section==="inicio"?"Acompanhe o que entra, o que sai e o que fica.":"Consulte e organize suas informações financeiras."}</p></div><label className="period-picker"><span>Período do relatório</span><select value={dashboardPeriod} onChange={event=>setDashboardPeriod(event.target.value)} aria-label="Selecionar período do relatório">{periodOptions.map(item=><option key={item.value} value={item.value}>{item.label}</option>)}</select></label></section>
        {dataError&&<div className="notice error" role="alert">{dataError}<button onClick={()=>void loadData()}>Tentar novamente</button></div>}
        {auxiliaryDataError&&<div className="notice" role="status">Os dados de planejamento e catálogo podem estar desatualizados: {auxiliaryDataError}<button onClick={()=>void loadAuxiliaryData()}>Tentar novamente</button></div>}
        {!auxiliaryDataError&&auxiliaryDataBusy&&<p className="muted" role="status">Atualizando listas de compras e catálogo…</p>}
        {section==="inicio"&&<>
          {accounts.length===0?<section className="empty-panel first-account-panel"><span className="empty-symbol">＋</span><h2>Vamos configurar sua primeira conta.</h2><p>Cadastre uma conta ou carteira para começar a registrar receitas, despesas e acompanhar seu saldo real.</p><div className="quick-actions"><button className="primary-button" onClick={()=>setAccountOpen(true)}>Criar primeira conta</button><button className="secondary-button" onClick={()=>setCategoryOpen(true)}>Criar categorias</button></div></section>:<>
          <section className="balance-panel"><div className="balance-copy"><span className="panel-label">SALDO DISPONÍVEL ATUAL · CONTAS EM R$</span>
            <div className="balance-line"><h2>{!summary?"—":showBalance?money(totalBalance):"R$ ••••••"}</h2><button className="balance-toggle" aria-label={showBalance?"Ocultar saldo":"Mostrar saldo"} onClick={()=>setShowBalance(v=>!v)}>{showBalance?"◉":"◎"}</button></div>
            <p>{!summary&&dataBusy?"Atualizando seus saldos…":"Saldo calculado a partir das suas contas e movimentações registradas."}</p>{nonBrlCashAccountCount>0&&<p className="balance-currency-note">{nonBrlCashAccountCount} {nonBrlCashAccountCount===1?"conta em outra moeda não entra":"contas em outras moedas não entram"} neste saldo em R$.</p>}</div><div className="balance-side" aria-label="Contexto do relatório"><div className="balance-side-item"><span>CONTAS NO SFI</span><strong>{accounts.length.toLocaleString("pt-BR")}</strong><small>Contas cadastradas</small></div><div className="balance-side-divider"/><div className="balance-side-item"><span>PERÍODO ANALISADO</span><strong>{selectedPeriodLabel}</strong><small>{reportingBasis==="historical"?"Visão histórica":"Visão ajustada"}</small></div></div></section>
          <div className="dashboard-action-strip" role="group" aria-label="Ações rápidas"><button className="primary-button" onClick={()=>{setFormType("expense");setFormError("");setFormOpen(true)}}>＋ Nova despesa</button><button className="secondary-button" onClick={()=>{setFormType("income");setFormError("");setFormOpen(true)}}>＋ Nova receita</button><button className="secondary-button" disabled={accounts.filter(item=>item.account_type!=="credit").length<2} title={accounts.filter(item=>item.account_type!=="credit").length<2?"Cadastre duas contas para transferir":"Transferir entre contas"} onClick={()=>setTransferOpen(true)}>↔ Transferir</button></div>
          <div className="section-heading"><div><span className="eyebrow">CRITÉRIO DO RELATÓRIO</span><h2>Como considerar os estornos</h2></div><div className="quick-actions" role="group" aria-label="Critério do relatório"><button type="button" className={reportingBasis==="historical"?"secondary-button":"text-action"} aria-pressed={reportingBasis==="historical"} onClick={()=>setReportingBasis("historical")}>Histórico</button><button type="button" className={reportingBasis==="adjusted"?"secondary-button":"text-action"} aria-pressed={reportingBasis==="adjusted"} onClick={()=>setReportingBasis("adjusted")}>Ajustado</button></div></div><p className="muted">{reportingBasis==="historical"?"Mostra cada movimentação no período em que aconteceu, inclusive o estorno.":"Recalcula o histórico removendo a movimentação original e seu estorno dos relatórios."}</p><section className="metric-grid" aria-label="Resumo do período"><article><span>Entradas no período</span><strong className="positive">{!summary?"—":totals?money(totals.income_total):money(0)}</strong></article><article><span>Saídas no período</span><strong className="negative">{!summary?"—":totals?money(totals.expense_total):money(0)}</strong></article><article><span>Resultado do período</span><strong>{!summary?"—":totals?money(totals.net_flow):money(0)}</strong></article></section>
          <section className="period-comparison" aria-label="Comparação com o período anterior"><div className="period-comparison-heading"><div><span className="eyebrow">EVOLUÇÃO</span><h2>Comparado ao mês anterior</h2><p>Variação dos totais em relação a {new Intl.DateTimeFormat("pt-BR",{month:"long",year:"numeric"}).format(new Date(Number(dashboardPeriod.slice(0,4)),Number(dashboardPeriod.slice(5,7))-2,1))}.</p></div><span className="comparison-basis">{reportingBasis==="historical"?"Visão histórica":"Visão ajustada"}</span></div><div className="comparison-grid">{([{label:"Entradas",current:totals?.income_total,previous:previousTotals?.income_total,inverse:false},{label:"Saídas",current:totals?.expense_total,previous:previousTotals?.expense_total,inverse:true},{label:"Resultado",current:totals?.net_flow,previous:previousTotals?.net_flow,inverse:false}] as const).map(item=>{const current=Number(item.current??0),previous=Number(item.previous??0),delta=current-previous,percent=previous===0?null:delta/Math.abs(previous)*100;const positive=item.inverse?delta<0:delta>0;return <article className="comparison-item" key={item.label}><span>{item.label}</span><strong>{item.current===undefined?"—":money(current)}</strong><small className={percent===null?"comparison-neutral":positive?"comparison-positive":"comparison-negative"}>{item.previous===undefined?"Comparação indisponível":percent===null?(delta===0?"Sem variação":"Sem base anterior"):(delta>0?"+":"")+percent.toLocaleString("pt-BR",{maximumFractionDigits:1})+"%"} <span>vs. anterior</span></small></article>})}</div><div className="comparison-visual" role="img" aria-label="Comparação visual dos valores atuais e do mês anterior"><div className="comparison-visual-heading"><strong>Volume por indicador</strong><span>Atual × mês anterior</span></div>{([{label:"Entradas",current:totals?.income_total,previous:previousTotals?.income_total},{label:"Saídas",current:totals?.expense_total,previous:previousTotals?.expense_total},{label:"Resultado",current:totals?.net_flow,previous:previousTotals?.net_flow}] as const).map(item=>{const current=Number(item.current??0),previous=Number(item.previous??0),scale=Math.max(Math.abs(current),Math.abs(previous),1);return <div className="comparison-visual-row" key={item.label}><div className="comparison-visual-label"><strong>{item.label}</strong><small>{money(current)} <span>·</span> {money(previous)}</small></div><div className="comparison-bars"><div className="comparison-bar-track"><span className="comparison-bar-current" style={{width:(Math.abs(current)/scale*100)+"%"}}/></div><div className="comparison-bar-track"><span className="comparison-bar-previous" style={{width:(Math.abs(previous)/scale*100)+"%"}}/></div></div></div>})}<div className="comparison-legend"><span><i className="current-key"/>Período selecionado</span><span><i className="previous-key"/>Mês anterior</span></div></div><p className="comparison-note">A variação compara os totais do mesmo critério de estorno nos dois períodos. Percentual não é exibido quando o período anterior não tem base de comparação.</p></section>
          <section className="upcoming-panel" aria-labelledby="upcoming-title"><div className="upcoming-heading"><div><span className="eyebrow">VISÃO DOS PRÓXIMOS 30 DIAS</span><h2 id="upcoming-title">Compromissos previstos</h2><p>Entradas e saídas estimadas a partir das suas recorrências ativas.</p></div><button className="text-action" onClick={()=>setSection("planejar")}>Ver planejamento →</button></div>{upcomingTotals.length>0&&<div className="upcoming-totals" aria-label="Totais previstos para os próximos 30 dias">{upcomingTotals.map(item=><article className="upcoming-total" key={item.currency}><span>{item.currency} · {item.count} {item.count===1?"compromisso":"compromissos"}</span><div><small>Entradas <strong className="positive">{money(item.income,item.currency)}</strong></small><small>Saídas <strong className="negative">{money(item.expense,item.currency)}</strong></small></div><strong className={Number(item.net)>=0?"positive":"negative"}>Saldo previsto {Number(item.net)>0?"+":""}{money(item.net,item.currency)}</strong></article>)}</div>}{upcomingOccurrences.length===0?<p className="upcoming-empty">Nenhuma recorrência prevista para os próximos 30 dias. Cadastre compromissos em Planejar para acompanhar o que vem pela frente.</p>:<div className="upcoming-list">{upcomingOccurrences.map((item,index)=><article className="upcoming-item" key={item.recurrence_id+"-"+item.due_date+"-"+index}><span className={item.transaction_type==="income"?"upcoming-type income":"upcoming-type expense"}>{item.transaction_type==="income"?"＋":"−"}</span><div className="upcoming-description"><strong>{item.description}</strong><small>{dateLabel(item.due_date+"T12:00:00")} · {item.account_name}</small></div><strong className={item.transaction_type==="income"?"amount positive":"amount negative"}>{item.transaction_type==="income"?"+":"−"}{money(item.amount,item.currency)}</strong></article>)}</div>}<p className="upcoming-disclaimer">Estimativas, não lançamentos confirmados. Os valores não alteram seus saldos.</p></section>
          {summary&&budgetTotals.length===0&&<section className="budget-empty-card" aria-labelledby="budget-empty-title"><div><span className="eyebrow">ORGANIZE SEUS LIMITES</span><h2 id="budget-empty-title">Dê um destino para cada parte do seu dinheiro.</h2><p>Crie seu primeiro orçamento para acompanhar os gastos por categoria e receber alertas antes de ultrapassar o limite.</p></div><button className="primary-button" onClick={()=>categories.length>0?(setBudgetError(""),setBudgetOpen(true)):(setCategoryOpen(true))}>{categories.length>0?"Criar orçamento":"Criar categoria primeiro"}</button></section>}
          {budgetTotals.length>0&&<section className="budget-overview" aria-labelledby="budget-overview-title"><div className="budget-overview-heading"><div><span className="eyebrow">CONTROLE DO MÊS</span><h2 id="budget-overview-title">Orçamento de {selectedPeriodLabel}</h2><p>Consolidado dos limites cadastrados para o período selecionado.</p></div><button className="text-action" onClick={()=>setSection("planejar")}>Gerenciar orçamentos →</button></div><div className="budget-overview-grid">{budgetTotals.map(item=><article className="budget-overview-card" key={item.currency}><div className="budget-overview-top"><span>{item.currency} · {item.count} {item.count===1?"categoria":"categorias"}</span><strong>{item.usage.toLocaleString("pt-BR",{maximumFractionDigits:0})}% utilizado</strong></div><div className="budget-overview-track" role="progressbar" aria-label={"Uso do orçamento em "+item.currency} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(100,Math.max(0,item.usage))}><span className={item.usage>=100?"over":item.usage>=80?"near":""} style={{width:Math.min(100,Math.max(0,item.usage))+"%"}}/></div><div className="budget-overview-values"><span>Limite <strong>{money(item.limit,item.currency)}</strong></span><span>Utilizado <strong>{money(item.spent,item.currency)}</strong></span><span>Disponível <strong className={item.remaining>=0?"positive":"negative"}>{money(item.remaining,item.currency)}</strong></span></div>{item.overLimit>0&&<small className="budget-overview-warning">{item.overLimit} {item.overLimit===1?"categoria ultrapassou":"categorias ultrapassaram"} o limite.</small>}</article>)}</div></section>}
          {attentionBudgets.length>0&&<section className="budget-attention" aria-labelledby="budget-attention-title"><div className="budget-attention-heading"><div><span className="eyebrow">ATENÇÃO AO ORÇAMENTO</span><h2 id="budget-attention-title">{attentionBudgets.length===1?"Um orçamento precisa de atenção":attentionBudgets.length+" orçamentos precisam de atenção"}</h2></div><button className="text-action" onClick={()=>setSection("planejar")}>Revisar →</button></div><div className="budget-attention-list">{attentionBudgets.map(item=><article className="budget-attention-item" key={item.id}><div><strong>{item.category_name}</strong><small>{item.status==="over_limit"?"Limite ultrapassado":"Limite atingido"} · {Number(item.usage_percent).toLocaleString("pt-BR",{maximumFractionDigits:0})}% utilizado</small></div><strong className={item.status==="over_limit"?"negative":"budget-warning"}>{item.status==="over_limit"?"Acima em "+money(Math.abs(Number(item.remaining_amount)),item.currency):"Restante "+money(item.remaining_amount,item.currency)}</strong></article>)}</div></section>}
          <section className="insight-grid" aria-label="Visão geral financeira">
            <article className="insight-card">
              <div className="insight-heading"><div><span className="eyebrow">PARA ONDE VAI</span><h3>Despesas por categoria</h3></div><span className="insight-period">{selectedPeriodLabel}</span></div>
              {spendingBreakdown.length===0?<p className="insight-empty">Registre despesas para visualizar como seus gastos se distribuem por categoria.</p>:<div className="spending-list">{spendingBreakdown.map(item=><div className="spending-item" key={item.category_id+"-"+item.currency}><div className="spending-label"><strong>{item.category_name}</strong><span>{money(item.amount,item.currency)}</span></div><div className="spending-track" role="progressbar" aria-label={"Participação de "+item.category_name} aria-valuemin={0} aria-valuemax={100} aria-valuenow={item.share}><span style={{width:item.share+"%"}}/></div><small>{item.share}% do total de despesas</small></div>)}</div>}
            </article>
            <article className="insight-card">
              <div className="insight-heading"><div><span className="eyebrow">SALDOS POR CONTA</span><h3>Onde está seu dinheiro</h3></div><span className="insight-period">Em R$</span></div>
              {accountOverview.length===0?<p className="insight-empty">Seus saldos aparecerão aqui depois que você cadastrar contas.</p>:<div className="account-overview">{accountOverview.map(item=>{const balance=Number(item.balance)||0;const width=Math.min(100,Math.round((Math.abs(balance)/maxAccountMagnitude)*100));return <div className="account-overview-item" key={item.account_id}><div className="account-overview-label"><div><strong>{item.name}</strong><small>{item.account_type==="checking"?"Conta corrente":item.account_type==="savings"?"Poupança":item.account_type==="cash"?"Dinheiro":item.account_type}</small></div><strong className={balance>=0?"positive":"negative"}>{money(item.balance,item.currency)}</strong></div><div className="account-track" aria-hidden="true"><span className={balance>=0?"positive-fill":"negative-fill"} style={{width:width+"%"}}/></div></div>})}</div>}
            </article>
          </section>
          {forecast&&upcomingOccurrences.length>0&&<section className="upcoming-preview" aria-labelledby="upcoming-preview-title"><div className="upcoming-preview-heading"><div><span className="eyebrow">PRÓXIMOS 30 DIAS</span><h2 id="upcoming-preview-title">O que vem pela frente</h2><p>Compromissos previstos a partir das suas recorrências ativas. Ainda não são lançamentos realizados.</p></div><button className="text-action" onClick={()=>setSection("planejar")}>Ver planejamento →</button></div><div className="upcoming-preview-list">{upcomingOccurrences.map((item,index)=><article className="upcoming-preview-item" key={item.recurrence_id+"-"+item.due_date+"-"+index}><span className={item.transaction_type==="income"?"transaction-icon income":"transaction-icon expense"} aria-hidden="true">{item.transaction_type==="income"?"＋":"−"}</span><div className="transaction-description"><strong>{item.description}</strong><small>{dateLabel(item.due_date+"T12:00:00")} · {item.account_name}</small></div><strong className={item.transaction_type==="income"?"amount positive":"amount negative"}>{item.transaction_type==="income"?"+":"−"}{money(item.amount,item.currency)}</strong></article>)}</div></section>}
          <div className="section-heading"><div><span className="eyebrow">ACOMPANHAMENTO</span><h2>Movimentações recentes</h2></div><button className="text-action" onClick={()=>setSection("movimentacoes")}>Ver todas →</button></div>
          <TransactionList items={transactions.slice(0,6)} allItems={transactions} accounts={accounts} categories={categories} busy={dataBusy} onReverse={reverseTransaction} onDetail={openTransactionDetails}/>
          <div className="quick-actions"><button className="primary-button" onClick={()=>{setFormType("expense");setFormOpen(true)}}>＋ Adicionar movimentação</button><button className="secondary-button" onClick={()=>setSection("planejar")}>Planejar meu mês</button></div>
          </>}
        </>}
        {section==="movimentacoes"&&<><div className="section-heading"><div><span className="eyebrow">SEU HISTÓRICO</span><h2>Todas as movimentações</h2><p>{transactionTotal} registros encontrados</p></div><div className="quick-actions"><button className="secondary-button" onClick={()=>setTransferOpen(true)}>Transferir entre contas</button><button className="primary-button" onClick={()=>setFormOpen(true)}>＋ Adicionar</button></div></div><FiscalDocumentsPanel accounts={accounts} categories={categories} onRefresh={loadData}/><section className="list-panel" aria-labelledby="csv-import-title"><div className="section-heading"><div><span className="eyebrow">IMPORTAÇÃO</span><h3 id="csv-import-title">Importar extrato CSV</h3><p className="muted">Use os UUIDs das contas e categorias cadastradas. Limite de 500 linhas e 1 MiB.</p></div></div><div className="quick-actions"><label className="filter-field" htmlFor="csv-import-file">Arquivo CSV<input id="csv-import-file" type="file" accept=".csv,text/csv" onChange={e=>{setCsvFile(e.target.files?.[0]??null);setCsvImportMessage("");setCsvImportError("");}}/></label><button className="primary-button" onClick={()=>void importTransactionsCsv()} disabled={!csvFile||csvImportBusy}>{csvImportBusy?"Importando…":"Importar movimentações"}</button></div>{csvImportMessage&&<p className="success-message" role="status">{csvImportMessage}</p>}{csvImportError&&<p className="form-error" role="alert">{csvImportError}</p>}</section><div className="movement-filters"><label className="search-field"><span>Buscar</span><input aria-label="Buscar movimentações" value={movementSearch} onChange={e=>setMovementSearch(e.target.value)} placeholder="Descrição da movimentação"/></label><label className="filter-field"><span>Tipo</span><select value={movementType} onChange={e=>setMovementType(e.target.value)}><option value="all">Todos</option><option value="income">Receitas</option><option value="expense">Despesas</option></select></label><label className="filter-field"><span>Conta</span><select value={movementAccount} onChange={e=>setMovementAccount(e.target.value)}><option value="all">Todas</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label><label className="filter-field"><span>Categoria</span><select value={movementCategory} onChange={e=>setMovementCategory(e.target.value)}><option value="all">Todas</option>{categories.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label className="filter-field"><span>Data inicial</span><input type="date" value={movementStartDate} onChange={e=>setMovementStartDate(e.target.value)}/></label><label className="filter-field"><span>Data final</span><input type="date" min={movementStartDate||undefined} value={movementEndDate} onChange={e=>setMovementEndDate(e.target.value)}/></label><label className="filter-field"><span>Valor mínimo (R$)</span><input inputMode="decimal" value={movementMinAmount} onChange={e=>setMovementMinAmount(e.target.value)} placeholder="0,00"/></label><label className="filter-field"><span>Valor máximo (R$)</span><input inputMode="decimal" value={movementMaxAmount} onChange={e=>setMovementMaxAmount(e.target.value)} placeholder="0,00"/></label></div><div className="quick-actions filter-actions"><button className="primary-button" onClick={()=>void applyMovementFilters()} disabled={loadingMore}>Aplicar filtros</button><button className="secondary-button" onClick={()=>void clearMovementFilters()} disabled={loadingMore}>Limpar filtros</button></div><div className="movement-result-summary" role="status" aria-live="polite"><span><strong>{dataBusy?"Atualizando histórico…":visibleTransactions.length}</strong>{dataBusy?"":` de ${transactionTotal} movimentações exibidas`}</span><span>{loadingMore?"Carregando mais registros…":hasMore?"Há mais registros disponíveis abaixo.":"Fim dos resultados carregados."}</span></div><TransactionList items={visibleTransactions} allItems={transactions} accounts={accounts} categories={categories} busy={dataBusy} onReverse={reverseTransaction} onDetail={openTransactionDetails}/>{!dataBusy&&visibleTransactions.length===0&&<p className="muted">{transactionTotal===0?"Nenhuma movimentação encontrada.":"Nenhuma movimentação corresponde aos filtros."}</p>}{hasMore&&<div className="load-more-row"><button className="secondary-button" onClick={()=>void loadMoreTransactions()} disabled={loadingMore}>{loadingMore?"Carregando…":"Carregar mais movimentações"}</button></div>}<div className="section-heading planning-subheading"><div><span className="eyebrow">ENTRE SUAS CONTAS</span><h2>Transferências</h2></div></div>{transfers.length===0?<section className="empty-panel compact-empty"><p>Nenhuma transferência registrada.</p></section>:<section className="list-panel">{transfers.map(item=><article className="transaction-row" key={item.id}><span className="transaction-icon">↔</span><div className="transaction-description"><strong>{item.description}</strong><small>{accounts.find(a=>a.id===item.source_account_id)?.name||"Origem"} → {accounts.find(a=>a.id===item.destination_account_id)?.name||"Destino"} · {dateLabel(item.occurred_at)}</small></div><strong className="amount">{money(item.amount,item.currency)}</strong><button className="text-action recurrence-toggle" disabled={item.is_reversed} onClick={()=>void reverseTransfer(item)}>{item.is_reversed?"Desfeita":"Desfazer"}</button></article>)}</section>}</>}
        {section==="cartoes"&&<CreditCardsPanel accounts={accounts} categories={categories} onRefresh={loadData}/>}
        {section==="patrimonio"&&<WealthPanel accounts={accounts} onRefresh={loadData}/>}
        {section==="reconciliacao"&&<ReconciliationPanel accounts={accounts}/> }
        {section==="economia"&&<EconomyPanel/>}
        {section==="planejar"&&<><div className="section-heading"><div><span className="eyebrow">ORGANIZAÇÃO DO PERÍODO</span><h2>Orçamentos por categoria</h2><p>Acompanhe quanto planejou gastar e quanto já foi utilizado.</p></div><button className="primary-button" onClick={()=>setBudgetOpen(true)}>＋ Criar orçamento</button></div><section className="planning-overview" aria-label="Resumo do planejamento"><article className="planning-overview-card"><div><span className="eyebrow">ORÇAMENTO DO PERÍODO</span><h3>{selectedPeriodLabel}</h3><p>Limites e despesas confirmadas nas categorias cadastradas.</p></div>{budgetTotals.length===0?<p className="muted">Nenhum orçamento configurado para este período.</p>:<div className="planning-overview-values">{budgetTotals.map(item=><div className="planning-overview-currency" key={item.currency}><strong>{item.currency} · {item.count} {item.count===1?"categoria":"categorias"}</strong><span>Limite <b>{money(item.limit,item.currency)}</b></span><span>Utilizado <b>{money(item.spent,item.currency)}</b></span><span>Restante <b className={item.remaining>=0?"positive":"negative"}>{money(item.remaining,item.currency)}</b></span>{item.overLimit>0&&<small className="negative">{item.overLimit} categoria(s) acima do limite</small>}</div>)}</div>}</article><article className="planning-overview-card"><div><span className="eyebrow">PRÓXIMOS 30 DIAS</span><h3>Compromissos recorrentes</h3><p>Estimativas calculadas a partir das recorrências ativas.</p></div>{upcomingTotals.length===0?<p className="muted">Nenhum compromisso previsto neste intervalo.</p>:<div className="planning-overview-values">{upcomingTotals.map(item=><div className="planning-overview-currency" key={item.currency}><strong>{item.currency} · {item.count} {item.count===1?"compromisso":"compromissos"}</strong><span>Entradas <b className="positive">{money(item.income,item.currency)}</b></span><span>Saídas <b className="negative">{money(item.expense,item.currency)}</b></span><span>Resultado previsto <b className={Number(item.net)>=0?"positive":"negative"}>{money(item.net,item.currency)}</b></span></div>)}</div>}<small className="planning-overview-disclaimer">Previsões não são lançamentos confirmados e não alteram o saldo disponível.</small></article></section>{budgets.length===0?<section className="empty-panel"><span className="empty-symbol">▤</span><h2>Seu planejamento começa aqui.</h2><p>Crie um limite para uma categoria de despesa e acompanhe o valor restante no período selecionado.</p></section>:<section className="budget-grid">{budgets.map(b=><article className="budget-card" key={b.id}><div className="budget-card-heading"><strong>{b.category_name}</strong><span className={b.status==="over_limit"?"budget-status over":b.status==="reached_limit"?"budget-status reached":"budget-status"}>{b.status==="over_limit"?"Acima do limite":b.status==="reached_limit"?"Limite atingido":"Dentro do limite"}</span></div><strong className="budget-remaining">{money(b.remaining_amount,b.currency)}</strong><span className="muted">restantes de {money(b.limit_amount,b.currency)}</span><div className="budget-track" role="progressbar" aria-label={"Uso do orçamento de "+b.category_name} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(100,Number(b.usage_percent))}><span style={{width:Math.min(100,Math.max(0,Number(b.usage_percent)))+"%"}}/></div><div className="budget-card-footer"><span>Usado: {money(b.spent_amount,b.currency)}</span><strong>{Number(b.usage_percent).toLocaleString("pt-BR",{maximumFractionDigits:0})}%</strong></div><div className="budget-card-actions"><button className="text-action" onClick={()=>{setManagementError("");setManagementTarget({kind:"budget",id:b.id,title:"Editar orçamento",label:"Limite mensal (R$)",value:b.limit_amount})}}>Editar limite</button><button className="text-action danger-action" onClick={()=>void deleteManaged("budget",b.id,b.category_name)}>Excluir</button></div></article>)}</section>}<div className="section-heading planning-subheading"><div><span className="eyebrow">PLANEJAMENTO DE COMPRAS</span><h2>Listas de compras</h2><p>Compare o que planejou com o valor realmente pago.</p></div></div>
          <form className="shopping-create-form" onSubmit={createShoppingList}><label>Nova lista<input value={shoppingListName} onChange={e=>setShoppingListName(e.target.value)} maxLength={100} placeholder="Ex.: Mercado da semana"/></label><label>Orçamento limite (opcional)<input value={shoppingListBudget} onChange={e=>setShoppingListBudget(e.target.value)} inputMode="decimal" placeholder="Ex.: 500,00"/></label><button className="primary-button" type="submit" disabled={shoppingBusy}>＋ Criar lista</button></form>
          {shoppingError&&<p className="form-error" role="alert">{shoppingError}</p>}
          {shoppingLists.length===0?<section className="empty-panel compact-empty"><p>Crie sua primeira lista para planejar quantidades e estimar o custo das compras.</p></section>:<>
            <label className="shopping-account">Conta para registrar compras<select value={shoppingAccount} onChange={e=>setShoppingAccount(e.target.value)}><option value="">Selecione uma conta</option>{accounts.map(a=><option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}</select></label>
            <section className="shopping-list-grid">{shoppingLists.map(list=><article className="shopping-card" key={list.id}>
              <header className="shopping-card-header"><div><h3>{list.name}</h3><span>{list.items.length} {list.items.length===1?"item":"itens"} · {list.completed_items} concluídos</span></div><button className="text-action" type="button" onClick={()=>void deleteShoppingList(list)} disabled={shoppingBusy}>Excluir lista</button></header>
              <div className="shopping-totals"><div><span>Planejado</span><strong>{money(list.estimated_total)}</strong></div><div><span>Realizado</span><strong>{money(list.actual_total)}</strong></div><div><span>Diferença</span><strong className={Number(list.actual_total)>Number(list.estimated_total)?"negative":"positive"}>{money(Number(list.estimated_total)-Number(list.actual_total))}</strong></div><div><span>Saldo do orçamento · limite {list.budget_limit?money(list.budget_limit):"não definido"} · previsão {money(list.projected_total)}</span><strong className={list.is_over_budget?"negative":"positive"}>{list.budget_remaining===null?"—":money(list.budget_remaining)}</strong></div></div>
              <form className="shopping-budget-form" onSubmit={e=>{e.preventDefault();void saveShoppingBudget(list.id)}}><label>Orçamento da lista<input value={shoppingBudgetDrafts[list.id]??""} onChange={e=>setShoppingBudgetDrafts(current=>({...current,[list.id]:e.target.value}))} inputMode="decimal" placeholder="Sem limite"/></label><button className="secondary-button" type="submit" disabled={shoppingBusy}>Salvar orçamento</button>{list.is_over_budget&&<small className="negative">A previsão ultrapassa o orçamento em {money(Math.abs(Number(list.budget_remaining||0)))}.</small>}</form>
              {list.items.length===0?<p className="muted">Adicione produtos para começar a planejar.</p>:<div className="shopping-items">{list.items.map(item=><div className="shopping-item" key={item.id}>
                <div className="shopping-item-info"><strong>{item.name}</strong><small>{item.quantity} × {item.catalog_variant_id?(catalogProducts.find(product=>product.id===item.catalog_product_id)?.variants.find(variant=>variant.id===item.catalog_variant_id)?.variant_name||"embalagem"):"un."} · {item.estimated_unit_price?money(item.estimated_unit_price)+" / embalagem":"Sem estimativa"}</small>
                {item.target_unit_price!==null&&<small className={item.estimated_unit_price&&Number(item.estimated_unit_price)>Number(item.target_unit_price)?"negative":"positive"}>Meta: {money(item.target_unit_price)} / embalagem · {item.estimated_unit_price?(Number(item.estimated_unit_price)>Number(item.target_unit_price)?"Acima do alvo em "+money(Number(item.estimated_unit_price)-Number(item.target_unit_price)):"Dentro do alvo"):"Aguardando estimativa"}</small>}</div>
                {item.is_completed?<div className="shopping-completed"><span>Compra registrada</span><strong>{money(item.actual_total||"0")}</strong></div>:<div className="shopping-item-actions"><input aria-label={"Valor pago por "+item.name} inputMode="decimal" placeholder="Valor pago" value={shoppingActualValues[item.id]||""} onChange={e=>setShoppingActualValues(current=>({...current,[item.id]:e.target.value}))}/><button className="text-action" type="button" disabled={shoppingBusy||!shoppingAccount} onClick={()=>void completeShoppingItem(item)}>Concluir e lançar</button><button className="text-action danger-action" type="button" disabled={shoppingBusy} onClick={()=>void deleteShoppingItem(item)}>Remover</button></div>}
              </div>)}</div>}
              <form className="shopping-item-form" onSubmit={e=>void addShoppingItem(e,list.id)}>
                <label>Vincular ao catálogo<select value={shoppingCatalogProduct} onChange={e=>selectShoppingCatalogProduct(e.target.value)}><option value="">Item livre (sem vínculo)</option>{catalogProducts.map(product=><option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
                <label>Apresentação<select value={shoppingCatalogVariant} onChange={e=>void selectShoppingCatalogVariant(e.target.value)} disabled={!shoppingCatalogProduct}><option value="">Selecione a apresentação</option>{catalogProducts.find(product=>product.id===shoppingCatalogProduct)?.variants.filter(variant=>variant.is_active).map(variant=><option key={variant.id} value={variant.id}>{variant.variant_name} · {variant.package_quantity} {variant.package_unit}</option>)}</select></label>
                <label>Nome do item<input value={shoppingItemName} onChange={e=>setShoppingItemName(e.target.value)} maxLength={120} placeholder="Nome do item" required/></label>
                <label>Quantidade de embalagens<input value={shoppingQuantity} onChange={e=>setShoppingQuantity(e.target.value)} inputMode="decimal" placeholder="1" required/></label>
                <label>Preço estimado por embalagem<input value={shoppingEstimate} onChange={e=>setShoppingEstimate(e.target.value)} inputMode="decimal" placeholder="Estimativa"/></label>
                <label>Preço-alvo por embalagem<input value={shoppingTargetPrice} onChange={e=>setShoppingTargetPrice(e.target.value)} inputMode="decimal" placeholder="Meta opcional"/></label>
                {(shoppingSuggestionBusy||shoppingPriceHint)&&<small className="shopping-price-hint" role="status">{shoppingSuggestionBusy?"Consultando histórico...":shoppingPriceHint}</small>}
                <label>Categoria<select value={shoppingCategory} onChange={e=>setShoppingCategory(e.target.value)}><option value="">Sem categoria</option>{categories.filter(c=>c.category_type==="expense").map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
                <button className="secondary-button" type="submit" disabled={shoppingBusy||Boolean(shoppingEditingItem&&shoppingEditingItem.shopping_list_id!==list.id)}>{shoppingEditingItem?.shopping_list_id===list.id?"Salvar alterações":"Adicionar item"}</button>{shoppingEditingItem?.shopping_list_id===list.id&&<button className="text-action" type="button" onClick={()=>{setShoppingEditingItem(null);setShoppingItemName("");setShoppingQuantity("1");setShoppingEstimate("");setShoppingCategory("")}}>Cancelar edição</button>}
              </form>
            </article>)}</section>
          </>}
          <PantryPanel/><CatalogPanel/><div className="section-heading planning-subheading"><div><span className="eyebrow">COMPROMISSOS FUTUROS</span><h2>Recorrências</h2><p>Registre pagamentos e recebimentos que se repetem.</p></div><button className="secondary-button" onClick={()=>setRecurrenceOpen(true)}>＋ Nova recorrência</button></div>{recurrences.length===0?<section className="empty-panel compact-empty"><p>Você ainda não cadastrou compromissos recorrentes.</p></section>:<section className="list-panel">{recurrences.map(item=><article className="transaction-row" key={item.id}><span className={item.transaction_type==="income"?"transaction-icon income":"transaction-icon expense"}>{item.transaction_type==="income"?"＋":"−"}</span><div className="transaction-description"><strong>{item.description}</strong><small>{item.frequency==="weekly"?"Semanal":item.frequency==="monthly"?"Mensal":"Anual"} · {accounts.find(a=>a.id===item.account_id)?.name||"Conta"} · {item.is_active?"Ativa":"Pausada"}</small></div><strong className={item.transaction_type==="income"?"amount positive":"amount negative"}>{money(item.amount,item.currency)}</strong><button className="text-action recurrence-toggle" onClick={()=>void toggleRecurrence(item)}>{item.is_active?"Pausar":"Retomar"}</button></article>)}</section>}<div className="section-heading planning-subheading"><div><span className="eyebrow">PRÓXIMOS 30 DIAS</span><h2>Previsão de fluxo</h2></div></div>{forecast&&<><section className="forecast-total-grid" aria-label="Totais previstos por moeda">{upcomingTotals.map(item=><article className="forecast-total-card" key={item.currency}><div><span>{item.currency} · {item.count} {item.count===1?"compromisso":"compromissos"}</span><strong className={Number(item.net)>=0?"positive":"negative"}>{money(item.net,item.currency)}</strong><small>Resultado estimado</small></div><dl><div><dt>Entradas</dt><dd className="positive">{money(item.income,item.currency)}</dd></div><div><dt>Saídas</dt><dd className="negative">{money(item.expense,item.currency)}</dd></div></dl></article>)}</section>{forecast.occurrences.length===0?<section className="empty-panel compact-empty"><p>Cadastre uma recorrência para visualizar compromissos futuros. Esta previsão não é garantia de saldo.</p></section>:<section className="list-panel">{forecast.occurrences.slice(0,12).map((item,index)=><article className="transaction-row" key={item.recurrence_id+"-"+item.due_date+"-"+index}><span className={item.transaction_type==="income"?"transaction-icon income":"transaction-icon expense"}>{item.transaction_type==="income"?"＋":"−"}</span><div className="transaction-description"><strong>{item.description}</strong><small>{dateLabel(item.due_date+"T12:00:00")} · {item.account_name}</small></div><strong className={item.transaction_type==="income"?"amount positive":"amount negative"}>{money(item.amount,item.currency)}</strong></article>)}</section>}</>}<p className="muted planning-note">Orçamentos refletem despesas registradas. Previsões são estimativas baseadas em recorrências ativas, não movimentações já realizadas. Listas de compras registram despesas reais ao concluir itens; os totais comparam estimativas e valores pagos.</p></>}
        {section==="perfil"&&<section className="profile-grid"><article className="feature-card"><span className="eyebrow">SUA CONTA</span><h3>{user.email}</h3><p>Conta criada em {dateLabel(user.created_at)}.</p><button onClick={logout}>Sair da conta →</button></article><article className="feature-card"><span className="eyebrow">CONTAS FINANCEIRAS</span><h3>{accounts.length} {accounts.length===1?"conta cadastrada":"contas cadastradas"}</h3><div className="management-list">{accounts.length===0?<p>Nenhuma conta cadastrada ainda.</p>:accounts.map(a=><div key={a.id}><span>{a.name}</span><button onClick={()=>{setManagementError("");setManagementTarget({kind:"account",id:a.id,title:"Renomear conta",label:"Nome da conta",value:a.name})}}>Renomear</button><button className="danger-action" onClick={()=>void deleteManaged("account",a.id,a.name)}>Excluir</button></div>)}</div><button onClick={()=>setAccountOpen(true)}>＋ Cadastrar conta</button></article><article className="feature-card"><span className="eyebrow">CATEGORIAS</span><h3>{categories.length} categorias</h3><div className="management-list">{categories.length===0?<p>Crie categorias para classificar receitas e despesas.</p>:categories.map(c=><div key={c.id}><span>{c.name} · {c.category_type==="income"?"Receita":"Despesa"}</span><button onClick={()=>{setManagementError("");setManagementTarget({kind:"category",id:c.id,title:"Renomear categoria",label:"Nome da categoria",value:c.name})}}>Renomear</button><button className="danger-action" onClick={()=>void deleteManaged("category",c.id,c.name)}>Excluir</button></div>)}</div><button onClick={()=>setCategoryOpen(true)}>＋ Criar categoria</button></article><article className="feature-card"><span className="eyebrow">SEGURANÇA</span><h3>Proteja seu acesso</h3><p>Atualize sua senha sempre que precisar.</p><button onClick={()=>setPasswordOpen(true)}>Alterar senha →</button></article></section>}
        <footer className="page-footer"><span>SFI · Sistema Financeiro Inteligente</span><span>{dataError?"Não foi possível sincronizar":dataBusy?"Atualizando dados…":"Dados sincronizados com a API"}</span></footer>
      </div>
    </main>
    <nav className="mobile-nav" aria-label="Navegação principal">
      {navigation.slice(0,4).map(item=><button key={item.id} className={section===item.id?"mobile-nav-item active":"mobile-nav-item"} onClick={()=>{setSection(item.id);setMobileMoreOpen(false)}} aria-current={section===item.id?"page":undefined}><span aria-hidden="true">{item.icon}</span><small>{item.label}</small></button>)}
      <div className="mobile-nav-more" ref={mobileMoreRef}>
        <button type="button" className={navigation.slice(4).some(item=>item.id===section)?"mobile-nav-item active":"mobile-nav-item"} aria-haspopup="true" aria-expanded={mobileMoreOpen} aria-controls="mobile-more-menu" onClick={()=>setMobileMoreOpen(value=>!value)}><span aria-hidden="true">···</span><small>Mais</small></button>
        {mobileMoreOpen&&<div className="mobile-more-menu" id="mobile-more-menu" role="menu" aria-label="Mais áreas" onKeyDown={event=>{if(!["ArrowDown","ArrowUp","Home","End"].includes(event.key))return;event.preventDefault();const items=Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="menuitem"]'));const current=items.indexOf(document.activeElement as HTMLButtonElement);const next=event.key==="Home"?0:event.key==="End"?items.length-1:(current+(event.key==="ArrowDown"?1:-1)+items.length)%items.length;items[next]?.focus()}}>{navigation.slice(4).map(item=><button type="button" key={item.id} className={section===item.id?"mobile-more-item active":"mobile-more-item"} role="menuitem" onClick={()=>{setSection(item.id);setMobileMoreOpen(false)}} aria-current={section===item.id?"page":undefined}><span aria-hidden="true">{item.icon}</span>{item.label}</button>)}</div>}
      </div>
    </nav>
    {accountOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setAccountOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="account-title"><div className="modal-heading"><div><span className="eyebrow">PERFIL FINANCEIRO</span><h2 id="account-title">Cadastrar conta</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setAccountOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitAccount}><label htmlFor="account-name">Nome da conta</label><input id="account-name" required maxLength={80} value={accountName} onChange={e=>setAccountName(e.target.value)} placeholder="Ex.: Conta principal"/><label htmlFor="account-type">Tipo de conta</label><select id="account-type" value={accountType} onChange={e=>setAccountType(e.target.value)}><option value="checking">Conta corrente</option><option value="savings">Poupança</option><option value="cash">Dinheiro</option><option value="credit">Cartão de crédito</option></select><label htmlFor="opening-balance">Saldo inicial (R$)</label><input id="opening-balance" inputMode="decimal" value={openingBalance} onChange={e=>setOpeningBalance(e.target.value)}/>{accountError&&<p className="form-error" role="alert">{accountError}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setAccountOpen(false)}>Cancelar</button><button className="primary-button" disabled={accountSaving}>{accountSaving?"Salvando…":"Salvar conta"}</button></div></form></section></div>}
    {transferOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setTransferOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="transfer-title"><div className="modal-heading"><div><span className="eyebrow">ENTRE SUAS CONTAS</span><h2 id="transfer-title">Nova transferência</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setTransferOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitTransfer}><label htmlFor="transfer-source">Conta de origem</label><select id="transfer-source" required value={transferSource} onChange={e=>setTransferSource(e.target.value)}><option value="">Selecione</option>{accounts.filter(a=>a.account_type!=="credit").map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select><label htmlFor="transfer-destination">Conta de destino</label><select id="transfer-destination" required value={transferDestination} onChange={e=>setTransferDestination(e.target.value)}><option value="">Selecione</option>{accounts.filter(a=>a.account_type!=="credit"&&a.id!==transferSource).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select><label htmlFor="transfer-amount">Valor (R$)</label><input id="transfer-amount" inputMode="decimal" required value={transferAmount} onChange={e=>setTransferAmount(e.target.value)} placeholder="0,00"/><label htmlFor="transfer-description">Descrição</label><input id="transfer-description" required maxLength={160} value={transferDescription} onChange={e=>setTransferDescription(e.target.value)} placeholder="Ex.: Reserva mensal"/>{transferError&&<p className="form-error" role="alert">{transferError}</p>}{accounts.filter(a=>a.account_type!=="credit").length<2&&<p className="field-hint">Cadastre pelo menos duas contas que não sejam cartão de crédito.</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setTransferOpen(false)}>Cancelar</button><button className="primary-button" disabled={transferSaving||accounts.filter(a=>a.account_type!=="credit").length<2}>{transferSaving?"Transferindo…":"Confirmar transferência"}</button></div></form></section></div>}
    {recurrenceOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setRecurrenceOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="recurrence-title"><div className="modal-heading"><div><span className="eyebrow">PLANEJAMENTO</span><h2 id="recurrence-title">Nova recorrência</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setRecurrenceOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitRecurrence}><label>Tipo</label><div className="type-switch"><button type="button" className={recurrenceType==="expense"?"selected":""} onClick={()=>setRecurrenceType("expense")}>Despesa</button><button type="button" className={recurrenceType==="income"?"selected":""} onClick={()=>setRecurrenceType("income")}>Receita</button></div><label htmlFor="recurrence-amount">Valor (R$)</label><input id="recurrence-amount" inputMode="decimal" required value={recurrenceAmount} onChange={e=>setRecurrenceAmount(e.target.value)} placeholder="0,00"/><label htmlFor="recurrence-description">Descrição</label><input id="recurrence-description" required maxLength={160} value={recurrenceDescription} onChange={e=>setRecurrenceDescription(e.target.value)} placeholder="Ex.: aluguel, salário…"/><label htmlFor="recurrence-account">Conta</label><select id="recurrence-account" required value={recurrenceAccount} onChange={e=>setRecurrenceAccount(e.target.value)}><option value="">Selecione uma conta</option>{accounts.filter(a=>!(a.account_type==="credit"&&recurrenceType==="income")).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select><label htmlFor="recurrence-category">Categoria (opcional)</label><select id="recurrence-category" value={recurrenceCategory} onChange={e=>setRecurrenceCategory(e.target.value)}><option value="">Sem categoria</option>{categories.filter(c=>c.category_type===recurrenceType).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select><label htmlFor="recurrence-frequency">Frequência</label><select id="recurrence-frequency" value={recurrenceFrequency} onChange={e=>setRecurrenceFrequency(e.target.value as "weekly"|"monthly"|"yearly")}><option value="weekly">Semanal</option><option value="monthly">Mensal</option><option value="yearly">Anual</option></select><label htmlFor="recurrence-start">Começa em</label><input id="recurrence-start" type="date" required value={recurrenceStart} onChange={e=>setRecurrenceStart(e.target.value)}/>{recurrenceError&&<p className="form-error" role="alert">{recurrenceError}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setRecurrenceOpen(false)}>Cancelar</button><button className="primary-button" disabled={recurrenceSaving||accounts.length===0}>{recurrenceSaving?"Salvando…":"Criar recorrência"}</button></div></form></section></div>}
    {passwordOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setPasswordOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="password-title"><div className="modal-heading"><div><span className="eyebrow">SEGURANÇA DA CONTA</span><h2 id="password-title">Alterar senha</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setPasswordOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitPasswordChange}><label htmlFor="current-password">Senha atual</label><input id="current-password" type="password" autoComplete="current-password" minLength={8} maxLength={128} required value={currentPassword} onChange={e=>setCurrentPassword(e.target.value)}/><label htmlFor="new-password">Nova senha</label><input id="new-password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required value={newPassword} onChange={e=>setNewPassword(e.target.value)}/><small className="field-hint">Use de 8 a 128 caracteres. Após a alteração, será necessário entrar novamente.</small>{passwordError&&<p className="form-error" role="alert">{passwordError}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setPasswordOpen(false)}>Cancelar</button><button className="primary-button" disabled={passwordSaving}>{passwordSaving?"Atualizando…":"Atualizar senha"}</button></div></form></section></div>}
    {categoryOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setCategoryOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="category-title"><div className="modal-heading"><div><span className="eyebrow">ORGANIZAÇÃO</span><h2 id="category-title">Criar categoria</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setCategoryOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitCategory}><label htmlFor="category-name">Nome da categoria</label><input id="category-name" required maxLength={60} value={categoryName} onChange={e=>setCategoryName(e.target.value)} placeholder="Ex.: Alimentação"/><label htmlFor="category-type">Tipo</label><select id="category-type" value={categoryType} onChange={e=>setCategoryType(e.target.value as "income"|"expense")}><option value="expense">Despesa</option><option value="income">Receita</option></select>{categoryError&&<p className="form-error" role="alert">{categoryError}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setCategoryOpen(false)}>Cancelar</button><button className="primary-button" disabled={categorySaving}>{categorySaving?"Salvando…":"Salvar categoria"}</button></div></form></section></div>}
    {budgetOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setBudgetOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="budget-title"><div className="modal-heading"><div><span className="eyebrow">PLANEJAMENTO MENSAL</span><h2 id="budget-title">Criar orçamento</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setBudgetOpen(false)}>×</button></div><form className="transaction-form" onSubmit={submitBudget}><label htmlFor="budget-category">Categoria de despesa</label><select id="budget-category" required value={budgetCategory} onChange={e=>setBudgetCategory(e.target.value)}><option value="">Selecione uma categoria</option>{categories.filter(c=>c.category_type==="expense").map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select><label htmlFor="budget-limit">Limite mensal (R$)</label><input id="budget-limit" inputMode="decimal" required value={budgetLimit} onChange={e=>setBudgetLimit(e.target.value)} placeholder="0,00"/>{budgetError&&<p className="form-error" role="alert">{budgetError}</p>}{categories.every(c=>c.category_type!=="expense")&&<p className="field-hint">Cadastre uma categoria de despesa no seu perfil antes de criar um orçamento.</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setBudgetOpen(false)}>Cancelar</button><button className="primary-button" disabled={budgetSaving||categories.every(c=>c.category_type!=="expense")}>{budgetSaving?"Salvando…":"Salvar orçamento"}</button></div></form></section></div>}
    {managementTarget&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget&&!managementBusy){setManagementTarget(null);setManagementError("")}}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="management-title"><div className="modal-heading"><div><span className="eyebrow">GERENCIAR REGISTRO</span><h2 id="management-title">{managementTarget.title}</h2></div><button className="icon-button" aria-label="Fechar" disabled={managementBusy} onClick={()=>{setManagementTarget(null);setManagementError("")}}>×</button></div><form className="transaction-form" onSubmit={saveManagement}><label htmlFor="management-value">{managementTarget.label}</label><input id="management-value" required inputMode={managementTarget.kind==="budget"?"decimal":"text"} value={managementTarget.value} onChange={e=>setManagementTarget(current=>current?{...current,value:e.target.value}:current)}/>{managementError&&<p className="form-error" role="alert">{managementError}</p>}<div className="modal-actions"><button type="button" className="secondary-button" disabled={managementBusy} onClick={()=>{setManagementTarget(null);setManagementError("")}}>Cancelar</button><button className="primary-button" disabled={managementBusy}>{managementBusy?"Salvando…":"Salvar alteração"}</button></div></form></section></div>}{detailTransaction&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget){setDetailTransaction(null);setDetailError("")}}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="transaction-detail-title"><div className="modal-heading"><div><span className="eyebrow">HISTÓRICO FINANCEIRO</span><h2 id="transaction-detail-title">Detalhes da movimentação</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>{setDetailTransaction(null);setDetailError("")}}>×</button></div>{detailBusy?<p className="muted">Carregando detalhes…</p>:<div className="transaction-detail-content"><strong className={detailTransaction.transaction_type==="income"?"amount positive":"amount negative"}>{detailTransaction.transaction_type==="income"?"+":"−"}{money(detailTransaction.amount,detailTransaction.currency)}</strong><h3>{detailTransaction.description}</h3><dl><div><dt>Tipo</dt><dd>{detailTransaction.transaction_type==="income"?"Receita":"Despesa"}</dd></div><div><dt>Conta</dt><dd>{accounts.find(a=>a.id===detailTransaction.account_id)?.name||"Conta"}</dd></div><div><dt>Categoria</dt><dd>{categories.find(c=>c.id===detailTransaction.category_id)?.name||"Sem categoria"}</dd></div><div><dt>Data</dt><dd>{dateLabel(detailTransaction.occurred_at)}</dd></div><div><dt>Criada em</dt><dd>{dateLabel(detailTransaction.created_at)}</dd></div><div><dt>Identificador</dt><dd>{detailTransaction.id}</dd></div>{detailTransaction.transfer_id&&<div><dt>Transferência</dt><dd>Movimentação interna</dd></div>}{detailTransaction.reversal_of_transaction_id&&<div><dt>Estorno</dt><dd>Compensação de outra movimentação</dd></div>}</dl>{detailError&&<p className="form-error" role="alert">{detailError}</p>}</div>}<div className="modal-actions"><button className="secondary-button" onClick={()=>{setDetailTransaction(null);setDetailError("")}}>Fechar</button></div></section></div>}{formOpen&&<div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setFormOpen(false)}}><section className="transaction-modal" role="dialog" aria-modal="true" aria-labelledby="transaction-title">
      <div className="modal-heading"><div><span className="eyebrow">NOVA MOVIMENTAÇÃO</span><h2 id="transaction-title">Adicionar lançamento</h2></div><button className="icon-button" aria-label="Fechar" onClick={()=>setFormOpen(false)}>×</button></div>
      <form className="transaction-form" onSubmit={submitTransaction}>
        <label>Tipo</label><div className="type-switch"><button type="button" className={formType==="expense"?"selected":""} onClick={()=>setFormType("expense")}>Despesa</button><button type="button" className={formType==="income"?"selected":""} onClick={()=>setFormType("income")}>Receita</button></div>
        <label htmlFor="amount">Valor (R$)</label><input id="amount" inputMode="decimal" required value={amount} onChange={e=>setAmount(e.target.value)} placeholder="0,00"/>
        <label htmlFor="description">Descrição</label><input id="description" required maxLength={160} value={description} onChange={e=>setDescription(e.target.value)} placeholder="Ex.: mercado, salário…"/><label htmlFor="occurred-at">Data e hora</label><input id="occurred-at" type="datetime-local" required value={occurredAt} onChange={e=>setOccurredAt(e.target.value)}/>
        <label htmlFor="account">Conta</label><select id="account" required value={accountId} onChange={e=>setAccountId(e.target.value)}><option value="">Selecione uma conta</option>{accounts.filter(a=>!(a.account_type==="credit"&&formType==="income")).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select>
        <label htmlFor="category">Categoria (opcional)</label><select id="category" value={categoryId} onChange={e=>setCategoryId(e.target.value)}><option value="">Sem categoria</option>{categories.filter(c=>c.category_type===formType).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select>
        {accounts.length===0&&<p className="form-error">Você ainda não tem uma conta. Cadastre uma conta antes de lançar movimentações.</p>}
        {formError&&<p className="form-error" role="alert">{formError}</p>}
        <div className="modal-actions"><button type="button" className="secondary-button" onClick={()=>setFormOpen(false)}>Cancelar</button><button className="primary-button" disabled={saving||accounts.length===0}>{saving?"Salvando…":"Salvar movimentação"}</button></div>
      </form>
    </section></div>}
  </div>;
}

function TransactionList({items,allItems=items,accounts,categories,busy,onReverse,onDetail}:{items:Transaction[];allItems?:Transaction[];accounts:Account[];categories:Category[];busy:boolean;onReverse?:(item:Transaction)=>void;onDetail:(item:Transaction)=>void}){
  const names=new Map(accounts.map(a=>[a.id,a.name])); const categoryNames=new Map(categories.map(c=>[c.id,c.name]));
  if(busy&&!items.length)return <div className="list-panel"><p className="muted">Carregando movimentações…</p></div>;
  if(!items.length)return <div className="list-panel empty-list"><span className="empty-symbol">↕</span><h3>Nenhuma movimentação por enquanto</h3><p>Quando você registrar uma entrada ou despesa, ela aparecerá aqui.</p></div>;
  return <div className="list-panel">{items.map(item=><article className="transaction-row" key={item.id}><span className={item.transaction_type==="income"?"transaction-icon income":"transaction-icon expense"}>{item.transaction_type==="income"?"＋":"−"}</span><div className="transaction-description"><strong>{item.description}</strong><small>{names.get(item.account_id)||"Conta"} · {categoryNames.get(item.category_id||"")||"Sem categoria"} · {dateLabel(item.occurred_at)}</small></div><strong className={item.transaction_type==="income"?"amount positive":"amount negative"}>{item.transaction_type==="income"?"+":"−"}{money(item.amount,item.currency)}</strong><button className="text-action transaction-detail" onClick={()=>onDetail(item)}>Detalhes</button>{item.reversal_of_transaction_id?<span className="muted">Estorno</span>:allItems.some(entry=>entry.reversal_of_transaction_id===item.id)?<span className="muted">Estornada</span>:onReverse&&!item.transfer_id?<button className="text-action transaction-reverse" onClick={()=>onReverse(item)}>Desfazer</button>:null}</article>)}</div>;
}
export default App;
