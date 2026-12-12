import { Text, View } from "react-native";

import { styles } from "./StepProgressBar.styles";

type StepProgressBarProps = { currentStep: number; totalSteps?: number; label?: string };

/** Segmented progress stepper matching `.stepper` in docs/design/ui-redesign/assets/ds.css. */
export function StepProgressBar({ currentStep, totalSteps = 4, label }: StepProgressBarProps) {
  const safeTotal = Math.max(1, totalSteps);
  const safeStep = Math.max(0, Math.min(currentStep, safeTotal));
  return (
    <View accessibilityLabel={label ?? `Bước ${safeStep}/${safeTotal}`} style={styles.wrapper}>
      {label ? <Text style={styles.label}>{label}</Text> : null}
      <View style={styles.track}>
        {Array.from({ length: safeTotal }, (_, index) => {
          const stepNumber = index + 1;
          const isActive = stepNumber === safeStep;
          const isDone = stepNumber < safeStep;
          return (
            <View
              key={stepNumber}
              style={[
                styles.segment,
                isDone && styles.segmentDone,
                isActive && styles.segmentActive
              ]}
            />
          );
        })}
      </View>
    </View>
  );
}
