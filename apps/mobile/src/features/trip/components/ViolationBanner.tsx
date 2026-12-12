import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ChevronDown, ChevronRight, CircleAlert, RefreshCcw, TriangleAlert } from "lucide-react-native";

import { toneColor } from "../../../components/IconBadge";
import { useUiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";
import type { ValidationStatus, ViolationContract } from "../models/itineraryContracts";
import { affectedCountLabel, describeRule, groupByRule, type RuleGroup } from "../models/violationCopy";

export interface ViolationBannerProps {
  violations: ViolationContract[];
  validationStatus?: ValidationStatus;
  onSelectSlot?: (slotId: string) => void;
  slotLabels?: ReadonlyMap<string, string>;
  defaultExpanded?: boolean;
  maxRoundsExhausted?: boolean;
  plannerRoundsExhausted?: boolean;
  plannerRoundsUsed?: number;
}

/** Vietnamese rule title, kept for callers that label a single violation (e.g. a slot card). */
export function violationTitle(rule: string): string {
  return describeRule(rule).title;
}

/**
 * One compact summary row; expanding shows one line per rule (icon + Vietnamese title +
 * hint + affected count). Active restrictions link to each affected stop.
 * Backend `message`/`suggestion` strings are never rendered.
 * Blocking (error) rules are always visible even while collapsed.
 */
export function ViolationBanner({ violations, validationStatus, onSelectSlot, slotLabels, defaultExpanded = false, maxRoundsExhausted, plannerRoundsExhausted, plannerRoundsUsed }: ViolationBannerProps) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const [expanded, setExpanded] = useState(defaultExpanded);
  const isExhausted = Boolean(maxRoundsExhausted ?? plannerRoundsExhausted);
  if (!violations.length && !isExhausted) return null;

  const groups = groupByRule(violations);
  const blocking = groups.filter((group) => group.tone === "danger");
  const hasErrors = validationStatus === "invalid" || blocking.length > 0;
  const visible = expanded ? groups : blocking;
  const HeaderIcon = hasErrors ? CircleAlert : TriangleAlert;
  const headerColor = hasErrors ? tokens.color.danger : tokens.color.warningText;

  return (
    <View accessibilityLabel={en ? "Itinerary notes" : "Lưu ý về lịch trình"} style={[styles.container, hasErrors ? styles.danger : styles.warning]} testID="violation-banner">
      {isExhausted ? <View style={styles.row}><RefreshCcw color={tokens.color.danger} size={16} /><Text style={[styles.rowTitle, { color: tokens.color.danger }]}>{en ? `Optimized up to ${plannerRoundsUsed ?? 4}/4 rounds · best available plan` : `Đã tối ưu tối đa ${plannerRoundsUsed ?? 4}/4 vòng · đây là phương án tốt nhất`}</Text></View> : null}
      {groups.length ? <Pressable accessibilityLabel={expanded ? (en ? "Collapse notes" : "Thu gọn lưu ý") : (en ? "Show all notes" : "Xem tất cả lưu ý")} accessibilityRole="button" accessibilityState={{ expanded }} onPress={() => setExpanded((value) => !value)} style={styles.header} testID="violation-banner-toggle">
        <HeaderIcon color={headerColor} size={18} />
        <Text style={[styles.headerTitle, { color: headerColor }]}>{hasErrors ? (en ? `${blocking.length} ${blocking.length === 1 ? "issue" : "issues"} to fix` : `${blocking.length} vấn đề cần xử lý`) : (en ? `${groups.length} itinerary ${groups.length === 1 ? "note" : "notes"}` : `${groups.length} lưu ý về lịch trình`)}</Text>
        <ChevronDown color={tokens.color.textSecondary} size={18} style={expanded ? styles.rotated : undefined} />
      </Pressable> : null}
      {visible.length ? <View style={styles.list} testID={expanded ? "violation-banner-list" : "violation-banner-blocking"}>
        {visible.map((group) => group.rule === "restricted_area_active" && slotLabels && group.slotRefs.length
          ? group.slotRefs.map((slotRef) => {
            const slotLabel = slotLabels.get(slotRef);
            return <RuleRow group={group} key={`${group.rule}-${slotRef}`} onSelectSlot={onSelectSlot}
              slotLabel={slotLabel ?? (en ? "The related stop is no longer in this itinerary." : "Hoạt động liên quan không còn trong lịch trình này.")}
              target={slotLabel ? slotRef : undefined} />;
          })
          : <RuleRow group={group} key={group.rule} onSelectSlot={onSelectSlot} target={group.slotRefs[0]} />)}
      </View> : null}
    </View>
  );
}

function RuleRow({ group, onSelectSlot, slotLabel, target }: {
  group: RuleGroup; onSelectSlot?: (slotId: string) => void; slotLabel?: string; target?: string;
}) {
  const { Icon, title, hint } = group.copy;
  const color = toneColor(group.tone === "danger" ? "danger" : group.tone === "warning" ? "warning" : "info");
  const count = slotLabel ? null : affectedCountLabel(group);
  const content = <>
    <Icon color={color} size={17} />
    <View style={styles.rowCopy}>
      <Text style={[styles.rowTitle, { color }]}>{title}{count ? <Text style={styles.count}> · {count}</Text> : null}</Text>
      {slotLabel ? <Text style={styles.hint}>{slotLabel}</Text> : null}
      <Text style={styles.hint}>{hint}</Text>
    </View>
    {onSelectSlot && target ? <ChevronRight color={tokens.color.muted} size={16} /> : null}
  </>;
  if (onSelectSlot && target) {
    return <Pressable accessibilityHint="Mở hoạt động liên quan" accessibilityLabel={slotLabel ? `${title}. ${slotLabel}` : undefined}
      accessibilityRole="button" onPress={() => onSelectSlot(target)} style={styles.row}>{content}</Pressable>;
  }
  return <View style={styles.row}>{content}</View>;
}

const styles = StyleSheet.create({
  container: { borderRadius: tokens.radius.alert, gap: tokens.spacing.xs, paddingHorizontal: 16, paddingVertical: 14 },
  danger: { backgroundColor: tokens.color.redSoft },
  warning: { backgroundColor: tokens.color.claySoft },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 40 },
  headerTitle: { flex: 1, fontFamily: tokens.font.bold, fontSize: 13.5 },
  rotated: { transform: [{ rotate: "180deg" }] },
  list: { gap: 2 },
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 44, paddingVertical: tokens.spacing.xs },
  rowCopy: { flex: 1, minWidth: 0 },
  rowTitle: { fontFamily: tokens.font.bold, fontSize: 13 },
  count: { color: tokens.color.muted, fontFamily: tokens.font.semibold },
  hint: { color: tokens.color.ink2, fontFamily: tokens.font.regular, fontSize: 12, marginTop: 1 }
});
