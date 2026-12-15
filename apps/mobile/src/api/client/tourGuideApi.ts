import createClient from "openapi-fetch";

import { AGENT_REQUEST_TIMEOUT_MS } from "../../config/environment";
import type { components, paths } from "../generated/schema";
import { createConfiguredFetch, throwForApiError, type HttpClientOptions } from "./http";

export type Liveness = components["schemas"]["LivenessResponse"];
export type Session = components["schemas"]["SessionResponse"];
export type RegisterRequest = components["schemas"]["RegisterRequest"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type LogoutRequest = components["schemas"]["LogoutRequest"];
export type AuthTokens = components["schemas"]["AuthTokenResponse"];
export type RefreshedAccessToken = components["schemas"]["AccessTokenResponse"];
export type DestinationCatalog = components["schemas"]["DestinationCatalogResponse"];
export type DestinationSummary = components["schemas"]["DestinationSummary"];
export type DestinationPoiCatalog = components["schemas"]["DestinationPoiCatalogResponse"];
export type DestinationPoiSummary = components["schemas"]["DestinationPoiSummary"];
export type DestinationPoiImageSummary = components["schemas"]["DestinationPoiImageSummary"];
export type DestinationRouteLegRequest = components["schemas"]["DestinationRouteLegRequest"];
export type DestinationRouteLegInput = Omit<DestinationRouteLegRequest, "mode"> & {
  mode?: DestinationRouteLegRequest["mode"];
};
export type DestinationRoutePathItem = components["schemas"]["DestinationRoutePathItem"];
export type DestinationRoutePathsResponse = components["schemas"]["DestinationRoutePathsResponse"];
export type DayWeatherDTO = components["schemas"]["DayWeatherDTO"];
export type DestinationWeatherResponse = components["schemas"]["DestinationWeatherResponse"];
export type DestinationRestrictionPoint = components["schemas"]["DestinationRestrictionPoint"];
export type DestinationRestrictionSummary = components["schemas"]["DestinationRestrictionSummary"];
export type DestinationRestrictionCatalog = components["schemas"]["DestinationRestrictionCatalogResponse"];
export type GuideEntrySummary = components["schemas"]["GuideEntrySummary"];
export type GuideEntryDetail = components["schemas"]["GuideEntryDetail"];
export type GuideListResponse = components["schemas"]["GuideListResponse"];
export type GuideLanguage = GuideEntryDetail["language"];
export type ListGuideQuery = NonNullable<paths["/api/destinations/{destination_id}/guide"]["get"]["parameters"]["query"]>;
export type CreateTripProfileRequest = components["schemas"]["CreateTripProfileRequest"];
export type UpdateTripProfileRequest = components["schemas"]["UpdateTripProfileRequest"];
export type ClarificationQuestion = components["schemas"]["ClarificationQuestion"];
export type ClarificationAnswer = components["schemas"]["ClarificationAnswer"];
type GeneratedTripProfileResponse = components["schemas"]["TripProfileResponse"];
export type TripProfileResponse = Omit<GeneratedTripProfileResponse, "clarification_questions"> & {
  clarification_questions?: Array<ClarificationQuestion | string>;
};
export type TripResponse = components["schemas"]["TripResponse"];
export type IncidentDecision = components["schemas"]["IncidentDecisionResponse"];
export type IncidentOption = components["schemas"]["IncidentOption"];
export type ReportIncidentRequest = components["schemas"]["ReportIncidentRequest"];
export type ChooseIncidentRequest = components["schemas"]["ChooseIncidentRequest"];
export type UpdateTripRequest = components["schemas"]["UpdateTripRequest"];
export type ConfirmItineraryRequest = components["schemas"]["ConfirmItineraryRequest"];
export type TripListResponse = components["schemas"]["TripListResponse"];
export type ListTripsQuery = NonNullable<paths["/api/trips"]["get"]["parameters"]["query"]>;
export type UpdateCompletedSlotsRequest = components["schemas"]["UpdateCompletedSlotsRequest"];
export type CompletedSlotsResponse = components["schemas"]["CompletedSlotsResponse"];
export type CreateTripSuggestionsRequest = components["schemas"]["CreateTripSuggestionsRequest"];
export type TripSuggestionsResponse = components["schemas"]["TripSuggestionsResponse"];
export type ItineraryResponse = components["schemas"]["ItineraryResponse"];
export type TripPlanningMemories = components["schemas"]["TripPlanningMemoriesResponse"];
type CreateItineraryRequest = components["schemas"]["CreateItineraryRequest"];
type SessionConstraintIds = Readonly<NonNullable<components["schemas"]["CreateItineraryRequest"]["session_constraint_ids"]>>;
type ExcludedMemoryIds = Readonly<NonNullable<CreateItineraryRequest["excluded_memory_ids"]>>;

function itineraryRequest(expectedVersion: number, sessionConstraintIds?: SessionConstraintIds, excludedMemoryIds?: ExcludedMemoryIds): CreateItineraryRequest {
  return {
    expected_version: expectedVersion,
    ...(sessionConstraintIds?.length ? { session_constraint_ids: [...sessionConstraintIds] } : {}),
    ...(excludedMemoryIds?.length ? { excluded_memory_ids: [...excludedMemoryIds] } : {})
  };
}
type GeneratedItineraryRunStatusResponse = components["schemas"]["ItineraryRunStatusResponse"];
export type ItineraryRunStatusResponse = Omit<
  GeneratedItineraryRunStatusResponse,
  "clarification_questions"
> & {
  clarification_questions?: ClarificationQuestion[];
};
export type ItineraryRunStepStatus = components["schemas"]["ItineraryRunStepStatus"];
export type ItineraryDTO = components["schemas"]["ItineraryDTO"];
export type DayPlanDTO = components["schemas"]["DayPlanDTO"];
export type SlotDTO = components["schemas"]["SlotDTO"];
export type PatchItineraryRequest =
  | components["schemas"]["NoteItineraryRequest"]
  | components["schemas"]["ReplacePoiItineraryRequest"]
  | components["schemas"]["RescheduleItineraryRequest"]
  | components["schemas"]["AddSlotItineraryRequest"]
  | components["schemas"]["RemoveSlotItineraryRequest"]
  | components["schemas"]["UpdateSlotItineraryRequest"];
export type PatchItineraryResponse = components["schemas"]["PatchItineraryResponse"];
export type ReplanPreference =
  | "weather_rain"
  | "weather_wind"
  | "weather_sunny"
  | "indoor"
  | "outdoor"
  | "relaxed"
  | "packed"
  | "reduce_travel";
export type ReplanItineraryRequest = Omit<
  components["schemas"]["ReplanItineraryRequest"],
  "preferences"
> & { preferences?: ReplanPreference[] };
export type LodgingMode = NonNullable<components["schemas"]["ReplanItineraryRequest"]["lodging_mode"]>;
export type SlotRole = NonNullable<components["schemas"]["SlotDTO"]["slot_role"]>;
export type Violation = components["schemas"]["Violation"];
export type ValidationResult = components["schemas"]["ValidationResult"];
export type ValidationSummary = components["schemas"]["ValidationSummary"];
export type UserProfile = components["schemas"]["UserProfileResponse"];
export type UpdateUserProfileRequest = components["schemas"]["UpdateUserProfileRequest"];
export type AgentSession = components["schemas"]["AgentSessionResponse"];
export type AgentSessionPage = components["schemas"]["AgentSessionPageResponse"];
export type CreateAgentSessionRequest = components["schemas"]["CreateAgentSessionRequest"];
export type UpdateAgentSessionRequest = components["schemas"]["UpdateAgentSessionRequest"];
export type Message = components["schemas"]["MessageResponse"];
export type MessagePage = components["schemas"]["MessagePageResponse"];
export type SessionPlanState = components["schemas"]["SessionPlanStateResponse"];
export type TripAssistantMessageRequest = components["schemas"]["TripAssistantMessageRequest"];
export type TripAssistantMessageResponse = components["schemas"]["TripAssistantMessageResponse"];
export type TripAssistantSessionRequest = components["schemas"]["CreateAgentSessionRequest"];
export type TripReviews = components["schemas"]["ReviewStatusResponse"];
export type TracePage = components["schemas"]["TracePageResponse"];
export type TraceSummaryItem = components["schemas"]["TraceSummaryItem"];
export type ListTraceQuery = NonNullable<paths["/api/trips/{trip_id}/traces"]["get"]["parameters"]["query"]>;
export type TripAlerts = components["schemas"]["TripAlertListResponse"];
export type TripAlert = components["schemas"]["TripAlertResponse"];
export type ResolveTripAlertRequest = components["schemas"]["ResolveTripAlertRequest"];
export type TripSummary = components["schemas"]["TripSummaryResponse"];
export type TraceSummaryResponse = components["schemas"]["TraceSummaryResponse"];
export type TraceSummaryEvent = components["schemas"]["TraceSummaryEvent"];
export type TraceSummaryQuery = NonNullable<paths["/api/trips/trace-summary"]["get"]["parameters"]["query"]>;
type NarrationDefaults = "intent" | "poi_ids" | "preferred_language" | "language";
export type NarrationRequest = Omit<components["schemas"]["NarrationRequest"], NarrationDefaults> & Partial<Pick<components["schemas"]["NarrationRequest"], NarrationDefaults>>;
export type NarrationResponse = components["schemas"]["NarrationResponse"];
export type NarrationRunResponse = components["schemas"]["NarrationRunResponse"];
export type ChatPlanJob = components["schemas"]["ChatPlanJobDTO"];
export type ChatPlanJobs = components["schemas"]["ChatPlanJobListResponse"];
export type ListAgentSessionsQuery = NonNullable<paths["/api/agent-sessions"]["get"]["parameters"]["query"]>;
export type ListMessagesQuery = NonNullable<paths["/api/agent-sessions/{agent_session_id}/messages"]["get"]["parameters"]["query"]>;
export type ListTripAssistantMessagesQuery = NonNullable<paths["/api/trips/{trip_id}/assistant/sessions/{agent_session_id}/messages"]["get"]["parameters"]["query"]>;
export type ItineraryProposal = components["schemas"]["ItineraryProposalResponse"];
export type ConfirmItineraryProposalRequest = Omit<
  components["schemas"]["ConfirmItineraryProposalRequest"],
  "acknowledge_high_findings"
> & { acknowledge_high_findings?: boolean };
export type ItineraryProposalResult = components["schemas"]["ItineraryProposalResult"];
export type TripCompanion = components["schemas"]["TripCompanionResponse"];
export type CompanionRun = components["schemas"]["CompanionRunResponse"];
export type CompanionRunRequest = components["schemas"]["CompanionRunRequest"];
export type CompanionStep = components["schemas"]["CompanionStepResponse"];
export type CompanionCitation = components["schemas"]["CompanionCitation"];
export type CompanionStage = CompanionStep["stage"];
export type CompanionAction = NonNullable<CompanionRun["actions"]>[number];
export type ListCompanionMessagesQuery = NonNullable<paths["/api/trips/{trip_id}/companion/messages"]["get"]["parameters"]["query"]>;
export type CreateAssistantChatSessionRequest = components["schemas"]["CreateAssistantChatSessionRequest"];
export type AssistantRunRequest = components["schemas"]["AssistantRunRequest"];
export type AssistantSessionState = components["schemas"]["AssistantSessionStateResponse"];
export type AssistantRunResponse = components["schemas"]["AssistantRunResponse"];
export type AssistantStepResponse = components["schemas"]["AssistantStepResponse"];
export type AssistantStage = AssistantStepResponse["stage"];
export type AssistantCitation = components["schemas"]["AssistantCitation"];
export type TripChoice = components["schemas"]["TripChoice"];
export type TripChoicePage = components["schemas"]["TripChoicePage"];
export type SelectTripRequest = components["schemas"]["SelectTripRequest"];
export type ListAssistantChatTripChoicesQuery = NonNullable<
  paths["/api/assistant-chat/sessions/{session_id}/trip-choices"]["get"]["parameters"]["query"]
>;

export type TourGuideApi = {
  getTraceSummary?: (query: TraceSummaryQuery) => Promise<TraceSummaryResponse>;
  createTrip(body: CreateTripProfileRequest): Promise<TripProfileResponse>;
  updateTrip(tripId: string, body: UpdateTripProfileRequest): Promise<TripProfileResponse>;
  getLiveness(): Promise<Liveness>;
  getSession(): Promise<Session>;
  register(body: RegisterRequest): Promise<AuthTokens>;
  login(body: LoginRequest): Promise<AuthTokens>;
  requestPasswordReset(body: components["schemas"]["PasswordResetRequest"]): Promise<void>;
  verifyPasswordReset(body: components["schemas"]["PasswordResetVerifyRequest"]): Promise<components["schemas"]["PasswordResetVerifyResponse"]>;
  confirmPasswordReset(body: components["schemas"]["PasswordResetConfirmRequest"]): Promise<void>;
  refresh(refreshToken: string): Promise<RefreshedAccessToken>;
  logout(refreshToken: string): Promise<void>;
  getDestinations(): Promise<DestinationCatalog>;
  getDestinationPois(destinationId: string): Promise<DestinationPoiCatalog>;
  getDestinationRoutePaths(destinationId: string, legs: DestinationRouteLegInput[]): Promise<DestinationRoutePathsResponse>;
  getDestinationWeather(destinationId: string, targetDate: string): Promise<DestinationWeatherResponse>;
  getDestinationRestrictions?: (
    destinationId: string,
    options?: { poiId?: string; radiusM?: number }
  ) => Promise<DestinationRestrictionCatalog>;
  listGuideEntries?: (destinationId: string, query?: ListGuideQuery) => Promise<GuideListResponse>;
  getGuideEntry?: (destinationId: string, docId: string, language?: GuideLanguage) => Promise<GuideEntryDetail>;
  getTrip(tripId: string): Promise<TripResponse>;
  updateTripTitle?: (tripId: string, body: UpdateTripRequest) => Promise<TripResponse>;
  listTrips(query?: ListTripsQuery): Promise<TripListResponse>;
  deleteTrip(tripId: string): Promise<void>;
  createTripProfile(body: CreateTripProfileRequest): Promise<TripProfileResponse>;
  updateTripProfile(tripId: string, body: UpdateTripProfileRequest): Promise<TripProfileResponse>;
  createTripSuggestions(tripId: string, expectedVersion: number, signal?: AbortSignal): Promise<TripSuggestionsResponse>;
  createItinerary(tripId: string, expectedVersion: number, signal?: AbortSignal, sessionConstraintIds?: SessionConstraintIds, excludedMemoryIds?: ExcludedMemoryIds): Promise<ItineraryResponse>;
  patchItinerary?: (tripId: string, body: PatchItineraryRequest) => Promise<PatchItineraryResponse>;
  replanItinerary?: (tripId: string, body: ReplanItineraryRequest, signal?: AbortSignal) => Promise<ItineraryResponse>;
  confirmItinerary?: (tripId: string, expectedVersion: number, acknowledgeHighFindings?: boolean) => Promise<TripResponse>;
  updateCompletedSlots?: (tripId: string, body: UpdateCompletedSlotsRequest) => Promise<CompletedSlotsResponse>;
  getTripReviews?: (tripId: string) => Promise<TripReviews>;
  getTripPlanningMemories?: (tripId: string, signal?: AbortSignal) => Promise<TripPlanningMemories>;
  listTripTraces?: (tripId: string, query?: ListTraceQuery) => Promise<TracePage>;
  reportIncident?: (tripId: string, body: ReportIncidentRequest, signal?: AbortSignal) => Promise<IncidentDecision>;
  resumeIncident?: (tripId: string) => Promise<IncidentDecision>;
  chooseIncident?: (tripId: string, body: ChooseIncidentRequest) => Promise<TripResponse>;
  getTripAlerts?: (tripId: string, status?: "open" | "resolved" | "dismissed") => Promise<TripAlerts>;
  resolveTripAlert?: (tripId: string, tripAlertId: string, body: ResolveTripAlertRequest) => Promise<TripAlert>;
  getTripSummary?: (tripId: string) => Promise<TripSummary>;
  startItineraryRun(tripId: string, expectedVersion: number, sessionConstraintIds?: SessionConstraintIds, excludedMemoryIds?: ExcludedMemoryIds): Promise<ItineraryRunStatusResponse>;
  startReplanRun?: (tripId: string, body: ReplanItineraryRequest) => Promise<ItineraryRunStatusResponse>;
  getItineraryRunStatus(tripId: string, runId: string): Promise<ItineraryRunStatusResponse>;
  cancelItineraryRun(tripId: string, runId: string): Promise<ItineraryRunStatusResponse>;
  narrate(body: NarrationRequest): Promise<NarrationResponse>;
  startNarrationRun(body: NarrationRequest): Promise<NarrationRunResponse>;
  getNarrationRun(runId: string, destinationId: string): Promise<NarrationRunResponse>;
  listSessionChatPlanJobs?(agentSessionId: string): Promise<ChatPlanJobs>;
  getChatPlanJob?(jobId: string): Promise<ChatPlanJob>;
  cancelChatPlanJob?(jobId: string): Promise<ChatPlanJob>;
  getProfile(): Promise<UserProfile>;
  updateProfile(body: UpdateUserProfileRequest): Promise<UserProfile>;
  listAgentSessions(query?: ListAgentSessionsQuery): Promise<AgentSessionPage>;
  createAgentSession(body: CreateAgentSessionRequest): Promise<AgentSession>;
  getAgentSession(agentSessionId: string): Promise<AgentSession>;
  updateAgentSession(agentSessionId: string, body: UpdateAgentSessionRequest): Promise<AgentSession>;
  deleteAgentSession(agentSessionId: string): Promise<void>;
  listSessionMessages(agentSessionId: string, query?: ListMessagesQuery): Promise<MessagePage>;
  getSessionPlanState?: (agentSessionId: string) => Promise<SessionPlanState>;
  getItineraryProposal?: (sessionId: string, proposalId: string) => Promise<ItineraryProposal>;
  confirmItineraryProposal?: (
    sessionId: string,
    proposalId: string,
    body: ConfirmItineraryProposalRequest
  ) => Promise<ItineraryProposalResult>;
  cancelItineraryProposal?: (sessionId: string, proposalId: string) => Promise<ItineraryProposal>;
  createSessionMessage(agentSessionId: string, content: string): Promise<Message>;
  createTripAssistantSession?: (tripId: string, body?: TripAssistantSessionRequest) => Promise<AgentSession>;
  listTripAssistantSessions?: (tripId: string) => Promise<AgentSessionPage>;
  listTripAssistantMessages?: (tripId: string, agentSessionId: string, query?: ListTripAssistantMessagesQuery) => Promise<MessagePage>;
  sendTripAssistantMessage?: (tripId: string, agentSessionId: string, body: TripAssistantMessageRequest) => Promise<TripAssistantMessageResponse>;
  getTripCompanion?: (tripId: string) => Promise<TripCompanion>;
  listCompanionMessages?: (tripId: string, query?: ListCompanionMessagesQuery) => Promise<MessagePage>;
  startCompanionRun?: (tripId: string, body: CompanionRunRequest) => Promise<CompanionRun>;
  getCompanionRun?: (tripId: string, runId: string) => Promise<CompanionRun>;
  cancelCompanionRun?: (tripId: string, runId: string) => Promise<CompanionRun>;
  createAssistantChatSession?: (body?: CreateAssistantChatSessionRequest) => Promise<AgentSession>;
  startAssistantChatRun?: (sessionId: string, body: AssistantRunRequest) => Promise<AssistantRunResponse>;
  getAssistantChatRun?: (sessionId: string, runId: string) => Promise<AssistantRunResponse>;
  cancelAssistantChatRun?: (sessionId: string, runId: string) => Promise<AssistantRunResponse>;
  listAssistantChatTripChoices?: (
    sessionId: string,
    query?: ListAssistantChatTripChoicesQuery
  ) => Promise<TripChoicePage>;
  getAssistantChatSession?: (sessionId: string) => Promise<AssistantSessionState>;
  selectAssistantChatTrip?: (sessionId: string, body: SelectTripRequest) => Promise<AgentSession>;
};

export type StatusApi = Pick<TourGuideApi, "getLiveness" | "getSession">;
export type AuthApi = Pick<TourGuideApi, "getSession" | "register" | "login" | "refresh" | "logout">;
export type TripApi = Pick<
  TourGuideApi,
  "getDestinations" | "createTripProfile" | "updateTripProfile" | "createItinerary"
> &
  Partial<
    Pick<
      TourGuideApi,
      | "getTraceSummary"
      | "getTrip"
      | "updateTripTitle"
      | "listTrips"
      | "deleteTrip"
      | "createTripSuggestions"
      | "getDestinationPois"
      | "getDestinationRoutePaths"
      | "getDestinationWeather"
      | "getDestinationRestrictions"
      | "patchItinerary"
      | "replanItinerary"
      | "startItineraryRun"
      | "startReplanRun"
      | "getItineraryRunStatus"
      | "cancelItineraryRun"
      | "confirmItinerary"
      | "updateCompletedSlots"
      | "getTripReviews"
      | "getTripPlanningMemories"
      | "listTripTraces"
      | "reportIncident"
      | "resumeIncident"
      | "chooseIncident"
      | "getTripAlerts"
      | "resolveTripAlert"
      | "getTripSummary"
    >
  >;
export type NarrationApi = Pick<TourGuideApi, "narrate">;

export function createTourGuideApi(options: HttpClientOptions = {}): TourGuideApi {
  const transport = createConfiguredFetch(options);
  const client = createClient<paths>({ baseUrl: transport.baseUrl, fetch: transport.fetch });
  const agentTransport = createConfiguredFetch({ ...options, timeoutMs: options.agentTimeoutMs ?? AGENT_REQUEST_TIMEOUT_MS });
  const agentClient = createClient<paths>({ baseUrl: agentTransport.baseUrl, fetch: agentTransport.fetch });
  const intakeTransport = createConfiguredFetch({ ...options, timeoutMs: options.agentTimeoutMs ?? options.timeoutMs ?? AGENT_REQUEST_TIMEOUT_MS });
  const intakeClient = createClient<paths>({ baseUrl: intakeTransport.baseUrl, fetch: intakeTransport.fetch });

  return {
    async getTraceSummary(query: TraceSummaryQuery): Promise<TraceSummaryResponse> {
      const response = await client.GET("/api/trips/trace-summary", { params: { query } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async createTrip(body) {
      const response = await intakeClient.POST("/api/trips", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async updateTrip(tripId, body) {
      const response = await intakeClient.PATCH("/api/trips/{trip_id}/profile", { params: { path: { trip_id: tripId } }, body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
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
    async register(body: RegisterRequest): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/register", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async login(body: LoginRequest): Promise<AuthTokens> {
      const response = await client.POST("/api/auth/login", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AuthTokens;
    },
    async refresh(refreshToken: string): Promise<RefreshedAccessToken> {
      const response = await client.POST("/api/auth/refresh", { body: { refresh_token: refreshToken } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as RefreshedAccessToken;
    },
    async logout(refreshToken: string): Promise<void> {
      const response = await client.POST("/api/auth/logout", { body: { refresh_token: refreshToken } });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async requestPasswordReset(body) {
      const response = await client.POST("/api/auth/password-reset/request", { body });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async verifyPasswordReset(body) {
      const response = await client.POST("/api/auth/password-reset/verify", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async confirmPasswordReset(body) {
      const response = await client.POST("/api/auth/password-reset/confirm", { body });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async getDestinations(): Promise<DestinationCatalog> {
      const response = await client.GET("/api/destinations");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as DestinationCatalog;
    },
    async getDestinationPois(destinationId: string): Promise<DestinationPoiCatalog> {
      const response = await client.GET("/api/destinations/{destination_id}/pois", {
        params: { path: { destination_id: destinationId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as DestinationPoiCatalog;
    },
    async getDestinationRoutePaths(
      destinationId: string,
      legs: DestinationRouteLegInput[]
    ): Promise<DestinationRoutePathsResponse> {
      const response = await agentClient.POST("/api/destinations/{destination_id}/route-paths", {
        params: { path: { destination_id: destinationId } },
        body: {
          legs: legs.map((leg) => ({
            from_poi_id: leg.from_poi_id,
            to_poi_id: leg.to_poi_id,
            mode: leg.mode ?? "walking"
          }))
        }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as DestinationRoutePathsResponse;
    },
    async getDestinationWeather(destinationId: string, targetDate: string): Promise<DestinationWeatherResponse> {
      const response = await client.GET("/api/destinations/{destination_id}/weather", {
        params: { path: { destination_id: destinationId }, query: { target_date: targetDate } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as DestinationWeatherResponse;
    },
    async getDestinationRestrictions(
      destinationId: string,
      options?: { poiId?: string; radiusM?: number }
    ): Promise<DestinationRestrictionCatalog> {
      const response = await client.GET("/api/destinations/{destination_id}/restrictions", {
        params: {
          path: { destination_id: destinationId },
          query: options?.poiId
            ? { poi_id: options.poiId, radius_m: options.radiusM ?? 50 }
            : undefined
        }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as DestinationRestrictionCatalog;
    },
    async listGuideEntries(destinationId: string, query?: ListGuideQuery): Promise<GuideListResponse> {
      const response = await client.GET("/api/destinations/{destination_id}/guide", {
        params: { path: { destination_id: destinationId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as GuideListResponse;
    },
    async getGuideEntry(destinationId: string, docId: string, language?: GuideLanguage): Promise<GuideEntryDetail> {
      const response = await client.GET("/api/destinations/{destination_id}/guide/{doc_id}", {
        params: {
          path: { destination_id: destinationId, doc_id: docId },
          query: language ? { language } : undefined
        }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as GuideEntryDetail;
    },
    async getTrip(tripId: string): Promise<TripResponse> {
      const response = await client.GET("/api/trips/{trip_id}", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripResponse;
    },
    async updateTripTitle(tripId: string, body: UpdateTripRequest): Promise<TripResponse> {
      const response = await client.PATCH("/api/trips/{trip_id}", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripResponse;
    },
    async listTrips(query?: ListTripsQuery): Promise<TripListResponse> {
      const response = await client.GET("/api/trips", query ? { params: { query } } : undefined);
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripListResponse;
    },
    async deleteTrip(tripId: string): Promise<void> {
      const response = await client.DELETE("/api/trips/{trip_id}", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async createTripProfile(body: CreateTripProfileRequest): Promise<TripProfileResponse> {
      const response = await agentClient.POST("/api/trips", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripProfileResponse;
    },
    async updateTripProfile(tripId: string, body: UpdateTripProfileRequest): Promise<TripProfileResponse> {
      const response = await agentClient.PATCH("/api/trips/{trip_id}/profile", { params: { path: { trip_id: tripId } }, body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripProfileResponse;
    },
    async createTripSuggestions(tripId: string, expectedVersion: number, signal?: AbortSignal): Promise<TripSuggestionsResponse> {
      const response = await agentClient.POST("/api/trips/{trip_id}/suggestions", {
        params: { path: { trip_id: tripId } },
        body: { expected_version: expectedVersion },
        signal
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripSuggestionsResponse;
    },
    async createItinerary(tripId, expectedVersion, signal, sessionConstraintIds, excludedMemoryIds) {
      const response = await agentClient.POST("/api/trips/{trip_id}/itinerary", {
        params: { path: { trip_id: tripId } },
        body: itineraryRequest(expectedVersion, sessionConstraintIds, excludedMemoryIds),
        signal
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryResponse;
    },
    async patchItinerary(tripId: string, body: PatchItineraryRequest): Promise<PatchItineraryResponse> {
      const response = await agentClient.PATCH("/api/trips/{trip_id}/itinerary", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as PatchItineraryResponse;
    },
    async replanItinerary(tripId: string, body: ReplanItineraryRequest, signal?: AbortSignal): Promise<ItineraryResponse> {
      const response = await agentClient.POST("/api/trips/{trip_id}/itinerary/replan", {
        params: { path: { trip_id: tripId } },
        body,
        signal
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryResponse;
    },
    async confirmItinerary(tripId: string, expectedVersion: number, acknowledgeHighFindings = false): Promise<TripResponse> {
      const response = await client.POST("/api/trips/{trip_id}/itinerary/confirm", {
        params: { path: { trip_id: tripId } },
        body: { expected_version: expectedVersion, acknowledge_high_findings: acknowledgeHighFindings }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripResponse;
    },
    async updateCompletedSlots(tripId: string, body: UpdateCompletedSlotsRequest): Promise<CompletedSlotsResponse> {
      const response = await client.POST("/api/trips/{trip_id}/completed-slots", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as CompletedSlotsResponse;
    },
    async listTripTraces(tripId: string, query?: ListTraceQuery): Promise<TracePage> {
      const response = await client.GET("/api/trips/{trip_id}/traces", {
        params: { path: { trip_id: tripId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async getTripReviews(tripId: string): Promise<TripReviews> {
      const response = await client.GET("/api/trips/{trip_id}/reviews", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripReviews;
    },
    async getTripPlanningMemories(tripId, signal) {
      const response = await client.GET("/api/trips/{trip_id}/planning-memories", {
        params: { path: { trip_id: tripId } },
        signal
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async reportIncident(tripId, body, signal) {
      const response = await agentClient.POST("/api/trips/{trip_id}/incident/report", { params: { path: { trip_id: tripId } }, body, signal });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async resumeIncident(tripId) {
      const response = await client.POST("/api/trips/{trip_id}/incident/resume", { params: { path: { trip_id: tripId } } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async chooseIncident(tripId, body) {
      const response = await client.POST("/api/trips/{trip_id}/incident/choose", { params: { path: { trip_id: tripId } }, body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data!;
    },
    async getTripAlerts(tripId: string, status?: "open" | "resolved" | "dismissed"): Promise<TripAlerts> {
      const response = await client.GET("/api/trips/{trip_id}/alerts", {
        params: { path: { trip_id: tripId }, query: status ? { status } : undefined }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripAlerts;
    },
    async resolveTripAlert(tripId: string, tripAlertId: string, body: ResolveTripAlertRequest): Promise<TripAlert> {
      const response = await client.POST("/api/trips/{trip_id}/alerts/{trip_alert_id}/resolve", {
        params: { path: { trip_id: tripId, trip_alert_id: tripAlertId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripAlert;
    },
    async getTripSummary(tripId: string): Promise<TripSummary> {
      const response = await client.GET("/api/trips/{trip_id}/summary", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripSummary;
    },
    async startItineraryRun(tripId, expectedVersion, sessionConstraintIds, excludedMemoryIds) {
      const response = await client.POST("/api/trips/{trip_id}/itinerary/runs", {
        params: { path: { trip_id: tripId } },
        body: itineraryRequest(expectedVersion, sessionConstraintIds, excludedMemoryIds)
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryRunStatusResponse;
    },
    async startReplanRun(tripId: string, body: ReplanItineraryRequest): Promise<ItineraryRunStatusResponse> {
      const response = await agentClient.POST("/api/trips/{trip_id}/itinerary/replan/runs", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryRunStatusResponse;
    },
    async getItineraryRunStatus(tripId: string, runId: string): Promise<ItineraryRunStatusResponse> {
      const response = await client.GET("/api/trips/{trip_id}/itinerary/runs/{run_id}", {
        params: { path: { trip_id: tripId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryRunStatusResponse;
    },
    async cancelItineraryRun(tripId: string, runId: string): Promise<ItineraryRunStatusResponse> {
      const response = await client.POST("/api/trips/{trip_id}/itinerary/runs/{run_id}/cancel", {
        params: { path: { trip_id: tripId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryRunStatusResponse;
    },
    async narrate(body: NarrationRequest): Promise<NarrationResponse> {
      // Retrieval + model generation can take longer than the 10 s default: use the agent client.
      const response = await agentClient.POST("/api/narration", { body: { language: "auto", preferred_language: "vi", poi_ids: [], intent: "auto", ...body } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as NarrationResponse;
    },
    async startNarrationRun(body: NarrationRequest): Promise<NarrationRunResponse> {
      const response = await client.POST("/api/narration/runs", { body: { language: "auto", preferred_language: "vi", poi_ids: [], intent: "auto", ...body } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as NarrationRunResponse;
    },
    async getNarrationRun(runId: string, destinationId: string): Promise<NarrationRunResponse> {
      const response = await client.GET("/api/narration/runs/{run_id}", { params: { path: { run_id: runId }, query: { destination_id: destinationId } } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as NarrationRunResponse;
    },
    async listSessionChatPlanJobs(agentSessionId) {
      const response = await client.GET("/api/narration/sessions/{agent_session_id}/plan-jobs", {
        params: { path: { agent_session_id: agentSessionId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ChatPlanJobs;
    },
    async getChatPlanJob(jobId) {
      const response = await client.GET("/api/narration/plan-jobs/{job_id}", {
        params: { path: { job_id: jobId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ChatPlanJob;
    },
    async cancelChatPlanJob(jobId) {
      const response = await client.POST("/api/narration/plan-jobs/{job_id}/cancel", {
        params: { path: { job_id: jobId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ChatPlanJob;
    },
    async getProfile(): Promise<UserProfile> {
      const response = await client.GET("/api/profile");
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as UserProfile;
    },
    async updateProfile(body: UpdateUserProfileRequest): Promise<UserProfile> {
      const response = await client.PATCH("/api/profile", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as UserProfile;
    },
    async listAgentSessions(query: ListAgentSessionsQuery = {}): Promise<AgentSessionPage> {
      const response = await client.GET("/api/agent-sessions", { params: { query } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSessionPage;
    },
    async createAgentSession(body: CreateAgentSessionRequest): Promise<AgentSession> {
      const response = await client.POST("/api/agent-sessions", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async updateAgentSession(agentSessionId: string, body: UpdateAgentSessionRequest): Promise<AgentSession> {
      const response = await client.PATCH("/api/agent-sessions/{agent_session_id}", {
        params: { path: { agent_session_id: agentSessionId } },
        body
      });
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
    async deleteAgentSession(agentSessionId: string): Promise<void> {
      const response = await client.DELETE("/api/agent-sessions/{agent_session_id}", {
        params: { path: { agent_session_id: agentSessionId } }
      });
      if (!response.response.ok) await throwForApiError(response.response, response.error);
    },
    async listSessionMessages(agentSessionId: string, query?: ListMessagesQuery): Promise<MessagePage> {
      const response = await client.GET("/api/agent-sessions/{agent_session_id}/messages", {
        params: { path: { agent_session_id: agentSessionId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as MessagePage;
    },
    async getSessionPlanState(agentSessionId: string): Promise<SessionPlanState> {
      const response = await client.GET("/api/agent-sessions/{agent_session_id}/plan-state", {
        params: { path: { agent_session_id: agentSessionId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as SessionPlanState;
    },
    async getItineraryProposal(sessionId: string, proposalId: string): Promise<ItineraryProposal> {
      const response = await client.GET("/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}", {
        params: { path: { session_id: sessionId, proposal_id: proposalId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryProposal;
    },
    async confirmItineraryProposal(
      sessionId: string,
      proposalId: string,
      body: ConfirmItineraryProposalRequest
    ): Promise<ItineraryProposalResult> {
      const response = await client.POST(
        "/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
        {
          params: { path: { session_id: sessionId, proposal_id: proposalId } },
          body: {
            revision: body.revision,
            digest: body.digest,
            idempotency_key: body.idempotency_key,
            acknowledge_high_findings: body.acknowledge_high_findings ?? false
          }
        }
      );
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryProposalResult;
    },
    async cancelItineraryProposal(sessionId: string, proposalId: string): Promise<ItineraryProposal> {
      const response = await client.POST(
        "/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/cancel",
        {
          params: { path: { session_id: sessionId, proposal_id: proposalId } }
        }
      );
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as ItineraryProposal;
    },
    async createSessionMessage(agentSessionId: string, content: string): Promise<Message> {
      const response = await client.POST("/api/agent-sessions/{agent_session_id}/messages", { params: { path: { agent_session_id: agentSessionId } }, body: { content, role: "user" } });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as Message;
    },
    async createTripAssistantSession(tripId: string, body: TripAssistantSessionRequest = {}): Promise<AgentSession> {
      const response = await agentClient.POST("/api/trips/{trip_id}/assistant/sessions", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async listTripAssistantSessions(tripId: string): Promise<AgentSessionPage> {
      const response = await client.GET("/api/trips/{trip_id}/assistant/sessions", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSessionPage;
    },
    async listTripAssistantMessages(tripId: string, agentSessionId: string, query?: ListTripAssistantMessagesQuery): Promise<MessagePage> {
      const response = await client.GET("/api/trips/{trip_id}/assistant/sessions/{agent_session_id}/messages", {
        params: { path: { trip_id: tripId, agent_session_id: agentSessionId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as MessagePage;
    },
    async sendTripAssistantMessage(tripId: string, agentSessionId: string, body: TripAssistantMessageRequest): Promise<TripAssistantMessageResponse> {
      const response = await agentClient.POST("/api/trips/{trip_id}/assistant/sessions/{agent_session_id}/messages", {
        params: { path: { trip_id: tripId, agent_session_id: agentSessionId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripAssistantMessageResponse;
    },
    async getTripCompanion(tripId: string): Promise<TripCompanion> {
      const response = await client.GET("/api/trips/{trip_id}/companion", {
        params: { path: { trip_id: tripId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripCompanion;
    },
    async listCompanionMessages(tripId: string, query?: ListCompanionMessagesQuery): Promise<MessagePage> {
      const response = await client.GET("/api/trips/{trip_id}/companion/messages", {
        params: { path: { trip_id: tripId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as MessagePage;
    },
    async startCompanionRun(tripId: string, body: CompanionRunRequest): Promise<CompanionRun> {
      const response = await agentClient.POST("/api/trips/{trip_id}/companion/runs", {
        params: { path: { trip_id: tripId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as CompanionRun;
    },
    async getCompanionRun(tripId: string, runId: string): Promise<CompanionRun> {
      const response = await client.GET("/api/trips/{trip_id}/companion/runs/{run_id}", {
        params: { path: { trip_id: tripId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as CompanionRun;
    },
    async cancelCompanionRun(tripId: string, runId: string): Promise<CompanionRun> {
      const response = await client.POST("/api/trips/{trip_id}/companion/runs/{run_id}/cancel", {
        params: { path: { trip_id: tripId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as CompanionRun;
    },
    async createAssistantChatSession(body: CreateAssistantChatSessionRequest = {}): Promise<AgentSession> {
      const response = await client.POST("/api/assistant-chat/sessions", { body });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    },
    async getAssistantChatSession(sessionId: string): Promise<AssistantSessionState> {
      const response = await client.GET("/api/assistant-chat/sessions/{session_id}", {
        params: { path: { session_id: sessionId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AssistantSessionState;
    },
    async startAssistantChatRun(sessionId: string, body: AssistantRunRequest): Promise<AssistantRunResponse> {
      const response = await agentClient.POST("/api/assistant-chat/sessions/{session_id}/runs", {
        params: { path: { session_id: sessionId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AssistantRunResponse;
    },
    async getAssistantChatRun(sessionId: string, runId: string): Promise<AssistantRunResponse> {
      const response = await client.GET("/api/assistant-chat/sessions/{session_id}/runs/{run_id}", {
        params: { path: { session_id: sessionId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AssistantRunResponse;
    },
    async cancelAssistantChatRun(sessionId: string, runId: string): Promise<AssistantRunResponse> {
      const response = await client.POST("/api/assistant-chat/sessions/{session_id}/runs/{run_id}/cancel", {
        params: { path: { session_id: sessionId, run_id: runId } }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AssistantRunResponse;
    },
    async listAssistantChatTripChoices(
      sessionId: string,
      query?: ListAssistantChatTripChoicesQuery
    ): Promise<TripChoicePage> {
      const response = await client.GET("/api/assistant-chat/sessions/{session_id}/trip-choices", {
        params: { path: { session_id: sessionId }, query }
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as TripChoicePage;
    },
    async selectAssistantChatTrip(sessionId: string, body: SelectTripRequest): Promise<AgentSession> {
      const response = await client.POST("/api/assistant-chat/sessions/{session_id}/trip-selection", {
        params: { path: { session_id: sessionId } },
        body
      });
      if (!response.response.ok || !response.data) await throwForApiError(response.response, response.error);
      return response.data as AgentSession;
    }
  };
}
