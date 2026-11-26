import { createContext, useContext, useMemo, useRef, useState, type ReactNode } from "react";

import { createMemoryApi } from "../../api/client/memoryApi";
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
  memoryApi: ReturnType<typeof createMemoryApi>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function identityFrom(tokens: AuthTokens): AuthIdentity {
  const { email, display_name, role, status, expires_at } = tokens;
  return { email, display_name, role, status, expires_at };
}

export function AuthProvider({ children, api, tripApi }: { children: ReactNode; api?: AuthApi; tripApi?: TripApi }) {
  const accessTokenRef = useRef<string | undefined>(undefined);
  const refreshTokenRef = useRef<string | undefined>(undefined);
  const apiRef = useRef<TourGuideApi | undefined>(undefined);
  const tripApiRef = useRef<TripApi | undefined>(undefined);
  const refreshRequestRef = useRef<Promise<boolean> | null>(null);
  const [identity, setIdentity] = useState<AuthIdentity | null>(null);

  const clearTokens = () => {
    accessTokenRef.current = undefined;
    refreshTokenRef.current = undefined;
    setIdentity(null);
  };

  const setTokens = (tokens: AuthTokens) => {
    accessTokenRef.current = tokens.access_token;
    refreshTokenRef.current = tokens.refresh_token;
    setIdentity(identityFrom(tokens));
  };

  const refreshAccessToken = async (): Promise<boolean> => {
    if (refreshRequestRef.current) return refreshRequestRef.current;
    if (!refreshTokenRef.current) return false;

    refreshRequestRef.current = apiRef.current!
      .refresh(refreshTokenRef.current)
      .then((response) => {
        accessTokenRef.current = response.access_token;
        setIdentity((current) => current && { ...current, expires_at: response.expires_at });
        return true;
      })
      .catch(() => {
        clearTokens();
        return false;
      })
      .finally(() => {
        refreshRequestRef.current = null;
      });
    return refreshRequestRef.current;
  };

  if (api && apiRef.current !== api) {
    apiRef.current = api as TourGuideApi;
    if (!tripApi && typeof (api as Partial<TourGuideApi>).createTripProfile === "function") {
      tripApiRef.current = api as TourGuideApi;
    }
  }
  if (!apiRef.current || !tripApiRef.current) {
    const authenticatedApi = createTourGuideApi({
      getAccessToken: () => accessTokenRef.current,
      refreshAccessToken
    });
    apiRef.current ??= authenticatedApi;
    tripApiRef.current ??= authenticatedApi;
  }
  if (tripApi && tripApiRef.current !== tripApi) tripApiRef.current = tripApi;

  const [memoryApi] = useState(() => createMemoryApi({
    getAccessToken: () => accessTokenRef.current,
    refreshAccessToken
  }));
  const value = useMemo<AuthContextValue>(
    () => ({
      authStatus: identity ? "authenticated" : "anonymous",
      identity,
      api: apiRef.current!,
      register: async (body) => setTokens(await apiRef.current!.register(body)),
      login: async (body) => setTokens(await apiRef.current!.login(body)),
      refreshAccessToken,
      tripApi: tripApiRef.current!,
      memoryApi,
      logout: async () => {
        const refreshToken = refreshTokenRef.current;
        try {
          if (refreshToken) await apiRef.current!.logout(refreshToken);
        } finally {
          clearTokens();
        }
      }
    }),
    [identity, memoryApi]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
