import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { fireEvent, render, screen } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import {
  createTourGuideApi,
  type AgentSession,
  type AssistantChatTurnResponse,
  type TripSelection,
} from "../src/api/client/tourGuideApi";
import { ApprovalRequestCard } from "../src/features/assistant_chat/components/ApprovalRequestCard";
import { AssistantChatScreen } from "../src/features/assistant_chat/screens/AssistantChatScreen";
import { AuthProvider } from "../src/features/auth/AuthContext";
import type { RootStackParamList } from "../src/navigation/types";

jest.mock("../src/navigation/tripRouting", () => ({ openTripFromAnyTab: jest.fn() }));

const Stack = createNativeStackNavigator<RootStackParamList>();
const timestamp = "2026-12-15T09:00:00Z";

function adjustApproval(overrides: Record<string, unknown> = {}) {
  return {
    approval_id: "approval-adjust-1",
    action_type: "adjust_itinerary" as const,
    status: "pending" as const,
    title: "Xác nhận điều chỉnh lịch trình",
    summary: "Các thay đổi đã được tính toán trên máy chủ và chờ bạn xác nhận.",
    references: {
      destination_id: "da-lat",
      trip_id: "trip-1",
      expected_version: 1,
      memory_proposal_id: null,
    },
    itinerary_preview: null,
    adjustment_preview: {
      days: [],
      diff: [
        {
          field: "budget",
          change: "budget" as const,
          before: null,
          after: "8000000",
        },
      ],
      costs: {
        total_cost_vnd: null,
        unverified_cost_vnd: null,
        has_incomplete_budget: true,
        has_unverified_cost: true,
      },
      warnings: [],
      review_findings: [],
    },
    memory_preview: null,
    expires_at: timestamp,
    ...overrides,
  };
}

describe("ApprovalRequestCard & AssistantChatScreen reviewer regressions", () => {
  it("renders 'chưa có' instead of '0 ₫' when budget before/after is null or empty", () => {
    render(
      <ApprovalRequestCard
        approval={adjustApproval({
          adjustment_preview: {
            days: [],
            diff: [
              { field: "budget", change: "budget", before: null, after: "8000000" },
              { field: "budget", change: "budget", before: "", after: null },
            ],
            costs: {
              total_cost_vnd: null,
              unverified_cost_vnd: null,
              has_incomplete_budget: true,
              has_unverified_cost: true,
            },
            warnings: [],
            review_findings: [],
          },
        })}
        onCancel={jest.fn()}
        onConfirm={jest.fn()}
      />
    );

    expect(screen.getByText("Ngân sách: chưa có → 8.000.000 ₫")).toBeTruthy();
    expect(screen.getByText("Ngân sách: chưa có → chưa có")).toBeTruthy();
    expect(screen.queryByText(/0 ₫(?!\s|$)/)).toBeNull();
    expect(screen.queryByText(/Ngân sách:\s*0 ₫/)).toBeNull();
  });

  it("updates the approval badge to 'Xung đột' when confirm returns 409", async () => {
    const session: AgentSession = {
      agent_session_id: "assistant-session-409",
      kind: "assistant_chat",
      status: "active",
      created_at: timestamp,
      updated_at: timestamp,
    };
    const turn: AssistantChatTurnResponse = {
      run_id: "run-409",
      user_message: {
        agent_session_id: session.agent_session_id,
        message_id: "user-409",
        role: "user",
        content: "Đổi ngân sách",
        created_at: timestamp,
      },
      assistant_message: {
        agent_session_id: session.agent_session_id,
        message_id: "assistant-409",
        role: "assistant",
        content: "Vui lòng xác nhận điều chỉnh.",
        created_at: timestamp,
        approval_requests: [adjustApproval()],
      },
    };
    const api = {
      ...createTourGuideApi(),
      getAgentSession: jest.fn().mockResolvedValue(session),
      createAssistantChatSession: jest.fn().mockResolvedValue(session),
      sendAssistantChatMessage: jest.fn().mockResolvedValue(turn),
      confirmAssistantApproval: jest
        .fn()
        .mockRejectedValueOnce(new ApiClientError("conflict", "stale version", 409)),
      cancelAssistantApproval: jest.fn(),
      selectAssistantTrip: jest.fn(),
      listSessionMessages: jest.fn().mockResolvedValue({ items: [] }),
      updateAgentSession: jest.fn().mockResolvedValue(session),
      getDestinations: jest.fn().mockResolvedValue({ items: [] }),
      getDestinationPois: jest.fn().mockResolvedValue({ items: [] }),
    };

    render(
      <AuthProvider api={api}>
        <NavigationContainer>
          <Stack.Navigator screenOptions={{ headerShown: false }}>
            <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
          </Stack.Navigator>
        </NavigationContainer>
      </AuthProvider>
    );

    fireEvent.changeText(screen.getByTestId("assistant-chat-input"), "Đổi ngân sách");
    fireEvent.press(screen.getByTestId("assistant-chat-send"));

    expect(await screen.findByText("Đang chờ")).toBeTruthy();
    fireEvent.press(screen.getByTestId("assistant-approval-confirm-approval-adjust-1"));

    expect(await screen.findByText("Xung đột")).toBeTruthy();
    expect(screen.queryByText("Đang chờ")).toBeNull();
    expect(screen.getByText(/Phiên bản lịch trình không còn khớp/)).toBeTruthy();
    const confirm = screen.getByTestId("assistant-approval-confirm-approval-adjust-1");
    const cancel = screen.getByTestId("assistant-approval-cancel-approval-adjust-1");
    expect(confirm).toBeDisabled();
    expect(cancel).toBeDisabled();
    fireEvent.press(confirm);
    fireEvent.press(cancel);
    expect(api.confirmAssistantApproval).toHaveBeenCalledTimes(1);
    expect(api.cancelAssistantApproval).not.toHaveBeenCalled();
  });

  it.each(["explicit IDs without new cards", "new cards without metadata"])(
    "closes older cards in the open chat using %s",
    async (scenario) => {
      const session: AgentSession = {
        agent_session_id: "session-supersession",
        kind: "assistant_chat",
        status: "active",
        created_at: timestamp,
        updated_at: timestamp,
      };
      const picker = (suffix: string): TripSelection => ({
        selection_id: `picker-${suffix}`,
        status: "active",
        selected_trip_id: null,
        items: [{ trip_id: `trip-${suffix}`, title: `Chuyến ${suffix}`, status: "draft" }],
      });
      const makeTurn = (suffix: string, cards: Partial<AssistantChatTurnResponse["assistant_message"]>): AssistantChatTurnResponse => ({
        run_id: `run-${suffix}`,
        user_message: {
          agent_session_id: session.agent_session_id,
          message_id: `user-${suffix}`,
          role: "user",
          content: `Yêu cầu ${suffix}`,
          created_at: timestamp,
        },
        assistant_message: {
          agent_session_id: session.agent_session_id,
          message_id: `assistant-${suffix}`,
          role: "assistant",
          content: `Trả lời ${suffix}`,
          created_at: timestamp,
          ...cards,
        },
      });
      const explicit = scenario === "explicit IDs without new cards";
      const first = makeTurn("first", {
        approval_requests: [adjustApproval(), {
          ...adjustApproval(),
          approval_id: "memory-approval",
          action_type: "memory_save",
          adjustment_preview: null,
          memory_preview: { statement: "Thích đi dạo", requires_sensitive_consent: false },
        }],
        trip_selection: picker("old"),
      });
      const second = makeTurn("second", explicit ? {
        metadata_json: {
          superseded_approval_ids: ["approval-adjust-1"],
          superseded_selection_ids: ["picker-old"],
        },
      } : {
        approval_requests: [adjustApproval({ approval_id: "approval-new" })],
        trip_selection: picker("new"),
      });
      const api = {
        ...createTourGuideApi(),
        createAssistantChatSession: jest.fn().mockResolvedValue(session),
        sendAssistantChatMessage: jest.fn().mockResolvedValueOnce(first).mockResolvedValueOnce(second),
        listSessionMessages: jest.fn().mockResolvedValue({ items: [] }),
        getDestinations: jest.fn().mockResolvedValue({ items: [] }),
      };
      render(
        <AuthProvider api={api}>
          <NavigationContainer>
            <Stack.Navigator screenOptions={{ headerShown: false }}>
              <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
            </Stack.Navigator>
          </NavigationContainer>
        </AuthProvider>
      );

      const send = (content: string) => {
        fireEvent.changeText(screen.getByTestId("assistant-chat-input"), content);
        fireEvent.press(screen.getByTestId("assistant-chat-send"));
      };
      send(first.user_message.content);
      expect(await screen.findByTestId("assistant-approval-confirm-approval-adjust-1")).toBeEnabled();
      expect(screen.getByTestId("assistant-trip-select-trip-old")).toBeEnabled();

      send(second.user_message.content);
      expect(await screen.findByText(second.assistant_message.content)).toBeTruthy();
      expect(screen.getByTestId("assistant-approval-confirm-approval-adjust-1")).toBeDisabled();
      expect(screen.getByTestId("assistant-approval-cancel-approval-adjust-1")).toBeDisabled();
      expect(screen.getByTestId("assistant-trip-select-trip-old")).toBeDisabled();
      expect(screen.getByTestId("assistant-approval-confirm-memory-approval")).toBeEnabled();
      if (!explicit) {
        expect(screen.getByTestId("assistant-approval-confirm-approval-new")).toBeEnabled();
        expect(screen.getByTestId("assistant-trip-select-trip-new")).toBeEnabled();
      }
      expect(api.listSessionMessages).not.toHaveBeenCalled();
    },
  );
});
