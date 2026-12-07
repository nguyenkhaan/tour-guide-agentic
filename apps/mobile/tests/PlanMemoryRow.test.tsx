import { act, fireEvent, render, screen } from "@testing-library/react-native";

import { ApiClientError } from "../src/api/client/errors";
import { PlanMemoryRow } from "../src/features/guide/components/PlanMemoryRow";
import { memoryProposal } from "./fixtures/memorySuggestion";

const pace = memoryProposal({
  proposal_id: "00000000-0000-4000-8000-000000000031", kind: "pace",
  value: { preferred_pace: "relaxed" }, source: "mình thích đi chậm"
});
const food = memoryProposal({ proposal_id: "00000000-0000-4000-8000-000000000032" });

function mount(proposals = [pace, food]) {
  const handlers = {
    onSave: jest.fn().mockResolvedValue(undefined),
    onDiscard: jest.fn().mockResolvedValue(undefined),
    onNeedsDialog: jest.fn()
  };
  render(<PlanMemoryRow proposals={proposals} disabled={false} {...handlers} />);
  return handlers;
}

it("lists the preferences in one inline prompt", () => {
  mount();
  expect(screen.getByText(/^Lưu ".+" cho các chuyến sau\?$/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Lưu" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Không" })).toBeTruthy();
});

it("saves ordinary proposals inline and confirms", async () => {
  const { onSave, onNeedsDialog } = mount();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Lưu" })); });
  expect(onSave.mock.calls.map(([item]) => item.proposal_id)).toEqual([pace.proposal_id, food.proposal_id]);
  expect(onNeedsDialog).not.toHaveBeenCalled();
  expect(screen.getByText("Đã lưu sở thích.")).toBeTruthy();
});

it.each([
  ["sensitive", memoryProposal({ proposal_id: "00000000-0000-4000-8000-000000000033", sensitivity: "sensitive", requires_sensitive_consent: true })],
  ["conflicting", memoryProposal({ proposal_id: "00000000-0000-4000-8000-000000000034", conflicting_memory_ids: ["00000000-0000-4000-8000-000000000099"] })]
])("opens the existing dialog for %s proposals", async (_label, special) => {
  const { onSave, onNeedsDialog } = mount([pace, special]);
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Lưu" })); });
  expect(onSave.mock.calls.map(([item]) => item.proposal_id)).toEqual([pace.proposal_id]);
  expect(onNeedsDialog).toHaveBeenCalledWith(special);
});

it("declines every proposal on Không", async () => {
  const { onDiscard, onSave } = mount();
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Không" })); });
  expect(onDiscard).toHaveBeenCalledTimes(2);
  expect(onSave).not.toHaveBeenCalled();
  expect(screen.getByText("Đã bỏ qua.")).toBeTruthy();
});

it("shows the expiry copy when the server no longer has the proposal", async () => {
  const handlers = {
    onSave: jest.fn().mockRejectedValue(new ApiClientError("unexpected", "gone", 404)),
    onDiscard: jest.fn(), onNeedsDialog: jest.fn()
  };
  render(<PlanMemoryRow proposals={[pace]} disabled={false} {...handlers} />);
  await act(async () => { fireEvent.press(screen.getByRole("button", { name: "Lưu" })); });
  expect(screen.getByText(/hết hạn/)).toBeTruthy();
});
