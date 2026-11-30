export function parseMoney(value) {
  if (typeof value !== "string") return Number.NaN;
  const raw = value.trim().replace(/\s/g, "").replace(/^R\$/i, "");
  if (!raw) return Number.NaN;

  // Com vírgula, assume-se a convenção brasileira: 1.234,56.
  if (raw.includes(",")) {
    if (!/^-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(raw)) {
      return Number.NaN;
    }
    return Number(raw.replace(/\./g, "").replace(",", "."));
  }

  // Sem vírgula, aceita decimal com ponto: 1234.56.
  if (!/^-?\d+(?:\.\d{1,2})?$/.test(raw)) return Number.NaN;
  return Number(raw);
}

export function formatMoney(value, currency = "BRL") {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
  }).format(amount);
}


export function parseDecimal(value) {
  if (typeof value !== "string") return Number.NaN;
  const raw = value.trim().replace(/\s/g, "");
  if (!raw) return Number.NaN;
  if (raw.includes(",")) {
    if (!/^-?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,8})?$/.test(raw)) return Number.NaN;
    return Number(raw.replace(/\./g, "").replace(",", "."));
  }
  if (!/^-?\d+(?:\.\d{1,8})?$/.test(raw)) return Number.NaN;
  return Number(raw);
}
