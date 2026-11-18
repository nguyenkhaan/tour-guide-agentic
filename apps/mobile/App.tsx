import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator, type NativeStackNavigationProp } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { AuthNavigator } from "./src/features/auth/AuthNavigator";
import { AuthProvider, useAuth } from "./src/features/auth/AuthContext";
import { AgentSessionsScreen } from "./src/features/conversation/AgentSessionsScreen";
import { AgentSessionDetailScreen } from "./src/features/conversation/AgentSessionDetailScreen";
import { TripAssistantScreen } from "./src/features/conversation/TripAssistantScreen";
import { GuideDetailScreen } from "./src/features/guide/GuideDetailScreen";
import { GuideListScreen } from "./src/features/guide/GuideListScreen";
import { ProfileScreen } from "./src/features/profile/ProfileScreen";
import { PrivacyCenterScreen } from "./src/features/profile/PrivacyCenterScreen";
import { MemoryListScreen } from "./src/features/profile/MemoryListScreen";
import { IncidentReportScreen } from "./src/features/incident/IncidentReportScreen";
import { TraceSummaryScreen } from "./src/features/trace/TraceSummaryScreen";
import { PlansListScreen } from "./src/features/trip/PlansListScreen";
import { TripCatalogScreen } from "./src/features/trip/TripCatalogScreen";
import { TripBasicScreen } from "./src/features/trip/TripBasicScreen";
import { TripDraftProvider, useTripDraft } from "./src/features/trip/TripDraftContext";
import { ItineraryResultScreen } from "./src/features/trip/ItineraryResultScreen";
import { ItineraryEditScreen } from "./src/features/trip/ItineraryEditScreen";
import { HomeScreen } from "./src/features/trip/HomeScreen";
import { PlanGeneratingScreen } from "./src/features/trip/PlanGeneratingScreen";
import { TripPreferencesScreen } from "./src/features/trip/TripPreferencesScreen";
import { TripProfileSummaryScreen } from "./src/features/trip/TripProfileSummaryScreen";
import { TripSuggestionsScreen } from "./src/features/trip/TripSuggestionsScreen";
import type { RootStackParamList } from "./src/navigation/types";
import { navigateFooterTab, startTripFlow } from "./src/navigation/footerNavigation";
import { createIndependentTabs } from "./src/navigation/IndependentTabs";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();
const Tabs = createIndependentTabs();

export default function App() {
  return (
    <ErrorBoundary>
      <SafeAreaProvider>
        <AuthProvider><AppNavigator /></AuthProvider>
      </SafeAreaProvider>
    </ErrorBoundary>
  );
}

function AppNavigator() {
  const { authStatus } = useAuth();
  if (authStatus === "anonymous") return <AuthNavigator />;
  return <TripDraftProvider><TripNavigator /></TripDraftProvider>;
}

function TripNavigator() {
  return (
    <NavigationContainer theme={theme.navigation}>
      <StatusBar style="dark" />
      <Tabs.Navigator initialRouteName="ExploreTab">
        <Tabs.Screen name="ExploreTab" component={ExploreStack} />
        <Tabs.Screen name="SessionsTab" component={SessionsStack} />
        <Tabs.Screen name="GuideTab" component={GuideStack} />
        <Tabs.Screen name="PlanTab" component={PlanStack} />
        <Tabs.Screen name="ProfileTab" component={ProfileStack} />
      </Tabs.Navigator>
    </NavigationContainer>
  );
}

function ExploreStack() {
  return <Stack.Navigator initialRouteName="Home" screenOptions={{ headerShown: false }}>
    <Stack.Screen name="Home" component={HomeScreen} />
    <Stack.Screen name="CreateTrip">
    {({ navigation }) => <CatalogEntry navigation={navigation} activeTab="explore" />}
  </Stack.Screen></Stack.Navigator>;
}

function PlanStack() {
  return (
      <Stack.Navigator initialRouteName="PlansList" screenOptions={{ headerShown: false }}>
        <Stack.Screen name="CreateTrip">
          {({ navigation }) => <CatalogEntry navigation={navigation} activeTab="plan" />}
        </Stack.Screen>
        <Stack.Screen name="PlansList" component={PlansListScreen} />
        <Stack.Screen name="TripBasic" component={TripBasicScreen} />
        <Stack.Screen name="TripPreferences" component={TripPreferencesScreen} />
        <Stack.Screen name="TripSuggestions" component={TripSuggestionsScreen} />
        <Stack.Screen name="TripProfileSummary" component={TripProfileSummaryScreen} />
        <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
        <Stack.Screen name="ItineraryResult" component={ItineraryResultScreen} />
        <Stack.Screen name="ItineraryEdit" component={ItineraryEditScreen} />
        <Stack.Screen name="TripAssistant" component={TripAssistantScreen} />
        <Stack.Screen name="IncidentReport" component={IncidentReportScreen} />
        <Stack.Screen name="TraceSummary" component={TraceSummaryScreen} />
      </Stack.Navigator>
  );
}

function SessionsStack() {
  return <Stack.Navigator screenOptions={{ headerShown: false }}>
    <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
    <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
  </Stack.Navigator>;
}

function GuideStack() {
  return <Stack.Navigator initialRouteName="GuideList" screenOptions={{ headerShown: false }}>
    <Stack.Screen name="GuideList" component={GuideListScreen} />
    <Stack.Screen name="GuideDetail" component={GuideDetailScreen} />
  </Stack.Navigator>;
}

function ProfileStack() {
  return <Stack.Navigator screenOptions={{ headerShown: false }}>
    <Stack.Screen name="Profile" component={ProfileScreen} />
    <Stack.Screen name="PrivacyCenter" component={PrivacyCenterScreen} />
    <Stack.Screen name="MemoryList" component={MemoryListScreen} />
    <Stack.Screen name="TraceSummary" component={TraceSummaryScreen} />
  </Stack.Navigator>;
}

function CatalogEntry({ navigation, activeTab }: { navigation: NativeStackNavigationProp<RootStackParamList, "CreateTrip">; activeTab: "explore" | "plan" }) {
  const { resetForDestination } = useTripDraft();
  return <TripCatalogScreen activeTab={activeTab} onContinue={(destination) => {
    resetForDestination(destination);
    startTripFlow(navigation, destination.destination_id);
  }} onSelectTab={(tab) => navigateFooterTab(navigation, tab, activeTab)} />;
}
