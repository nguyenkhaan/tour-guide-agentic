import { NarrationReaderScreen } from "./src/features/guide/screens/NarrationReaderScreen";
import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator, type NativeStackNavigationProp } from "@react-navigation/native-stack";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { ErrorBoundary } from "./src/components/ErrorBoundary";
import { AuthNavigator } from "./src/features/auth/AuthNavigator";
import { AuthProvider, useAuth } from "./src/features/auth/AuthContext";
import { AgentSessionsScreen } from "./src/features/conversation/screens/AgentSessionsScreen";
import { AgentSessionDetailScreen } from "./src/features/conversation/screens/AgentSessionDetailScreen";
import { TripAssistantScreen } from "./src/features/conversation/screens/TripAssistantScreen";
import { TripCompanionScreen } from "./src/features/trip_companion/screens/TripCompanionScreen";
import { GuideDetailScreen } from "./src/features/guide/screens/GuideDetailScreen";
import { GuideListScreen } from "./src/features/guide/screens/GuideListScreen";
import { NarrationChatScreen } from "./src/features/guide/screens/NarrationChatScreen";
import { AssistantChatScreen } from "./src/features/assistant_chat/screens/AssistantChatScreen";
import { ProfileScreen } from "./src/features/profile/screens/ProfileScreen";
import { PrivacyCenterScreen } from "./src/features/profile/screens/PrivacyCenterScreen";
import { MemoryListScreen } from "./src/features/profile/screens/MemoryListScreen";
import { IncidentReportScreen } from "./src/features/incident/screens/IncidentReportScreen";
import { BookingScreen } from "./src/features/booking/BookingScreen";
import { TraceSummaryScreen } from "./src/features/trace/screens/TraceSummaryScreen";
import { PlansListScreen } from "./src/features/trip/screens/PlansListScreen";
import { TripCatalogScreen } from "./src/features/trip/screens/TripCatalogScreen";
import { TripBasicScreen } from "./src/features/trip/screens/TripBasicScreen";
import { TripDraftProvider, useTripDraft } from "./src/features/trip/TripDraftContext";
import { ItineraryResultScreen } from "./src/features/trip/screens/ItineraryResultScreen";
import { ItineraryEditScreen } from "./src/features/trip/screens/ItineraryEditScreen";
import { HomeScreen } from "./src/features/trip/screens/HomeScreen";
import { PlanGeneratingScreen } from "./src/features/trip/screens/PlanGeneratingScreen";
import { TripPreferencesScreen } from "./src/features/trip/screens/TripPreferencesScreen";
import { TripProfileSummaryScreen } from "./src/features/trip/screens/TripProfileSummaryScreen";
import { TripSuggestionsScreen } from "./src/features/trip/screens/TripSuggestionsScreen";
import type { RootStackParamList } from "./src/navigation/types";
import { navigateFooterTab, startTripFlow } from "./src/navigation/footerNavigation";
import { createIndependentTabs } from "./src/navigation/IndependentTabs";
import { useAppFonts } from "./src/theme/fonts";
import { theme } from "./src/theme/theme";

const Stack = createNativeStackNavigator<RootStackParamList>();
const Tabs = createIndependentTabs();

export default function App() {
  useAppFonts();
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
    </Stack.Screen>
    <Stack.Screen name="GuideList" component={GuideListScreen} />
    <Stack.Screen name="GuideDetail" component={GuideDetailScreen} />
    <Stack.Screen name="NarrationChat" component={NarrationChatScreen} />
    <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
    <Stack.Screen name="NarrationReader" component={NarrationReaderScreen} />
    <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
    <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
    <Stack.Screen name="MemoryList" component={MemoryListScreen} />
    <Stack.Screen name="IncidentReport" component={IncidentReportScreen} />
    <Stack.Screen name="ItineraryEdit" component={ItineraryEditScreen} />
    <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
    <Stack.Screen name="ItineraryResult" component={ItineraryResultScreen} />
  </Stack.Navigator>;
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
        <Stack.Screen name="Booking" component={BookingScreen} />
        <Stack.Screen name="ItineraryEdit" component={ItineraryEditScreen} />
        <Stack.Screen name="TripAssistant" component={TripAssistantScreen} />
        <Stack.Screen name="TripCompanion" component={TripCompanionScreen} />
        <Stack.Screen name="MemoryList" component={MemoryListScreen} />
        <Stack.Screen name="NarrationChat" component={NarrationChatScreen} />
        <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
        <Stack.Screen name="NarrationReader" component={NarrationReaderScreen} />
        <Stack.Screen name="GuideDetail" component={GuideDetailScreen} />
        <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
        <Stack.Screen name="IncidentReport" component={IncidentReportScreen} />
        <Stack.Screen name="TraceSummary" component={TraceSummaryScreen} />
      </Stack.Navigator>
  );
}

function SessionsStack() {
  return <Stack.Navigator initialRouteName="AgentSessions" screenOptions={{ headerShown: false }}>
    <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
    <Stack.Screen name="AgentSessionDetail" component={AgentSessionDetailScreen} />
    <Stack.Screen name="NarrationChat" component={NarrationChatScreen} />
    <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
    <Stack.Screen name="NarrationReader" component={NarrationReaderScreen} />
    <Stack.Screen name="GuideDetail" component={GuideDetailScreen} />
    <Stack.Screen name="TripAssistant" component={TripAssistantScreen} />
    <Stack.Screen name="TripCompanion" component={TripCompanionScreen} />
    <Stack.Screen name="MemoryList" component={MemoryListScreen} />
    <Stack.Screen name="ItineraryResult" component={ItineraryResultScreen} />
    <Stack.Screen name="ItineraryEdit" component={ItineraryEditScreen} />
    <Stack.Screen name="Booking" component={BookingScreen} />
    <Stack.Screen name="PlanGenerating" component={PlanGeneratingScreen} />
    <Stack.Screen name="TripProfileSummary" component={TripProfileSummaryScreen} />
    <Stack.Screen name="IncidentReport" component={IncidentReportScreen} />
    <Stack.Screen name="TraceSummary" component={TraceSummaryScreen} />
    <Stack.Screen name="PlansList" component={PlansListScreen} />
  </Stack.Navigator>;
}

function GuideStack() {
  return <Stack.Navigator initialRouteName="GuideList" screenOptions={{ headerShown: false }}>
    <Stack.Screen name="GuideList" component={GuideListScreen} />
    <Stack.Screen name="GuideDetail" component={GuideDetailScreen} />
    <Stack.Screen name="NarrationChat" component={NarrationChatScreen} />
    <Stack.Screen name="AssistantChat" component={AssistantChatScreen} />
    <Stack.Screen name="NarrationReader" component={NarrationReaderScreen} />
    <Stack.Screen name="AgentSessions" component={AgentSessionsScreen} />
    <Stack.Screen name="TripAssistant" component={TripAssistantScreen} />
    <Stack.Screen name="TripCompanion" component={TripCompanionScreen} />
    <Stack.Screen name="MemoryList" component={MemoryListScreen} />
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
  return <TripCatalogScreen
    activeTab={activeTab}
    onBack={navigation.canGoBack() ? () => navigation.goBack() : undefined}
    onContinue={(destination) => {
      resetForDestination(destination);
      startTripFlow(navigation, destination.destination_id);
    }}
    onSelectTab={(tab) => navigateFooterTab(navigation, tab, activeTab)}
  />;
}
