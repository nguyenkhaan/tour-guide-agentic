import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import type { RootStackParamList } from "../../../navigation/types";
import { TripBasicScreen } from "./TripBasicScreen";

type Props = NativeStackScreenProps<RootStackParamList, "TripPreferences">;

/**
 * Legacy compatibility wrapper routing directly to the unified TripBasic setup screen.
 */
export function TripPreferencesScreen({ navigation, route }: Props) {
  return (
    <TripBasicScreen
      navigation={navigation as never}
      route={{ ...route, name: "TripBasic" } as never}
    />
  );
}
