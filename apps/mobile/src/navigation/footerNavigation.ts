import { CommonActions, TabActions } from "@react-navigation/native";
import type { NativeStackNavigationProp } from "@react-navigation/native-stack";
import type { FooterTab } from "../components/BottomNavigator";
import type { RootStackParamList } from "./types";

type Navigation = Pick<NativeStackNavigationProp<RootStackParamList>, "getParent"> & Partial<Pick<NativeStackNavigationProp<RootStackParamList>, "navigate">>;
export const footerRoutes = { explore: "ExploreTab", plan: "PlanTab", sessions: "SessionsTab", profile: "ProfileTab" } as const;

export function navigateFooterTab(navigation: Navigation, tab: FooterTab, activeTab: FooterTab) {
  if (tab === activeTab) {
    if (tab === "plan") navigation.navigate?.("PlansList");
    return;
  }
  navigation.getParent()?.dispatch(TabActions.jumpTo(footerRoutes[tab]));
}

// Starting a new trip resets only the plan tab's history. Switching tabs never resets it.
export function startTripFlow(navigation: Navigation, destinationId?: string) {
  navigation.getParent()?.dispatch((state) => CommonActions.reset({
    ...state,
    index: state.routes.findIndex((route) => route.name === "PlanTab"),
    routes: state.routes.map((route) => route.name === "PlanTab" ? {
      ...route,
      state: destinationId
        ? { stale: true, index: 0, routes: [{ name: "PlansList", params: { openCreate: true, preselectedDestinationId: destinationId } }] }
        : { stale: true, index: 1, routes: [{ name: "CreateTrip" }, { name: "TripBasic" }] }
    } : route)
  }));
}
