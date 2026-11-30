import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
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
  clearTripOnlyMemory(tripId: string): void;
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
  // A null entry keeps the warning for a trip after its access token changes.
  const [tripOnlyMemory, setTripOnlyMemory] = useState<Map<string, TripOnlyReceipt[] | null>>(() => new Map());
  const authApi = useMemo(() => api ?? createTourGuideApi(), [api]);

  const clearTokens = useCallback(() => {
    sessionRef.current += 1;
    refreshRequestRef.current = null;
    accessTokenRef.current = undefined;
    refreshTokenRef.current = undefined;
    setTripOnlyMemory(new Map());
    setSessionVersion(sessionRef.current);
    setIdentity(null);
  }, []);

  const setTokens = (tokens: AuthTokens) => {
    sessionRef.current += 1;
    accessTokenRef.current = tokens.access_token;
    refreshTokenRef.current = tokens.refresh_token;
    setTripOnlyMemory(new Map());
    setSessionVersion(sessionRef.current);
    setIdentity(identityFrom(tokens));
  };

  const refreshAccessToken = useCallback(async (): Promise<boolean> => {
    if (refreshRequestRef.current) return refreshRequestRef.current;
    if (!refreshTokenRef.current) return false;

    const version = sessionRef.current;
    refreshRequestRef.current = authApi
      .refresh(refreshTokenRef.current)
      .then((response) => {
        if (sessionRef.current !== version) return false;
        if (response.access_token !== accessTokenRef.current) {
          setTripOnlyMemory((current) => new Map(Array.from(current.keys(), (tripId) => [tripId, null])));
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

  const authenticate = async (request: () => Promise<AuthTokens>) => {
    clearTokens();
    const version = sessionRef.current;
    const tokens = await request();
    if (sessionRef.current !== version) throw new ApiClientError("cancelled", "Phiên đăng nhập đã thay đổi");
    setTokens(tokens);
  };

  const accessToken = accessTokenRef.current;
  const value: AuthContextValue = {
    authStatus: identity ? "authenticated" : "anonymous",
    identity,
    ...clients,
    rememberTripOnlyMemory: (receipt) => {
      if (sessionRef.current !== sessionVersion || accessTokenRef.current !== accessToken || !(Date.parse(receipt.expires_at) > Date.now())) return false;
      setTripOnlyMemory((current) => {
        const active = (current.get(receipt.trip_id) ?? []).filter((item) =>
          item.constraint_id !== receipt.constraint_id && Date.parse(item.expires_at) > Date.now());
        return new Map(current).set(receipt.trip_id, [...active, { constraint_id: receipt.constraint_id, expires_at: receipt.expires_at }]);
      });
      return true;
    },
    readTripOnlyMemory: (tripId) => {
      const receipts = tripOnlyMemory.get(tripId);
      const active = receipts?.filter((item) => Date.parse(item.expires_at) > Date.now()) ?? [];
      return { ids: active.map((item) => item.constraint_id), needsRenewal: receipts === null || active.length < (receipts?.length ?? 0) };
    },
    invalidateTripOnlyMemory: (tripId) => setTripOnlyMemory((current) =>
      current.get(tripId) ? new Map(current).set(tripId, null) : current),
    clearTripOnlyMemory: (tripId) => setTripOnlyMemory((current) => {
      const next = new Map(current);
      next.delete(tripId);
      return next;
    }),
    register: (body) => authenticate(() => authApi.register(body)),
    login: (body) => authenticate(() => authApi.login(body)),
    refreshAccessToken: () => sessionRef.current === sessionVersion ? refreshAccessToken() : Promise.resolve(false),
    logout: async () => {
      if (sessionRef.current !== sessionVersion) return;
      const accessToken = accessTokenRef.current;
      const refreshToken = refreshTokenRef.current;
      clearTokens();
      if (refreshToken) await (api ?? createTourGuideApi({ getAccessToken: () => accessToken })).logout(refreshToken);
    }
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
