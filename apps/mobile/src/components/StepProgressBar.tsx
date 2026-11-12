import { Text, View } from "react-native";

import { styles } from "./StepProgressBar.styles";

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
