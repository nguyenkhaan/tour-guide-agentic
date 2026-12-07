import { CommonActions } from "@react-navigation/native";
import type { NativeStackNavigationProp } from "@react-navigation/native-stack";

import type { RootStackParamList } from "./types";

type Navigation = Pick<NativeStackNavigationProp<RootStackParamList>, "getParent">;

/**
 * Open a saved trip from any tab. The Plan tab stack is rebuilt as
 * PlansList → ItineraryResult so Back always returns to the plan list, never to a
 * stale wizard step. ItineraryResult decides what to show for trips without an
 * itinerary yet (draft profile) — see its "continue planning" state.
 */
export function openTripFromAnyTab(navigation: Navigation, tripId: string) {
  navigation.getParent()?.dispatch((state) => CommonActions.reset({
    ...state,
    index: state.routes.findIndex((route) => route.name === "PlanTab"),
    routes: state.routes.map((route) => route.name === "PlanTab" ? {
      ...route,
      state: { stale: true, index: 1, routes: [{ name: "PlansList" }, { name: "ItineraryResult", params: { tripId } }] }
    } : route)
  }));
}

/**
 * Open a place in the Cẩm nang tab from anywhere. The Guide stack becomes
 * GuideList → GuideDetail so Back stays inside Cẩm nang. `docId` may be a POI id;
 * GuideDetail resolves it to the matching guide document.
 */
export function openGuideFromAnyTab(navigation: Navigation, destinationId: string, docId: string) {
  navigation.getParent()?.dispatch((state) => CommonActions.reset({
    ...state,
    index: state.routes.findIndex((route) => route.name === "GuideTab"),
    routes: state.routes.map((route) => route.name === "GuideTab" ? {
      ...route,
      state: { stale: true, index: 1, routes: [{ name: "GuideList" }, { name: "GuideDetail", params: { destinationId, docId } }] }
    } : route)
  }));
}
