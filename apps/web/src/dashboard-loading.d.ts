export type DashboardRequest = <T>(path: string) => Promise<T>;

export interface RequestSequence {
  next(): number;
  isCurrent(sequence: number): boolean;
}

export function createRequestSequence(): RequestSequence;

export function loadAuxiliaryDashboardResources<
  ShoppingLists = unknown[],
  CatalogProducts = unknown[],
>(
  request: DashboardRequest,
): Promise<{ shoppingLists: ShoppingLists; catalogProducts: CatalogProducts }>;

export interface MovementPage<T> {
  items: T[];
  total: number;
  offset: number;
}
export function requestMovementPage<TPage>({
  loadPage,
  isCurrent,
  onSuccess,
  onError,
  onSettled,
}: {
  loadPage: () => Promise<TPage>;
  isCurrent: () => boolean;
  onSuccess: (page: TPage) => void;
  onError: (error: unknown) => void;
  onSettled: () => void;
}): Promise<void>;
export function handleCoreDashboardError(
  error: unknown,
  isCurrent: () => boolean,
  callbacks: { setDataError: (message: string) => void; setUser: (user: null) => void },
): void;
export function handleAuxiliaryDashboardError(
  error: unknown,
  isCurrent: () => boolean,
  callbacks: {
    setAuxiliaryDataError: (message: string) => void;
    setDataError: (message: string) => void;
    setUser: (user: null) => void;
  },
): void;

export function buildMovementPageUrl(filters: string, options?: { limit?: number; offset?: number }): string;
