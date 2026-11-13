import { CommonActions, TabActions } from "@react-navigation/native";
import { navigateFooterTab, startTripFlow } from "../src/navigation/footerNavigation";

function createNavigation() {
  const parent = { dispatch: jest.fn() };
  return { getParent: jest.fn(() => parent), parent };
}

it.each([
  ["explore", "ExploreTab"], ["sessions", "SessionsTab"], ["profile", "ProfileTab"]
] as const)("switches to %s without pushing a screen into the creation stack", (tab, target) => {
  const navigation = createNavigation();
  navigateFooterTab(navigation as unknown as Parameters<typeof navigateFooterTab>[0], tab, "plan");
  expect(navigation.parent.dispatch).toHaveBeenCalledWith(TabActions.jumpTo(target));
});

it("returns to the existing plan tab", () => {
  const navigation = createNavigation();
  navigateFooterTab(navigation as unknown as Parameters<typeof navigateFooterTab>[0], "plan", "profile");
  expect(navigation.parent.dispatch).toHaveBeenCalledWith(TabActions.jumpTo("PlanTab"));
});

it("does not dispatch when selecting the current tab", () => {
  const navigation = createNavigation();
  navigateFooterTab(navigation as unknown as Parameters<typeof navigateFooterTab>[0], "plan", "plan");
  expect(navigation.parent.dispatch).not.toHaveBeenCalled();
});

it("resets only the creation stack when starting a new trip", () => {
  const navigation = createNavigation();
  startTripFlow(navigation as unknown as Parameters<typeof startTripFlow>[0]);
  const state = { index: 0, routes: [{ name: "ExploreTab", key: "explore" }, { name: "PlanTab", key: "plan", state: { routes: [{ name: "TripProfileSummary" }] } }, { name: "ProfileTab", key: "profile", state: { routes: [{ name: "Profile" }] } }] };
  const action = navigation.parent.dispatch.mock.calls[0][0](state);
  expect(action).toEqual(CommonActions.reset({ ...state, index: 1, routes: [state.routes[0], { ...state.routes[1], state: { stale: true, index: 1, routes: [{ name: "CreateTrip" }, { name: "TripBasic" }] } }, state.routes[2]] }));
});

it("opens the new-trip defaults dialog in PlansList with the chosen destination", () => {
  const navigation = createNavigation();
  startTripFlow(navigation as unknown as Parameters<typeof startTripFlow>[0], "nha-trang");
  const action = navigation.parent.dispatch.mock.calls[0][0]({ index: 0, routes: [{ name: "ExploreTab" }, { name: "PlanTab" }] });
  expect(action.payload.index).toBe(1);
  expect(action.payload.routes[1].state).toEqual({ stale: true, index: 0, routes: [{ name: "PlansList", params: { openCreate: true, preselectedDestinationId: "nha-trang" } }] });
});
