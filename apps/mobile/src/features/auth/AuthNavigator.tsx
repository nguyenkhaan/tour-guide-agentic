import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator, type NativeStackScreenProps } from "@react-navigation/native-stack";
import { StatusBar } from "expo-status-bar";

import { theme } from "../../theme/theme";
import { LoginScreen } from "./screens/LoginScreen";
import { OnboardingScreen } from "./screens/OnboardingScreen";
import { PasswordResetScreen } from "./screens/PasswordResetScreen";
import { RegisterScreen } from "./screens/RegisterScreen";

export type AuthStackParamList = {
  Welcome: undefined;
  Login: { passwordResetSuccess?: boolean; registerSuccess?: boolean } | undefined;
  Register: undefined;
  PasswordReset: undefined;
};

export type LoginScreenProps = NativeStackScreenProps<AuthStackParamList, "Login">;
export type RegisterScreenProps = NativeStackScreenProps<AuthStackParamList, "Register">;

const Stack = createNativeStackNavigator<AuthStackParamList>();

export function AuthNavigator({ initialRouteName = "Welcome" }: { initialRouteName?: keyof AuthStackParamList } = {}) {
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Stack.Navigator initialRouteName={initialRouteName} screenOptions={{ headerShown: false }}>
        <Stack.Screen component={OnboardingScreen} name="Welcome" />
        <Stack.Screen component={LoginScreen} name="Login" />
        <Stack.Screen component={RegisterScreen} name="Register" />
        <Stack.Screen component={PasswordResetScreen} name="PasswordReset" />
      </Stack.Navigator>
    </NavigationContainer>
  );
}
