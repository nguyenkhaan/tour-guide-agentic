import { AuthScreen } from "./AuthScreen";
import type { RegisterScreenProps } from "../AuthNavigator";

export function RegisterScreen({ navigation }: RegisterScreenProps) {
  return (
    <AuthScreen
      mode="register"
      onBack={() => navigation.navigate("Login", { passwordResetSuccess: false, registerSuccess: false })}
      onRegisterSuccess={() =>
        navigation.reset({ index: 0, routes: [{ name: "Login", params: { registerSuccess: true } }] })
      }
      onSwitchMode={() => navigation.navigate("Login", { passwordResetSuccess: false, registerSuccess: false })}
    />
  );
}
