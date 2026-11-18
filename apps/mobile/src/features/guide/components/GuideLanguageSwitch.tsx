import { Pressable, Text, View } from "react-native";

import type { GuideLanguage } from "../../../api/client/tourGuideApi";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { styles } from "./GuideLanguageSwitch.styles";

const options: Array<{ value: GuideLanguage; label: string; a11y: string }> = [
  { value: "vi", label: "VI", a11y: "Tiếng Việt" },
  { value: "en", label: "EN", a11y: "English" }
];

type Props = { value: GuideLanguage; onChange: (language: GuideLanguage) => void; testID: string };

/** Content-language segmented control: one icon that means "language" plus two clear choices. */
export function GuideLanguageSwitch({ value, onChange, testID }: Props) {
  const LanguageIcon = featureIcons.language;
  return (
    <View accessibilityLabel="Ngôn ngữ nội dung" accessibilityRole="radiogroup" style={styles.group} testID={testID}>
      <LanguageIcon color={tokens.color.primary} size={16} />
      {options.map((option) => {
        const active = option.value === value;
        return (
          <Pressable
            accessibilityLabel={option.a11y}
            accessibilityRole="radio"
            accessibilityState={{ selected: active }}
            hitSlop={8}
            key={option.value}
            onPress={() => { if (!active) onChange(option.value); }}
            style={[styles.segment, active && styles.segmentActive]}
            testID={`${testID}-${option.value}`}
          >
            <Text style={[styles.label, active && styles.labelActive]}>{option.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}
