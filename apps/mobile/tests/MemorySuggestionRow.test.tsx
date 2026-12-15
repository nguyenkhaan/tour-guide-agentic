import { act, fireEvent, render, screen } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import type { MemoryApi } from "../src/api/client/memoryApi";
import { MemorySuggestionRow } from "../src/components/conversation/MemorySuggestionRow";
import { memoryProposal, memorySuggestion } from "./fixtures/memorySuggestion";

function makeMemoryApi(overrides: Partial<MemoryApi> = {}) {
  return {
    confirmMemoryProposal: jest.fn().mockResolvedValue({ memory_id: "mem-1" }),
    declineMemoryProposal: jest.fn().mockResolvedValue(undefined),
    ...overrides
  };
}

describe("MemorySuggestionRow", () => {
  it("renders natural Vietnamese prompt, scope/retention preview, and distinct Save/Cancel labels", () => {
    const proposal = memoryProposal({
      scope: "global",
      retention_days: 90,
      value: { preference: "like", cuisine_or_dish: "ăn chay" }
    });
    render(
      <MemorySuggestionRow
        memoryApi={makeMemoryApi()}
        onNeedsDialog={jest.fn()}
        suggestion={memorySuggestion(proposal)}
      />
    );

    expect(
      screen.getByText(
        "Tôi thấy bạn thích ăn chay, bạn có muốn lưu sở thích này cho những lần tư vấn sau?"
      )
    ).toBeTruthy();
    expect(screen.getByText("Tất cả chuyến đi · Lưu tối đa 90 ngày")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Lưu sở thích" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hủy lưu sở thích" })).toBeTruthy();
  });

  it("saves a normal non-conflicting preference only after server confirm resolves", async () => {
    let resolveConfirm!: () => void;
    const confirmMemoryProposal = jest.fn(
      () => new Promise<never>((resolve) => { resolveConfirm = () => resolve({} as never); })
    );
    const onResolved = jest.fn();
    const proposal = memoryProposal();

    render(
      <MemorySuggestionRow
        memoryApi={makeMemoryApi({ confirmMemoryProposal })}
        onNeedsDialog={jest.fn()}
        onResolved={onResolved}
        suggestion={memorySuggestion(proposal)}
      />
    );

    fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
    expect(confirmMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id, {
      consent_to_sensitive_storage: false
    });
    expect(screen.queryByText("Đã lưu sở thích cho các lần tư vấn sau.")).toBeNull();
    expect(onResolved).not.toHaveBeenCalled();

    await act(async () => { resolveConfirm(); });
    expect(await screen.findByText("Đã lưu sở thích cho các lần tư vấn sau.")).toBeTruthy();
    expect(onResolved).toHaveBeenCalledWith(proposal.proposal_id, "saved");
  });

  it("opens separate consent dialog for sensitive preferences and never calls confirm directly", () => {
    const memoryApi = makeMemoryApi();
    const onNeedsDialog = jest.fn();
    const sensitiveProposal = memoryProposal({
      kind: "dietary_allergy",
      sensitivity: "sensitive",
      requires_sensitive_consent: true,
      retention_days: 30,
      value: { item: "peanut", label_vi: "đậu phộng", severity: "high", note: null }
    });

    render(
      <MemorySuggestionRow
        memoryApi={memoryApi}
        onNeedsDialog={onNeedsDialog}
        suggestion={memorySuggestion(sensitiveProposal)}
      />
    );

    expect(screen.getByText("Tất cả chuyến đi · Lưu tối đa 30 ngày · cần xác nhận riêng")).toBeTruthy();
    fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));

    expect(onNeedsDialog).toHaveBeenCalledTimes(1);
    expect(onNeedsDialog.mock.calls[0][0]).toEqual(sensitiveProposal);
    expect(memoryApi.confirmMemoryProposal).not.toHaveBeenCalled();
  });

  it("opens conflict replacement dialog when conflicting_memory_ids is non-empty", () => {
    const memoryApi = makeMemoryApi();
    const onNeedsDialog = jest.fn();
    const conflictingProposal = memoryProposal({
      conflicting_memory_ids: ["mem-existing-1"]
    });

    render(
      <MemorySuggestionRow
        memoryApi={memoryApi}
        onNeedsDialog={onNeedsDialog}
        suggestion={memorySuggestion(conflictingProposal)}
      />
    );

    fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
    expect(onNeedsDialog).toHaveBeenCalledTimes(1);
    expect(memoryApi.confirmMemoryProposal).not.toHaveBeenCalled();
  });

  it("declines via DELETE endpoint without writing memory", async () => {
    const memoryApi = makeMemoryApi();
    const onResolved = jest.fn();
    const proposal = memoryProposal();

    render(
      <MemorySuggestionRow
        memoryApi={memoryApi}
        onNeedsDialog={jest.fn()}
        onResolved={onResolved}
        suggestion={memorySuggestion(proposal)}
      />
    );

    await act(async () => {
      fireEvent.press(screen.getByRole("button", { name: "Hủy lưu sở thích" }));
    });

    expect(memoryApi.declineMemoryProposal).toHaveBeenCalledWith(proposal.proposal_id);
    expect(memoryApi.confirmMemoryProposal).not.toHaveBeenCalled();
    expect(screen.getByText("Đã hủy lưu sở thích.")).toBeTruthy();
    expect(onResolved).toHaveBeenCalledWith(proposal.proposal_id, "declined");
  });

  it("disables actions for expired proposals and handles 404/409 gracefully without replaying private text", async () => {
    const expiredProposal = memoryProposal({
      confirmation_expires_at: new Date(Date.now() - 10_000).toISOString(),
      source: "Tôi dị ứng đậu phộng nặng"
    });
    const memoryApi = makeMemoryApi();
    const first = render(
      <MemorySuggestionRow
        memoryApi={memoryApi}
        onNeedsDialog={jest.fn()}
        suggestion={memorySuggestion(expiredProposal)}
      />
    );

    expect(first.getByText(/Đề xuất lưu sở thích đã hết hạn/)).toBeTruthy();
    expect(first.getByRole("button", { name: "Lưu sở thích" }).props.accessibilityState?.disabled).toBe(true);
    expect(first.getByRole("button", { name: "Hủy lưu sở thích" }).props.accessibilityState?.disabled).toBe(true);
    expect(first.queryByText(/đậu phộng/)).toBeNull();
    first.unmount();

    const activeProposal = memoryProposal();
    const memoryApi404 = makeMemoryApi({
      confirmMemoryProposal: jest.fn().mockRejectedValue(new ApiClientError("validation_error", "Gone", 404))
    });
    render(
      <MemorySuggestionRow
        memoryApi={memoryApi404}
        onNeedsDialog={jest.fn()}
        suggestion={memorySuggestion(activeProposal)}
      />
    );

    await act(async () => {
      fireEvent.press(screen.getByRole("button", { name: "Lưu sở thích" }));
    });
    expect(screen.getByText(/Đề xuất lưu sở thích đã hết hạn/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Lưu sở thích" }).props.accessibilityState?.disabled).toBe(true);
  });
});
