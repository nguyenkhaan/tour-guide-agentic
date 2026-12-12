import { StyleSheet } from "react-native";

import { tokens } from "../../../theme/tokens";

export const styles = StyleSheet.create({
  card: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    gap: 8,
    padding: 16,
    ...tokens.shadow.card
  },
  cardHeader: { alignItems: "center", flexDirection: "row", gap: 10 },
  cardMissing: { backgroundColor: tokens.color.mist, borderColor: tokens.color.mistTrack },
  cardTitle: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 15
  },
  cardWarn: { backgroundColor: tokens.color.cautionWash, borderColor: tokens.color.cautionWash },
  container: { gap: 12 },
  finding: {
    alignItems: "center",
    borderTopColor: tokens.color.borderSubtle,
    borderTopWidth: StyleSheet.hairlineWidth,
    flexDirection: "row",
    gap: 8,
    minHeight: 44,
    paddingLeft: 4,
    paddingVertical: 8
  },
  findingBody: { flex: 1, gap: 4 },
  findingTitle: { fontFamily: tokens.font.bold, fontSize: 13 },
  findingText: {
    color: tokens.color.ink2,
    fontFamily: tokens.font.regular,
    fontSize: 13
  },
  highBanner: {
    alignItems: "center",
    backgroundColor: tokens.color.redSoft,
    borderRadius: tokens.radius.alert,
    flexDirection: "row",
    gap: 10,
    padding: 14
  },
  highText: {
    color: tokens.color.redDark,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: 13.5
  },
  status: {
    alignItems: "center",
    backgroundColor: tokens.color.sunk,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 4
  },
  statusText: {
    fontFamily: tokens.font.semibold,
    fontSize: 11.5
  }
});
