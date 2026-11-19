import { AuthScreen } from "./AuthScreen";
import type { LoginScreenProps } from "../AuthNavigator";

export function LoginScreen({ navigation }: LoginScreenProps) {
  return <AuthScreen mode="login" onSwitchMode={() => navigation.navigate("Register")} />;
}
