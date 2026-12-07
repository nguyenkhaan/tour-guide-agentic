import { AuthScreen } from "./AuthScreen";
import type { LoginScreenProps } from "../AuthNavigator";

export function LoginScreen({ navigation, route }: LoginScreenProps) {
  return <AuthScreen mode="login" onSwitchMode={() => navigation.navigate("Register")} onForgotPassword={() => navigation.navigate("PasswordReset")} passwordResetSuccess={route.params?.passwordResetSuccess} />;
}
