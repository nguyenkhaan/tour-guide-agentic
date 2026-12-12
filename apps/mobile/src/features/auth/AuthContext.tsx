import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { UiLanguageContext, type UiLanguage } from "../../config/uiLanguage";
import { createMemoryApi, type MemoryApi, type TripOnlyMemory } from "../../api/client/memoryApi";
import { createBookingApi, type BookingApi } from "../../api/client/bookingApi";
import { ApiClientError } from "../../api/client/errors";

import {
  createTourGuideApi,
  type AuthApi,
  type AuthTokens,
  type LoginRequest,
  type RegisterRequest,
  type TourGuideApi,
  type TripApi
} from "../../api/client/tourGuideApi";

export type AuthStatus = "anonymous" | "authenticated";
export type AuthIdentity = Pick<AuthTokens, "email" | "display_name" | "role" | "status" | "expires_at">;

type TripOnlyReceipt = Pick<TripOnlyMemory, "constraint_id" | "expires_at">;
type TripOnlyState = { receipts: TripOnlyReceipt[]; needsRenewal: boolean };
type TripOnlySelection = { ids: string[]; needsRenewal: boolean };

type AuthContextValue = {
  authStatus: AuthStatus;
  identity: AuthIdentity | null;
  register(body: RegisterRequest): Promise<void>;
  login(body: LoginRequest): Promise<void>;
  refreshAccessToken(): Promise<boolean>;
  logout(): Promise<void>;
  api: TourGuideApi;
  /** Trip/agent endpoints, sharing this session's access token and refresh. */
  tripApi: TripApi;
  memoryApi: MemoryApi;
  rememberTripOnlyMemory(receipt: TripOnlyMemory): boolean;
  readTripOnlyMemory(tripId: string): TripOnlySelection;
  invalidateTripOnlyMemory(tripId: string): void;
  acknowledgeTripOnlyRenewal(tripId: string): void;
  bookingApi: BookingApi;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function identityFrom(tokens: AuthTokens): AuthIdentity {
  const { email, display_name, role, status, expires_at } = tokens;
  return { email, display_name, role, status, expires_at };
}

export function AuthProvider({ children, api, tripApi, memoryApi, bookingApi }: { children: ReactNode; api?: AuthApi; tripApi?: TripApi; memoryApi?: MemoryApi; bookingApi?: BookingApi }) {
  const accessTokenRef = useRef<string | undefined>(undefined);
  const refreshTokenRef = useRef<string | undefined>(undefined);
  const refreshRequestRef = useRef<Promise<boolean> | null>(null);
  const sessionRef = useRef(0);
  const [sessionVersion, setSessionVersion] = useState(0);
  const [identity, setIdentity] = useState<AuthIdentity | null>(null);
  const [language, setLanguageState] = useState<UiLanguage>("vi");
  const languageVersion = useRef(0);
  const setLanguage = useCallback((next: UiLanguage) => { languageVersion.current++; setLanguageState(next); }, []);
  // A null entry keeps the warning for a trip after its access token changes.
  const [tripOnlyMemory, setTripOnlyMemory] = useState<Map<string, TripOnlyState>>(() => new Map());
  const authApi = useMemo(() => api ?? createTourGuideApi(), [api]);

  const clearTokens = useCallback(() => {
    sessionRef.current += 1;
    refreshRequestRef.current = null;
    accessTokenRef.current = undefined;
    refreshTokenRef.current = undefined;
    setTripOnlyMemory(new Map());
    setSessionVersion(sessionRef.current);
    setIdentity(null);
    setLanguage("vi");
  }, [setLanguage]);

  const setTokens = useCallback((tokens: AuthTokens) => {
    sessionRef.current += 1;
    accessTokenRef.current = tokens.access_token;
    refreshTokenRef.current = tokens.refresh_token;
    setTripOnlyMemory(new Map());
    setSessionVersion(sessionRef.current);
    setIdentity(identityFrom(tokens));
  }, []);

  const refreshAccessToken = useCallback(async (): Promise<boolean> => {
    if (refreshRequestRef.current) return refreshRequestRef.current;
    if (!refreshTokenRef.current) return false;

    const version = sessionRef.current;
    refreshRequestRef.current = authApi
      .refresh(refreshTokenRef.current)
      .then((response) => {
        if (sessionRef.current !== version) return false;
        if (response.access_token !== accessTokenRef.current) {
          setTripOnlyMemory((current) => new Map(Array.from(current.keys(), (tripId) => [tripId, { receipts: [], needsRenewal: true }])));
        }
        accessTokenRef.current = response.access_token;
        setIdentity((current) => current && { ...current, expires_at: response.expires_at });
        return true;
      })
      .catch(() => {
        if (sessionRef.current === version) clearTokens();
        return false;
      })
      .finally(() => {
        if (sessionRef.current === version) refreshRequestRef.current = null;
      });
    return refreshRequestRef.current;
  }, [authApi, clearTokens]);

  const clients = useMemo(() => {
    const options = {
      getAccessToken: () => accessTokenRef.current,
      refreshAccessToken,
      getSessionVersion: () => sessionRef.current,
      sessionVersion
    };
    const authenticatedApi = createTourGuideApi(options);
    return {
      api: (api as TourGuideApi | undefined) ?? authenticatedApi,
      tripApi: tripApi ?? (typeof (api as Partial<TourGuideApi> | undefined)?.createTripProfile === "function" ? api as TourGuideApi : authenticatedApi),
      memoryApi: memoryApi ?? createMemoryApi(options),
      bookingApi: bookingApi ?? createBookingApi(options)
    };
  }, [api, tripApi, memoryApi, bookingApi, refreshAccessToken, sessionVersion]);

  // Keyed by the signed-in user, not the identity object: a token refresh only changes `expires_at`
  // and must not refetch the profile.
  const identityKey = identity?.email ?? null;
  useEffect(() => {
    if (!identityKey || typeof clients.api.getProfile !== "function") return;
    const version = languageVersion.current;
    let active = true;
    void clients.api.getProfile().then((profile) => {
      if (active && version === languageVersion.current) setLanguage(profile.locale === "en" ? "en" : "vi");
    }).catch(() => undefined);
    return () => { active = false; };
  }, [clients.api, identityKey, setLanguage]);

  const authenticate = useCallback(async (request: () => Promise<AuthTokens>) => {
    clearTokens();
    const version = sessionRef.current;
    const tokens = await request();
    if (sessionRef.current !== version) throw new ApiClientError("cancelled", "Phiên đăng nhập đã thay đổi");
    setTokens(tokens);
  }, [clearTokens, setTokens]);

  const accessToken = accessTokenRef.current;
  const rememberTripOnlyMemory = useCallback((receipt: TripOnlyMemory) => {
    const now = Date.now();
    if (sessionRef.current !== sessionVersion || accessTokenRef.current !== accessToken || !(Date.parse(receipt.expires_at) > now)) return false;
    setTripOnlyMemory((current) => {
      const previous = current.get(receipt.trip_id);
      const receipts = previous?.receipts ?? [];
      const active = receipts.filter((item) => Date.parse(item.expires_at) > now);
      return new Map(current).set(receipt.trip_id, {
        receipts: [...active.filter((item) => item.constraint_id !== receipt.constraint_id), { constraint_id: receipt.constraint_id, expires_at: receipt.expires_at }],
        needsRenewal: Boolean(previous?.needsRenewal) || active.length < receipts.length
      });
    });
    return true;
  }, [accessToken, sessionVersion]);

  const readTripOnlyMemory = useCallback((tripId: string): TripOnlySelection => {
    const state = tripOnlyMemory.get(tripId);
    if (!state) return { ids: [], needsRenewal: false };
    const now = Date.now();
    const active = state.receipts.filter((item) => Date.parse(item.expires_at) > now);
    return { ids: active.map((item) => item.constraint_id), needsRenewal: state.needsRenewal || active.length < state.receipts.length };
  }, [tripOnlyMemory]);

  const invalidateTripOnlyMemory = useCallback((tripId: string) => setTripOnlyMemory((current) =>
    current.has(tripId) ? new Map(current).set(tripId, { receipts: [], needsRenewal: true }) : current), []);

  const acknowledgeTripOnlyRenewal = useCallback((tripId: string) => setTripOnlyMemory((current) => {
    const state = current.get(tripId);
    if (!state) return current;
    const now = Date.now();
    const active = state.receipts.filter((item) => Date.parse(item.expires_at) > now);
    const next = new Map(current);
    if (active.length) next.set(tripId, { receipts: active, needsRenewal: false });
    else next.delete(tripId);
    return next;
  }), []);

  const register = useCallback(async (body: RegisterRequest) => {
    await authApi.register(body);
  }, [authApi]);

  const login = useCallback((body: LoginRequest) => authenticate(() => authApi.login(body)), [authApi, authenticate]);

  const refreshForCurrentSession = useCallback(
    () => (sessionRef.current === sessionVersion ? refreshAccessToken() : Promise.resolve(false)),
    [refreshAccessToken, sessionVersion]
  );

  const logout = useCallback(async () => {
    if (sessionRef.current !== sessionVersion) return;
    const currentAccessToken = accessTokenRef.current;
    const refreshToken = refreshTokenRef.current;
    clearTokens();
    if (refreshToken) await (api ?? createTourGuideApi({ getAccessToken: () => currentAccessToken })).logout(refreshToken);
  }, [api, clearTokens, sessionVersion]);

  const value = useMemo<AuthContextValue>(() => ({
    authStatus: identity ? "authenticated" : "anonymous",
    identity,
    ...clients,
    rememberTripOnlyMemory,
    readTripOnlyMemory,
    invalidateTripOnlyMemory,
    acknowledgeTripOnlyRenewal,
    register,
    login,
    refreshAccessToken: refreshForCurrentSession,
    logout
  }), [
    identity,
    clients,
    rememberTripOnlyMemory,
    readTripOnlyMemory,
    invalidateTripOnlyMemory,
    acknowledgeTripOnlyRenewal,
    register,
    login,
    refreshForCurrentSession,
    logout
  ]);

  const languageValue = useMemo(() => ({ language, setLanguage }), [language, setLanguage]);
  return <AuthContext.Provider value={value}><UiLanguageContext.Provider value={languageValue}>{children}</UiLanguageContext.Provider></AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
