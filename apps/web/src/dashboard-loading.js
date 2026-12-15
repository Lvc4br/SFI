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
    invalidate() {
      current += 1;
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
