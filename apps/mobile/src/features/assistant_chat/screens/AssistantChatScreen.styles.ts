import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  screen: { flex: 1, minHeight: 0, width: "100%", maxWidth: 840, alignSelf: "center", paddingHorizontal: 16 },
  newChat: { alignItems: "center", justifyContent: "center", height: 44, width: 44, borderRadius: 22, backgroundColor: tokens.color.roamBlueWash },
  transcript: { flex: 1, minHeight: 0 },
  transcriptContent: { gap: 12, paddingVertical: 16 },
  message: { gap: 8 },
  createdPlans: { gap: 8 },
  approvedPlans: { color: tokens.color.lagoonInk, fontFamily: tokens.font.semibold, fontSize: 13 },
  pending: { gap: 12 },
  welcome: { alignItems: "center", gap: 10, paddingTop: 32, paddingHorizontal: 20 },
  iconTile: { alignItems: "center", justifyContent: "center", width: 60, height: 60, borderRadius: 18, backgroundColor: tokens.color.roamBlueWash },
  welcomeTitle: { color: tokens.color.ink, fontFamily: tokens.font.bold, fontSize: 22, textAlign: "center" },
  welcomeText: { color: tokens.color.slate, fontFamily: tokens.font.medium, fontSize: 14, lineHeight: 21, textAlign: "center" },
  composerArea: { gap: 8, paddingTop: 8, paddingBottom: 12 },
  composer: { alignItems: "center", flexDirection: "row", gap: 6, backgroundColor: tokens.color.card, borderWidth: 1, borderColor: tokens.color.mistTrack, borderRadius: 26, paddingHorizontal: 6, paddingVertical: 4 },
  input: { flex: 1, minWidth: 0, minHeight: 44, maxHeight: 112, paddingVertical: 12, paddingLeft: 10, fontFamily: tokens.font.regular, fontSize: 15, color: tokens.color.inkSoft },
  send: { alignItems: "center", justifyContent: "center", height: 44, width: 44, borderRadius: 22, backgroundColor: tokens.color.roamBlue },
  disabled: { opacity: 0.45 },
  archive: { gap: 8, padding: 12, marginBottom: 12, backgroundColor: tokens.color.mist, borderRadius: tokens.radius.lg },
  note: { color: tokens.color.slate, fontFamily: tokens.font.medium, fontSize: 14 },
  error: { gap: 8, padding: 12, marginBottom: 8, borderRadius: tokens.radius.lg, backgroundColor: tokens.color.alertWash },
  errorText: { color: tokens.color.alertRed, fontFamily: tokens.font.medium, fontSize: 14 }
});
