import { Text, type StyleProp, type TextStyle } from "react-native";

import { styles } from "./MonoLabel.styles";

type MonoLabelProps = {
  children: string;
  color?: string;
  numberOfLines?: number;
  style?: StyleProp<TextStyle>;
  testID?: string;
};

/** Uppercase JetBrains Mono metadata label matching 00-bo-nhan-dien (.mono). */
export function MonoLabel({ children, color, numberOfLines, style, testID }: MonoLabelProps) {
  return (
    <Text numberOfLines={numberOfLines} style={[styles.label, color ? { color } : undefined, style]} testID={testID}>
      {children}
    </Text>
  );
}

