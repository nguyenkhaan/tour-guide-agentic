import { Text, type StyleProp, type TextStyle } from "react-native";

import { styles } from "./MonoLabel.styles";

type MonoLabelProps = {
  children: string;
  color?: string;
  style?: StyleProp<TextStyle>;
  testID?: string;
};

/** Uppercase JetBrains Mono metadata label matching 00-bo-nhan-dien (.mono). */
export function MonoLabel({ children, color, style, testID }: MonoLabelProps) {
  return (
    <Text style={[styles.label, color ? { color } : undefined, style]} testID={testID}>
      {children}
    </Text>
  );
}

