import { fireEvent, render, screen } from "@testing-library/react-native";
import type { ComponentType } from "react";

type CardModule = {
  ApprovalRequestCard?: ComponentType<any>;
};

let cardModule: CardModule | null = null;
let loadError: Error | null = null;

try {
  // Dynamic require keeps the RED suite loadable while the component is still absent.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  cardModule = require("../src/features/assistant_chat/components/ApprovalRequestCard");
} catch (error) {
  loadError = error instanceof Error ? error : new Error(String(error));
}

const timestamp = "2026-12-15T09:00:00Z";

function approval(overrides: Record<string, unknown> = {}) {
  return {
    approval_id: "approval-create-1",
    action_type: "create_itinerary",
    status: "pending",
    title: "Xác nhận lịch trình Đà Lạt",
    summary: "Bản nháp 2 ngày đã sẵn sàng để lưu.",
    references: {
      destination_id: "da-lat",
      trip_id: null,
      expected_version: null,
      memory_proposal_id: null
    },
    itinerary_preview: {
      days: [
        {
          day_number: 1,
          date: "2026-12-20",
          slots: [
            {
              slot_id: "day-1-slot-1",
              poi_id: "da-lat:poi:002",
              poi_name: "Ga Đà Lạt",
              destination_id: "da-lat",
              start_time: "08:30:00",
              end_time: "10:00:00",
              cost_vnd: 850000,
              cost_source: "synthetic-source",
              price_status: "unverified",
              opening_hours_status: "unverified"
            }
          ]
        }
      ],
      costs: {
        total_cost_vnd: 850000,
        unverified_cost_vnd: 850000,
        has_incomplete_budget: false,
        has_unverified_cost: true
      },
      warnings: ["lodging_hours_unverified"],
      review_findings: ["Khoảng cách di chuyển đã được kiểm tra."]
    },
    adjustment_preview: null,
    memory_preview: null,
    expires_at: timestamp,
    ...overrides
  };
}

function renderCard(props: Record<string, unknown>) {
  if (!cardModule?.ApprovalRequestCard) {
    throw new Error(
      `ApprovalRequestCard is not implemented yet${loadError ? `: ${loadError.message}` : ""}`
    );
  }
  const Card = cardModule.ApprovalRequestCard;
  return render(<Card {...props} />);
}

it("exports the standardized approval card component", () => {
  expect(loadError).toBeNull();
  expect(cardModule?.ApprovalRequestCard).toBeDefined();
});

it("renders the full create-itinerary preview with verified and unverified costs", () => {
  renderCard({ approval: approval(), onConfirm: jest.fn(), onCancel: jest.fn() });

  expect(screen.getByText("Xác nhận lịch trình Đà Lạt")).toBeTruthy();
  expect(screen.getByText("Bản nháp 2 ngày đã sẵn sàng để lưu.")).toBeTruthy();
  expect(screen.getByText("Ga Đà Lạt")).toBeTruthy();
  expect(screen.getByText(/850\.000|850,000/)).toBeTruthy();
  expect(screen.getByText(/chưa xác (thực|minh)/i)).toBeTruthy();
  expect(screen.queryByText(/lodging_hours_unverified/)).toBeNull();
  expect(screen.queryByText(/Khoảng cách di chuyển/)).toBeNull();
  fireEvent.press(screen.getByTestId("assistant-approval-warnings-approval-create-1"));
  fireEvent.press(screen.getByTestId("assistant-approval-findings-approval-create-1"));
  expect(screen.getByText(/lodging_hours_unverified/)).toBeTruthy();
  expect(screen.getByText(/Khoảng cách di chuyển/)).toBeTruthy();
  fireEvent.press(screen.getByTestId("assistant-approval-warnings-approval-create-1"));
  expect(screen.queryByText(/lodging_hours_unverified/)).toBeNull();
});

it("shows approved details from the confirmed request", () => {
  renderCard({ approval: approval({ status: "approved" }), onConfirm: jest.fn(), onCancel: jest.fn() });
  expect(screen.getByText(/Đề xuất đã được phê duyệt/)).toBeTruthy();
  expect(screen.getByText("Ga Đà Lạt")).toBeTruthy();
});

it("calls confirm and cancel with the server-issued approval id", () => {
  const onConfirm = jest.fn();
  const onCancel = jest.fn();
  renderCard({ approval: approval(), onConfirm, onCancel });

  fireEvent.press(screen.getByTestId("assistant-approval-confirm-approval-create-1"));
  fireEvent.press(screen.getByTestId("assistant-approval-cancel-approval-create-1"));

  expect(onConfirm).toHaveBeenCalledWith("approval-create-1", { consent_to_sensitive_storage: false });
  expect(onCancel).toHaveBeenCalledWith("approval-create-1");
});

it("disables both actions while a confirm or cancel request is in flight", () => {
  const onConfirm = jest.fn();
  const onCancel = jest.fn();
  renderCard({ approval: approval(), onConfirm, onCancel, busy: true });

  const confirm = screen.getByTestId("assistant-approval-confirm-approval-create-1");
  const cancel = screen.getByTestId("assistant-approval-cancel-approval-create-1");
  expect(confirm.props.accessibilityState?.disabled ?? confirm.props.disabled).toBe(true);
  expect(cancel.props.accessibilityState?.disabled ?? cancel.props.disabled).toBe(true);
  fireEvent.press(confirm);
  fireEvent.press(cancel);
  expect(onConfirm).not.toHaveBeenCalled();
  expect(onCancel).not.toHaveBeenCalled();
});

it("requires explicit sensitive consent before confirming a sensitive memory proposal", () => {
  const onConfirm = jest.fn();
  renderCard({
    approval: approval({
      action_type: "memory_save",
      itinerary_preview: null,
      memory_preview: {
        statement: "Tôi bị dị ứng đậu phộng.",
        requires_sensitive_consent: true
      }
    }),
    onConfirm,
    onCancel: jest.fn()
  });

  const confirm = screen.getByTestId("assistant-approval-confirm-approval-create-1");
  expect(confirm.props.accessibilityState?.disabled ?? confirm.props.disabled).toBe(true);
  fireEvent.press(confirm);
  expect(onConfirm).not.toHaveBeenCalled();
  fireEvent(
    screen.getByTestId("assistant-approval-sensitive-consent-approval-create-1"),
    "valueChange",
    true
  );
  fireEvent.press(screen.getByTestId("assistant-approval-confirm-approval-create-1"));
  expect(onConfirm).toHaveBeenCalledWith("approval-create-1", { consent_to_sensitive_storage: true });
});

it("shows the 409 conflict notice inline and keeps the card actionable", () => {
  renderCard({
    approval: approval({ status: "conflict" }),
    error: "Xung đột phiên bản: lịch trình đã thay đổi.",
    onConfirm: jest.fn(),
    onCancel: jest.fn()
  });

  expect(screen.getByText(/Xung đột phiên bản/)).toBeTruthy();
  expect(screen.getByText("Xung đột")).toBeTruthy();
  expect(screen.getByTestId("assistant-approval-confirm-approval-create-1")).toBeTruthy();
});

