import { AuthScreen } from "./AuthScreen";
import type { LoginScreenProps } from "../AuthNavigator";

export function LoginScreen({ navigation, route }: LoginScreenProps) {
  return (
    <AuthScreen
      mode="login"
      onForgotPassword={() => navigation.navigate("PasswordReset")}
      onSwitchMode={() => navigation.navigate("Register")}
      passwordResetSuccess={route.params?.passwordResetSuccess}
      registerSuccess={route.params?.registerSuccess}
    />
  );
}
