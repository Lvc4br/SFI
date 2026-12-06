import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { request } from "./api";

type Unit = "un" | "kg" | "g" | "l" | "ml";
type NormalizedUnit = "un" | "g" | "ml";
type Variant = {
  id: string;
  product_id: string;
  variant_name: string;
  barcode: string | null;
  package_quantity: string;
  package_unit: Unit;
  is_active: boolean;
};
type Product = {
  id: string;
  name: string;
  brand: string | null;
  category: string | null;
  barcode: string | null;
  is_active: boolean;
  variants: Variant[];
};
type PriceObservation = {
  id: string;
  variant_id: string;
  observed_at: string;
  purchase_quantity: string;
  total_price: string;
  normalized_quantity: string;
  normalized_unit: NormalizedUnit;
  normalized_unit_price: string;
  source_type: "manual" | "fiscal";
  source_quantity: string | null;
  source_unit: string | null;
  note: string | null;
};
type PriceComparisonVariant = {
  variant_id: string;
  variant_name: string;
  observation_count: number;
  latest_total_price: string | null;
  latest_unit_price: string | null;
  median_unit_price: string | null;
  best_value: boolean;
};
type PriceComparison = {
  window_days: number;
  groups: { normalized_unit: NormalizedUnit; variants: PriceComparisonVariant[] }[];
};
const unitLabel: Record<Unit, string> = { un: "un.", kg: "kg", g: "g", l: "L", ml: "ml" };
const normalizedLabel: Record<NormalizedUnit, string> = { un: "unidade", g: "grama", ml: "mililitro" };
const money = (value: string) => new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }).format(Number(value));

export function CatalogPanel() {
  const [products, setProducts] = useState<Product[]>([]);
  const [query, setQuery] = useState("");
  const [name, setName] = useState("");
  const [brand, setBrand] = useState("");
  const [category, setCategory] = useState("");
  const [barcode, setBarcode] = useState("");
  const [variantProduct, setVariantProduct] = useState("");
  const [variantName, setVariantName] = useState("");
  const [variantQuantity, setVariantQuantity] = useState("1");
  const [variantUnit, setVariantUnit] = useState<Unit>("un");
  const [priceProduct, setPriceProduct] = useState("");
  const [priceVariant, setPriceVariant] = useState("");
  const [purchaseQuantity, setPurchaseQuantity] = useState("1");
  const [totalPrice, setTotalPrice] = useState("");
  const [priceNote, setPriceNote] = useState("");
  const [priceHistory, setPriceHistory] = useState<PriceObservation[]>([]);
  const [comparison, setComparison] = useState<PriceComparison | null>(null);
  const [busy, setBusy] = useState(false);
  const [priceBusy, setPriceBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await request<Product[]>("/catalog/products?limit=100");
      setProducts(data);
      setPriceProduct(current => current || data[0]?.id || "");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível carregar o catálogo.");
    }
  }, []);

  const loadPriceData = useCallback(async () => {
    if (!priceProduct) {
      setPriceHistory([]);
      setComparison(null);
      return;
    }
    try {
      const selected = products.find(product => product.id === priceProduct);
      const selectedVariant = selected?.variants.find(variant => variant.id === priceVariant);
      const [history, compare] = await Promise.all([
        selectedVariant
          ? request<PriceObservation[]>(`/catalog/products/${priceProduct}/variants/${priceVariant}/prices?limit=20`)
          : Promise.resolve([]),
        request<PriceComparison>(`/catalog/products/${priceProduct}/price-comparison?window_days=90`),
      ]);
      setPriceHistory(history);
      setComparison(compare);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível carregar os preços.");
    }
  }, [priceProduct, priceVariant, products]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    const selected = products.find(product => product.id === priceProduct);
    if (selected && !selected.variants.some(variant => variant.id === priceVariant)) {
      setPriceVariant(selected.variants[0]?.id || "");
    }
  }, [priceProduct, priceVariant, products]);
  useEffect(() => { void loadPriceData(); }, [loadPriceData]);

  async function createProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      await request<Product>("/catalog/products", {
        method: "POST",
        body: JSON.stringify({ name, brand: brand || null, category: category || null, barcode: barcode || null }),
      });
      setName(""); setBrand(""); setCategory(""); setBarcode("");
      setMessage("Produto cadastrado no catálogo.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível cadastrar o produto.");
    } finally { setBusy(false); }
  }

  async function createVariant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!variantProduct) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await request<Variant>(`/catalog/products/${variantProduct}/variants`, {
        method: "POST",
        body: JSON.stringify({ variant_name: variantName, package_quantity: variantQuantity.replace(",", "."), package_unit: variantUnit }),
      });
      setVariantName(""); setVariantQuantity("1");
      setMessage("Variante adicionada.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível adicionar a variante.");
    } finally { setBusy(false); }
  }

  async function createPrice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!priceProduct || !priceVariant) return;
    setPriceBusy(true); setError(""); setMessage("");
    try {
      await request<PriceObservation>(`/catalog/products/${priceProduct}/variants/${priceVariant}/prices`, {
        method: "POST",
        body: JSON.stringify({
          purchase_quantity: purchaseQuantity.replace(",", "."),
          total_price: totalPrice.replace(",", "."),
          note: priceNote || null,
        }),
      });
      setPurchaseQuantity("1"); setTotalPrice(""); setPriceNote("");
      setMessage("Preço registrado. O custo por unidade equivalente foi calculado automaticamente.");
      await loadPriceData();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível registrar o preço.");
    } finally { setPriceBusy(false); }
  }

  const visible = products.filter(product => {
    const term = query.trim().toLocaleLowerCase("pt-BR");
    return !term || [product.name, product.brand, product.category, product.barcode].some(value => value?.toLocaleLowerCase("pt-BR").includes(term));
  });
  const priceProductVariants = products.find(product => product.id === priceProduct)?.variants || [];

  return <section className="list-panel catalog-panel" aria-labelledby="catalog-title">
    <div className="section-heading planning-subheading">
      <div><span className="eyebrow">IDENTIFICAÇÃO DE COMPRAS</span><h2 id="catalog-title">Catálogo de produtos</h2><p>Cadastre produtos e apresentações, registre preços e compare custos por quantidade equivalente.</p></div>
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {message && <p className="success-message" role="status">{message}</p>}
    <form className="pantry-create-form" onSubmit={createProduct}>
      <label>Produto<input required maxLength={160} value={name} onChange={event => setName(event.target.value)} placeholder="Ex.: Arroz"/></label>
      <label>Marca<input maxLength={100} value={brand} onChange={event => setBrand(event.target.value)} placeholder="Marca"/></label>
      <label>Categoria<input maxLength={80} value={category} onChange={event => setCategory(event.target.value)} placeholder="Mercearia"/></label>
      <label>Código de barras<input minLength={8} maxLength={14} value={barcode} onChange={event => setBarcode(event.target.value.replace(/\D/g, ""))} placeholder="EAN/GTIN (opcional)"/></label>
      <button className="primary-button" disabled={busy || !name.trim()}>＋ Cadastrar produto</button>
    </form>
    <form className="pantry-create-form" onSubmit={createVariant}>
      <label>Produto<select required value={variantProduct} onChange={event => setVariantProduct(event.target.value)}><option value="">Selecione um produto</option>{products.map(product => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
      <label>Apresentação<input required maxLength={120} value={variantName} onChange={event => setVariantName(event.target.value)} placeholder="Ex.: Pacote 5 kg"/></label>
      <label>Quantidade<input required inputMode="decimal" value={variantQuantity} onChange={event => setVariantQuantity(event.target.value)} /></label>
      <label>Unidade<select value={variantUnit} onChange={event => setVariantUnit(event.target.value as Unit)}>{(["un", "kg", "g", "l", "ml"] as Unit[]).map(unit => <option key={unit} value={unit}>{unitLabel[unit]}</option>)}</select></label>
      <button className="secondary-button" disabled={busy || !variantProduct || !variantName.trim()}>＋ Adicionar variante</button>
    </form>

    <div className="section-heading planning-subheading"><div><span className="eyebrow">HISTÓRICO DE PREÇOS</span><h3>Registrar uma compra</h3><p>Informe quantas embalagens comprou e o valor total pago. A normalização é feita pelo sistema.</p></div></div>
    <form className="pantry-create-form" onSubmit={createPrice}>
      <label>Produto<select required value={priceProduct} onChange={event => setPriceProduct(event.target.value)}><option value="">Selecione um produto</option>{products.map(product => <option key={product.id} value={product.id}>{product.name}</option>)}</select></label>
      <label>Apresentação<select required value={priceVariant} onChange={event => setPriceVariant(event.target.value)}><option value="">Selecione uma apresentação</option>{priceProductVariants.map(variant => <option key={variant.id} value={variant.id}>{variant.variant_name}</option>)}</select></label>
      <label>Embalagens compradas<input required inputMode="decimal" value={purchaseQuantity} onChange={event => setPurchaseQuantity(event.target.value)} placeholder="1"/></label>
      <label>Total pago (R$)<input required inputMode="decimal" value={totalPrice} onChange={event => setTotalPrice(event.target.value)} placeholder="Ex.: 24,90"/></label>
      <label>Observação<input maxLength={240} value={priceNote} onChange={event => setPriceNote(event.target.value)} placeholder="Mercado, promoção, data..."/></label>
      <button className="primary-button" disabled={priceBusy || !priceProduct || !priceVariant || !purchaseQuantity.trim() || !totalPrice.trim()}>＋ Registrar preço</button>
    </form>

    {comparison && <div className="list-panel">
      <div className="section-heading planning-subheading"><div><h3>Comparação normalizada</h3><p>Mediana dos registros dos últimos {comparison.window_days} dias. Comparações separadas por unidade.</p></div></div>
      {comparison.groups.length === 0 ? <p className="empty-panel">Cadastre uma apresentação para começar a comparar.</p> : comparison.groups.map(group => <div key={group.normalized_unit}>
        <strong>Preço por {normalizedLabel[group.normalized_unit]}</strong>
        {group.variants.map(item => <article className="transaction-row" key={item.variant_id}>
          <span className="transaction-icon">↔</span>
          <div className="transaction-description"><strong>{item.variant_name}</strong>
            <small>{item.median_unit_price ? `Mediana: ${money(item.median_unit_price)} por ${group.normalized_unit}` : "Sem observações na janela"}</small>
            <small>{item.observation_count} {item.observation_count === 1 ? "observação" : "observações"}{item.latest_total_price ? ` · Última compra: ${money(item.latest_total_price)}` : ""}</small>
          </div>
          {item.best_value && <span className="status-pill">Menor custo mediano</span>}
        </article>)}
      </div>)}
    </div>}

    {priceVariant && <div className="list-panel">
      <div className="section-heading planning-subheading"><div><h3>Últimas observações</h3><p>Histórico da apresentação selecionada.</p></div></div>
      {priceHistory.length === 0 ? <p className="empty-panel">Nenhum preço registrado para esta apresentação.</p> : priceHistory.map(item => <article className="transaction-row" key={item.id}>
        <span className="transaction-icon">R$</span>
        <div className="transaction-description"><strong>{money(item.total_price)} no total</strong>
          <small>{new Date(item.observed_at).toLocaleDateString("pt-BR")} · {item.source_type === "fiscal" ? `NF-e: ${item.source_quantity} ${item.source_unit ?? ""}` : `${item.purchase_quantity} embalagem(ns)`} · {item.normalized_quantity} {item.normalized_unit}</small>
          <small>{money(item.normalized_unit_price)} por {item.normalized_unit}{item.note ? ` · ${item.note}` : ""}</small>
        </div>
      </article>)}
    </div>}

    <label className="filter-field">Buscar no catálogo<input value={query} onChange={event => setQuery(event.target.value)} placeholder="Nome, marca, categoria ou código"/></label>
    {visible.length === 0 ? <div className="empty-panel compact-empty"><p>{products.length ? "Nenhum produto corresponde à busca." : "Seu catálogo ainda está vazio."}</p></div> :
      <div className="list-panel">{visible.map(product => <article className="transaction-row" key={product.id}>
        <span className="transaction-icon">▦</span>
        <div className="transaction-description"><strong>{product.name}</strong><small>{[product.brand, product.category, product.barcode].filter(Boolean).join(" · ") || "Sem marca ou código cadastrado"} · {product.variants.length} {product.variants.length === 1 ? "variante" : "variantes"}</small>
          {product.variants.map(variant => <small key={variant.id}>{variant.variant_name} — {variant.package_quantity} {unitLabel[variant.package_unit]}</small>)}
        </div>
      </article>)}</div>}
  </section>;
}
