import { StyleSheet, Text, View } from "react-native";

import { tokens } from "../theme/tokens";

type StepProgressBarProps = { currentStep: number; totalSteps?: number; label?: string };

export function StepProgressBar({ currentStep, totalSteps = 4, label }: StepProgressBarProps) {
  const safeStep = Math.max(0, Math.min(currentStep, totalSteps));
  const percent = `${(safeStep / totalSteps) * 100}%` as const;
  return (
    <View accessibilityLabel={label ?? `Bước ${safeStep}/${totalSteps}`} style={styles.wrapper}>
      {label ? <Text style={styles.label}>{label}</Text> : null}
      <View style={styles.track}>
        <View style={[styles.indicator, { width: percent }]} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  indicator: { backgroundColor: tokens.color.primary, borderRadius: tokens.radius.pill, height: "100%" },
  label: { color: tokens.color.muted, fontSize: 14, marginBottom: tokens.spacing.sm },
  track: { backgroundColor: tokens.color.border, borderRadius: tokens.radius.pill, height: 10, overflow: "hidden" },
  wrapper: { width: "100%" }
});
