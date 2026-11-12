import createClient from "openapi-fetch";

import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type Liveness = components["schemas"]["LivenessResponse"];
export type Session = components["schemas"]["SessionResponse"];
export type RegisterPayload = components["schemas"]["RegisterRequest"];
export type LoginPayload = components["schemas"]["LoginRequest"];
export type RefreshPayload = components["schemas"]["RefreshTokenRequest"];
export type LogoutPayload = components["schemas"]["LogoutRequest"];
export type AuthTokens = components["schemas"]["AuthTokenResponse"];
export type AccessToken = components["schemas"]["AccessTokenResponse"];
export type UserProfile = components["schemas"]["UserProfileResponse"];
export type UpdateUserProfilePayload = components["schemas"]["UpdateUserProfileRequest"];
export type AgentSession = components["schemas"]["AgentSessionResponse"];
export type AgentSessionPage = components["schemas"]["AgentSessionPageResponse"];
export type CreateAgentSessionPayload = components["schemas"]["CreateAgentSessionRequest"];
export type UpdateAgentSessionPayload = components["schemas"]["UpdateAgentSessionRequest"];
export type Message = components["schemas"]["MessageResponse"];
export type MessagePage = components["schemas"]["MessagePageResponse"];
export type CreateMessagePayload = components["schemas"]["CreateMessageRequest"];
export type ListAgentSessionsQuery = NonNullable<paths["/api/agent-sessions"]["get"]["parameters"]["query"]>;
export type ListMessagesQuery = NonNullable<paths["/api/agent-sessions/{agent_session_id}/messages"]["get"]["parameters"]["query"]>;

export type StatusApi = {
  getLiveness(): Promise<Liveness>;
  getSession(): Promise<Session>;
  register(body: RegisterPayload): Promise<AuthTokens>;
  login(body: LoginPayload): Promise<AuthTokens>;
  refresh(body: RefreshPayload): Promise<AccessToken>;
  logout(body: LogoutPayload): Promise<void>;
  getProfile(): Promise<UserProfile>;
  updateProfile(body: UpdateUserProfilePayload): Promise<UserProfile>;
  listAgentSessions(query?: ListAgentSessionsQuery): Promise<AgentSessionPage>;
  createAgentSession(body: CreateAgentSessionPayload): Promise<AgentSession>;
  getAgentSession(agentSessionId: string): Promise<AgentSession>;
  updateAgentSession(agentSessionId: string, body: UpdateAgentSessionPayload): Promise<AgentSession>;
  deleteAgentSession(agentSessionId: string): Promise<void>;
  listMessages(agentSessionId: string, query?: ListMessagesQuery): Promise<MessagePage>;
  createMessage(agentSessionId: string, body: CreateMessagePayload): Promise<Message>;
};

export function createTourGuideApi(options: HttpClientOptions = {}): StatusApi {
  const transport = createConfiguredFetch(options);
  const client = createClient<paths>({ baseUrl: transport.baseUrl, fetch: transport.fetch });

  return {
    async getLiveness(): Promise<Liveness> {
      const response = await client.GET("/api/health/liveness");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Liveness;
    },
    async getSession(): Promise<Session> {
      const response = await client.GET("/api/auth/session");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Session;
    },
    async register(body: RegisterPayload): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/register", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async login(body: LoginPayload): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/login", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async refresh(body: RefreshPayload): Promise<AccessToken> {
      const response = await client.POST("/api/auth/refresh", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AccessToken;
    },
    async logout(body: LogoutPayload): Promise<void> {
      const response = await client.POST("/api/auth/logout", { body });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async getProfile(): Promise<UserProfile> {
      const response = await client.GET("/api/profile");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as UserProfile;
    },
    async updateProfile(body: UpdateUserProfilePayload): Promise<UserProfile> {
      const response = await client.PATCH("/api/profile", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as UserProfile;
    },
    async listAgentSessions(query?: ListAgentSessionsQuery): Promise<AgentSessionPage> {
      const response = await client.GET("/api/agent-sessions", { params: { query } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSessionPage;
    },
    async createAgentSession(body: CreateAgentSessionPayload): Promise<AgentSession> {
      const response = await client.POST("/api/agent-sessions", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async getAgentSession(agentSessionId: string): Promise<AgentSession> {
      const response = await client.GET("/api/agent-sessions/{agent_session_id}", {
        params: { path: { agent_session_id: agentSessionId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async updateAgentSession(agentSessionId: string, body: UpdateAgentSessionPayload): Promise<AgentSession> {
      const response = await client.PATCH("/api/agent-sessions/{agent_session_id}", {
        params: { path: { agent_session_id: agentSessionId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async deleteAgentSession(agentSessionId: string): Promise<void> {
      const response = await client.DELETE("/api/agent-sessions/{agent_session_id}", {
        params: { path: { agent_session_id: agentSessionId } }
      });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async listMessages(agentSessionId: string, query?: ListMessagesQuery): Promise<MessagePage> {
      const response = await client.GET("/api/agent-sessions/{agent_session_id}/messages", {
        params: { path: { agent_session_id: agentSessionId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as MessagePage;
    },
    async createMessage(agentSessionId: string, body: CreateMessagePayload): Promise<Message> {
      const response = await client.POST("/api/agent-sessions/{agent_session_id}/messages", {
        params: { path: { agent_session_id: agentSessionId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Message;
    }
  };
}
