import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { request } from "./api";

type Unit = "un" | "kg" | "g" | "l" | "ml";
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
const unitLabel: Record<Unit, string> = { un: "un.", kg: "kg", g: "g", l: "L", ml: "ml" };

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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const data = await request<Product[]>("/catalog/products?limit=100");
      setProducts(data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Não foi possível carregar o catálogo.");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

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

  const visible = products.filter(product => {
    const term = query.trim().toLocaleLowerCase("pt-BR");
    return !term || [product.name, product.brand, product.category, product.barcode].some(value => value?.toLocaleLowerCase("pt-BR").includes(term));
  });

  return <section className="list-panel catalog-panel" aria-labelledby="catalog-title">
    <div className="section-heading planning-subheading">
      <div><span className="eyebrow">IDENTIFICAÇÃO DE COMPRAS</span><h2 id="catalog-title">Catálogo de produtos</h2><p>Cadastre produtos e apresentações para organizar compras e comparar preços por unidade.</p></div>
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
