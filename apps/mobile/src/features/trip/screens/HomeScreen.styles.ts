import { StyleSheet, type ViewStyle } from "react-native";

import { tokens } from "../../../theme/tokens";

const scrimGradient = {
  experimental_backgroundImage:
    "linear-gradient(to top, rgba(15,23,42,0.72) 0%, rgba(15,23,42,0.25) 45%, rgba(15,23,42,0) 70%)"
} as unknown as ViewStyle;

const promoGradient = {
  experimental_backgroundImage: "linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%)"
} as unknown as ViewStyle;

export const styles = StyleSheet.create({
  homeSkeleton: { marginTop: 24, paddingHorizontal: tokens.spacing.lg },
  homeSkeletonGap: { marginTop: 12 },
  pressed: { opacity: 0.9 },
  homeHead: {
    alignItems: "flex-start",
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: 4
  },
  headCopy: { flex: 1, paddingRight: 12 },
  brandGreeting: {
    color: tokens.color.ink,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.display,
    letterSpacing: -0.3,
    lineHeight: 32
  },
  brandTag: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.medium,
    fontSize: 15,
    lineHeight: 22,
    marginTop: 2
  },
  avatarBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.pill,
    height: tokens.size.touchTarget,
    justifyContent: "center",
    width: tokens.size.touchTarget,
    shadowColor: tokens.color.roamBlue,
    shadowOffset: { width: 0, height: 6 },
    shadowOpacity: 0.25,
    shadowRadius: 14,
    elevation: 3
  },
  searchWrap: {
    marginTop: 20
  },
  secTitleRow: {
    alignItems: "baseline",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 12,
    marginTop: 24
  },
  secTitleRowLg: {
    alignItems: "baseline",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 12,
    marginTop: 32
  },
  secTitleRowSm: {
    alignItems: "baseline",
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 12,
    marginTop: 8
  },
  secTitle: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.title,
    lineHeight: 26,
    marginRight: 8
  },
  secLink: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.supporting
  },
  secMeta: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption
  },
  promoWrap: {
    marginTop: 24
  },
  searchBar: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.pill,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    height: 52,
    paddingLeft: 20,
    paddingRight: 8,
    ...tokens.shadow.card
  },
  searchPlaceholder: {
    color: tokens.color.slateMuted,
    flex: 1,
    fontFamily: tokens.font.regular,
    fontSize: tokens.type.body,
    lineHeight: 22
  },
  searchMic: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.pill,
    height: 40,
    justifyContent: "center",
    width: 40
  },
  shortcutRow: {
    gap: 8
  },
  shortcutChip: {
    alignItems: "center",
    backgroundColor: tokens.color.roamBlueWash,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 6,
    minHeight: 34,
    paddingHorizontal: 14,
    paddingVertical: 6
  },
  shortcutChipText: {
    color: tokens.color.roamBlueDeep,
    fontFamily: tokens.font.semibold,
    fontSize: 13
  },
  bannerGap: { marginTop: 16 },
  emptyGap: { marginTop: 16 },
  // EXP-01 Priority Trip Hero
  tripHero: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.hero,
    height: 400,
    overflow: "hidden",
    position: "relative",
    ...tokens.shadow.hero
  },
  heroScrim: {
    ...StyleSheet.absoluteFill,
    backgroundColor: "rgba(15,23,42,0.30)",
    ...scrimGradient
  },
  tripHeroBody: {
    ...StyleSheet.absoluteFill,
    justifyContent: "space-between",
    padding: 24
  },
  tripHeroTop: {
    gap: 10
  },
  heroStatusPill: {
    alignSelf: "flex-start",
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 5
  },
  heroStatusPillText: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  heroMetaRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 6
  },
  heroMetaText: {
    color: tokens.color.white,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5
  },
  tripHeroTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.displayBold,
    fontSize: tokens.type.display,
    letterSpacing: -0.3,
    lineHeight: 32
  },
  heroWeatherText: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: 13
  },
  tripHeroBottom: {
    gap: 12
  },
  nextStopGlass: {
    alignItems: "center",
    backgroundColor: tokens.color.glassBg,
    borderColor: tokens.color.glassBorder,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    padding: 14
  },
  nextStopIcon: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.22)",
    borderRadius: tokens.radius.sm,
    height: 36,
    justifyContent: "center",
    width: 36
  },
  nextStopCopy: { flex: 1, minWidth: 0 },
  nextStopOverline: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.8,
    textTransform: "uppercase"
  },
  nextStopName: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 15,
    lineHeight: 22,
    marginTop: 2
  },
  // EXP-02 Promo banner
  promoCard: {
    backgroundColor: tokens.color.roamBlue,
    borderRadius: tokens.radius.sheet,
    overflow: "hidden",
    padding: 22,
    position: "relative",
    ...tokens.shadow.cta,
    ...promoGradient
  },
  promoDeco: {
    bottom: -24,
    position: "absolute",
    right: -18
  },
  promoTitle: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4,
    lineHeight: 28,
    maxWidth: 240
  },
  promoBody: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.supporting,
    lineHeight: 20,
    marginBottom: 16,
    marginTop: 8,
    maxWidth: 250
  },
  promoBtn: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.white,
    borderRadius: tokens.radius.xl,
    flexDirection: "row",
    gap: 8,
    height: 44,
    paddingHorizontal: 18
  },
  promoBtnText: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.supporting
  },
  // Quick actions .qa
  qaRow: {
    flexDirection: "row",
    gap: 10,
    marginTop: 24
  },
  qaCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flex: 1,
    gap: 8,
    paddingHorizontal: 6,
    paddingVertical: 12,
    ...tokens.shadow.card
  },
  qaTile: {
    alignItems: "center",
    borderRadius: tokens.radius.sm,
    height: 44,
    justifyContent: "center",
    width: 44
  },
  qaLabel: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 12,
    lineHeight: 16,
    textAlign: "center"
  },
  // Destinations carousel
  bleed: { marginHorizontal: -tokens.spacing.lg },
  filterRow: { gap: 8, paddingBottom: 14, paddingHorizontal: tokens.spacing.lg },
  posterList: { gap: 14, paddingBottom: 18, paddingHorizontal: tokens.spacing.lg },
  destCard: {
    backgroundColor: tokens.color.ink,
    borderRadius: tokens.radius.sheet,
    height: 330,
    overflow: "hidden",
    position: "relative",
    width: 260,
    ...tokens.shadow.hero
  },
  destBody: {
    ...StyleSheet.absoluteFill,
    justifyContent: "space-between",
    padding: 18
  },
  destTopRow: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between"
  },
  verifiedPill: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5
  },
  verifiedPillText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.6,
    textTransform: "uppercase"
  },
  glassWeatherPill: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.20)",
    borderRadius: tokens.radius.pill,
    flexDirection: "row",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 5
  },
  glassWeatherText: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline
  },
  destBottom: { gap: 4 },
  destName: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.headline,
    letterSpacing: -0.4,
    lineHeight: 27
  },
  destHint: {
    color: tokens.color.white,
    fontFamily: tokens.font.medium,
    fontSize: 13,
    lineHeight: 18
  },
  destCtaPill: {
    alignItems: "center",
    alignSelf: "flex-start",
    backgroundColor: tokens.color.card,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 6,
    marginTop: 8,
    paddingHorizontal: 14,
    paddingVertical: 8
  },
  destCtaText: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: 13
  },
  // Food to try (.food in EXP-01)
  foodList: {
    gap: 12,
    paddingBottom: 12,
    paddingHorizontal: tokens.spacing.lg
  },
  foodCard: {
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.mist,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    padding: 4,
    width: 172,
    ...tokens.shadow.card
  },
  foodPhotoWrap: {
    borderRadius: tokens.radius.md,
    height: 100,
    overflow: "hidden",
    position: "relative"
  },
  foodPill: {
    backgroundColor: tokens.color.roamBlue,
    borderColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    borderWidth: 2,
    bottom: 6,
    paddingHorizontal: 8,
    paddingVertical: 2,
    position: "absolute",
    right: 6
  },
  foodPillText: {
    color: tokens.color.white,
    fontFamily: tokens.font.bold,
    fontSize: 10.5,
    letterSpacing: 0.3,
    textTransform: "uppercase"
  },
  foodBody: {
    paddingBottom: 6,
    paddingHorizontal: 6,
    paddingTop: 8
  },
  foodName: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 13.5,
    lineHeight: 19
  },
  foodHoursRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 4,
    marginTop: 3
  },
  foodHours: {
    color: tokens.color.verifiedGreen,
    flex: 1,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  foodHoursUnverified: {
    color: tokens.color.cautionAmber
  },
  // Other trips list rows
  otherTripsList: { gap: 12 },
  rowCard: {
    alignItems: "center",
    backgroundColor: tokens.color.card,
    borderColor: tokens.color.skyGround,
    borderRadius: tokens.radius.xl,
    borderWidth: 1,
    flexDirection: "row",
    gap: 14,
    padding: 14,
    ...tokens.shadow.card
  },
  thumb: {
    borderRadius: tokens.radius.md,
    height: 76,
    overflow: "hidden",
    width: 76
  },
  rowCopy: { flex: 1, gap: 4, minWidth: 0 },
  rowPill: {
    alignSelf: "flex-start",
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 10,
    paddingVertical: 3
  },
  rowPillBlue: { backgroundColor: tokens.color.roamBlueWash },
  rowPillMist: { backgroundColor: tokens.color.mist },
  rowPillText: {
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.overline,
    letterSpacing: 0.5,
    textTransform: "uppercase"
  },
  rowPillTextBlue: { color: tokens.color.roamBlueDeep },
  rowPillTextMist: { color: tokens.color.slate },
  rowTitle: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.subtitle,
    lineHeight: 22
  },
  rowCaption: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 16
  },
  refreshBanner: {
    alignItems: "center",
    backgroundColor: tokens.color.cautionWash,
    borderColor: tokens.color.cautionAmber,
    borderRadius: tokens.radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    marginBottom: 14,
    paddingHorizontal: 14,
    paddingVertical: 10
  },
  refreshBannerText: {
    color: tokens.color.inkSoft,
    flex: 1,
    fontFamily: tokens.font.medium,
    fontSize: tokens.type.caption,
    lineHeight: 18
  },
  refreshRetryBtn: {
    backgroundColor: tokens.color.white,
    borderRadius: tokens.radius.pill,
    paddingHorizontal: 12,
    paddingVertical: 6
  },
  refreshRetryText: {
    color: tokens.color.roamBlue,
    fontFamily: tokens.font.bold,
    fontSize: tokens.type.caption
  }
});
