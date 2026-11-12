import { AuthScreen } from "./AuthScreen";
import type { RegisterScreenProps } from "./AuthNavigator";

export function RegisterScreen({ navigation }: RegisterScreenProps) {
  return <AuthScreen mode="register" onSwitchMode={() => navigation.navigate("Login")} />;
}
