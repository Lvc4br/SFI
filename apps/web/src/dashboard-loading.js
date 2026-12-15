/**
 * Small request coordinator shared by dashboard loaders.
 * It prevents an older async response from committing after a newer request.
 */
export function createRequestSequence() {
  let current = 0;

  return {
    next() {
      current += 1;
      return current;
    },
    isCurrent(sequence) {
      return sequence === current;
    },
  };
}

/**
 * Load the two non-financial dashboard resources as one independently
 * retryable group. The caller decides how to present a failed group.
 */
export async function loadAuxiliaryDashboardResources(request) {
  const [shoppingLists, catalogProducts] = await Promise.all([
    request("/planning/shopping-lists"),
    request("/catalog/products?limit=100"),
  ]);

  return { shoppingLists, catalogProducts };
}

/**
 * Execute a movement-page request and commit only if it is still the latest.
 * State mutations stay in callbacks so React remains the source of truth.
 */
export async function requestMovementPage({
  loadPage,
  isCurrent,
  onSuccess,
  onError,
  onSettled,
}) {
  try {
    const page = await loadPage();
    if (isCurrent()) onSuccess(page);
  } catch (error) {
    if (isCurrent()) onError(error);
  } finally {
    if (isCurrent()) onSettled();
  }
}

/** Keep stale financial values explicitly marked and terminate unauthorized sessions. */
export function handleCoreDashboardError(error, isCurrent, { setDataError, setUser }) {
  if (!isCurrent()) return;
  const message = error instanceof Error ? error.message : "Erro ao carregar seus dados.";
  setDataError("Não foi possível atualizar os dados financeiros. Os valores exibidos podem estar desatualizados. " + message);
  if (error && typeof error === "object" && "status" in error && error.status === 401) {
    setUser(null);
  }
}

/** Auxiliary 401 is an authentication failure, not a partial-success state. */
export function handleAuxiliaryDashboardError(error, isCurrent, { setAuxiliaryDataError, setDataError, setUser }) {
  if (!isCurrent()) return;
  const message = error instanceof Error ? error.message : "Não foi possível atualizar listas e catálogo.";
  setAuxiliaryDataError(message);
  if (error && typeof error === "object" && "status" in error && error.status === 401) {
    setDataError("Sua sessão expirou. Entre novamente para continuar.");
    setUser(null);
  }
}

/** Build the first-page URL using the last successfully applied movement filters. */
export function buildMovementPageUrl(filters, { limit = 200, offset = 0 } = {}) {
  const params = new URLSearchParams(filters);
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return "/finance/transactions/page?" + params.toString();
}
