import type { ReactNode } from "react";
import { View } from "react-native";

import { styles } from "./ActionDock.styles";

type ActionDockProps = { children: ReactNode; variant?: "plain" | "white"; testID?: string };

/** Sticky bottom CTA area matching `.dock` / `.dock.white` in 09-kit.html; pass as `AppScreen` `footer`. */
export function ActionDock({ children, variant = "plain", testID }: ActionDockProps) {
  return <View style={[styles.dock, variant === "white" && styles.white]} testID={testID}>{children}</View>;
}
