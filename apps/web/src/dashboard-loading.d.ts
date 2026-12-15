export type DashboardRequest = <T>(path: string) => Promise<T>;

export interface RequestSequence {
  next(): number;
  isCurrent(sequence: number): boolean;
  invalidate(): void;
}

export function createRequestSequence(): RequestSequence;

export function loadAuxiliaryDashboardResources<
  ShoppingLists = unknown[],
  CatalogProducts = unknown[],
>(
  request: DashboardRequest,
): Promise<{ shoppingLists: ShoppingLists; catalogProducts: CatalogProducts }>;
