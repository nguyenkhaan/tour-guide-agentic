import { createNavigatorFactory, NavigationContainer, StackRouter, useNavigation, useNavigationBuilder } from "@react-navigation/native";
import type { NativeStackNavigationProp } from "@react-navigation/native-stack";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { useState, type ReactNode } from "react";
import { Button, Text, TextInput } from "react-native";
import { createIndependentTabs } from "../src/navigation/IndependentTabs";
import { navigateFooterTab, startTripFlow } from "../src/navigation/footerNavigation";
import type { RootStackParamList } from "../src/navigation/types";

function TestStack({ children }: { children: ReactNode }) {
  const { state, descriptors, NavigationContent } = useNavigationBuilder(StackRouter, { children });
  return <NavigationContent>{descriptors[state.routes[state.index].key].render()}</NavigationContent>;
}
const Stack = createNavigatorFactory(TestStack)();
const Tabs = createIndependentTabs();
function Catalog() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  return (
    <>
      <Text>catalog</Text>
      <Button title="start" onPress={() => startTripFlow(navigation)} />
      <Button title="choose-dest" onPress={() => startTripFlow(navigation, "da-lat")} />
    </>
  );
}
function Basic() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  const [text, setText] = useState("");
  return <><Text>basic</Text><TextInput accessibilityLabel="draft" value={text} onChangeText={setText} />
    <Button title="profile" onPress={() => navigateFooterTab(navigation, "profile", "plan")} />
    <Button title="back" onPress={() => navigation.goBack()} />
    <Button title="preferences" onPress={() => navigation.navigate("TripPreferences")} />
  </>;
}
function Preferences() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  return <><Text>preferences step</Text><Button title="profile" onPress={() => navigateFooterTab(navigation, "profile", "plan")} /><Button title="back" onPress={() => navigation.goBack()} /></>;
}
function Profile() {
  const navigation = useNavigation<NativeStackNavigationProp<RootStackParamList>>();
  return <><Text>profile screen</Text><Button title="plan" onPress={() => navigateFooterTab(navigation, "plan", "profile")} /></>;
}
function PlanStack() {
  return <Stack.Navigator><Stack.Screen name="CreateTrip" component={Catalog} /><Stack.Screen name="TripBasic" component={Basic} /><Stack.Screen name="TripPreferences" component={Preferences} /></Stack.Navigator>;
}
function ProfileStack() { return <Stack.Navigator><Stack.Screen name="Profile" component={Profile} /></Stack.Navigator>; }

it("preserves the form and its own back history across repeated Profile tab visits", () => {
  render(<NavigationContainer><Tabs.Navigator initialRouteName="PlanTab"><Tabs.Screen name="PlanTab" component={PlanStack} /><Tabs.Screen name="ProfileTab" component={ProfileStack} /></Tabs.Navigator></NavigationContainer>);
  fireEvent.press(screen.getByText("start"));
  fireEvent.press(screen.getByText("choose-dest"));
  fireEvent.changeText(screen.getByLabelText("draft"), "13/11/2026");
  fireEvent.press(screen.getByText("profile"));
  expect(screen.getByText("profile screen")).toBeTruthy();
  fireEvent.press(screen.getByText("plan"));
  expect(screen.getByLabelText("draft").props.value).toBe("13/11/2026");
  fireEvent.press(screen.getByText("preferences"));
  fireEvent.press(screen.getByText("profile"));
  fireEvent.press(screen.getByText("plan"));
  expect(screen.getByText("preferences step")).toBeTruthy();
  fireEvent.press(screen.getByText("back"));
  expect(screen.getByText("basic")).toBeTruthy();
  expect(screen.queryByText("profile screen")).toBeNull();
});
