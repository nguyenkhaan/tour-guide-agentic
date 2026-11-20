import { AuthScreen } from "./AuthScreen";
import type { RegisterScreenProps } from "../AuthNavigator";

export function RegisterScreen({ navigation }: RegisterScreenProps) {
  return <AuthScreen mode="register" onBack={() => navigation.navigate("Login")} onSwitchMode={() => navigation.navigate("Login")} />;
}
