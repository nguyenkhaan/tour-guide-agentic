import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ChevronDown, ChevronRight, CircleAlert, RefreshCcw, TriangleAlert } from "lucide-react-native";

import { toneColor } from "../../../components/IconBadge";
import { tokens } from "../../../theme/tokens";
import type { ValidationStatus, ViolationContract } from "../models/itineraryContracts";
import { affectedCountLabel, describeRule, groupByRule, type RuleGroup } from "../models/violationCopy";

export interface ViolationBannerProps {
  violations: ViolationContract[];
  validationStatus?: ValidationStatus;
  onSelectSlot?: (slotId: string) => void;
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
 * hint + affected count). Backend `message`/`suggestion` strings are never rendered.
 * Blocking (error) rules are always visible even while collapsed.
 */
export function ViolationBanner({ violations, validationStatus, onSelectSlot, defaultExpanded = false, maxRoundsExhausted, plannerRoundsExhausted, plannerRoundsUsed }: ViolationBannerProps) {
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
    <View accessibilityLabel="Lưu ý về lịch trình" style={[styles.container, hasErrors ? styles.danger : styles.warning]} testID="violation-banner">
      {isExhausted ? <View style={styles.row}><RefreshCcw color={tokens.color.danger} size={16} /><Text style={[styles.rowTitle, { color: tokens.color.danger }]}>Đã tối ưu tối đa {plannerRoundsUsed ?? 4}/4 vòng · đây là phương án tốt nhất</Text></View> : null}
      {groups.length ? <Pressable accessibilityLabel={expanded ? "Thu gọn lưu ý" : "Xem tất cả lưu ý"} accessibilityRole="button" accessibilityState={{ expanded }} onPress={() => setExpanded((value) => !value)} style={styles.header} testID="violation-banner-toggle">
        <HeaderIcon color={headerColor} size={18} />
        <Text style={[styles.headerTitle, { color: headerColor }]}>{hasErrors ? `${blocking.length} vấn đề cần xử lý` : `${groups.length} lưu ý về lịch trình`}</Text>
        <ChevronDown color={tokens.color.textSecondary} size={18} style={expanded ? styles.rotated : undefined} />
      </Pressable> : null}
      {visible.length ? <View style={styles.list} testID={expanded ? "violation-banner-list" : "violation-banner-blocking"}>
        {visible.map((group) => <RuleRow group={group} key={group.rule} onSelectSlot={onSelectSlot} />)}
      </View> : null}
    </View>
  );
}

function RuleRow({ group, onSelectSlot }: { group: RuleGroup; onSelectSlot?: (slotId: string) => void }) {
  const { Icon, title, hint } = group.copy;
  const color = toneColor(group.tone === "danger" ? "danger" : group.tone === "warning" ? "warning" : "info");
  const count = affectedCountLabel(group);
  const target = group.slotRefs[0];
  const content = <>
    <Icon color={color} size={17} />
    <View style={styles.rowCopy}>
      <Text style={[styles.rowTitle, { color }]}>{title}{count ? <Text style={styles.count}> · {count}</Text> : null}</Text>
      <Text style={styles.hint}>{hint}</Text>
    </View>
    {onSelectSlot && target ? <ChevronRight color={tokens.color.muted} size={16} /> : null}
  </>;
  if (onSelectSlot && target) {
    return <Pressable accessibilityHint="Mở hoạt động liên quan" accessibilityRole="button" onPress={() => onSelectSlot(target)} style={styles.row}>{content}</Pressable>;
  }
  return <View style={styles.row}>{content}</View>;
}

const styles = StyleSheet.create({
  container: { borderRadius: tokens.radius.alert, gap: tokens.spacing.xs, paddingHorizontal: 16, paddingVertical: 14 },
  danger: { backgroundColor: tokens.color.redSoft },
  warning: { backgroundColor: tokens.color.claySoft },
  header: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 40 },
  headerTitle: { flex: 1, fontFamily: tokens.font.bold, fontSize: 14 },
  rotated: { transform: [{ rotate: "180deg" }] },
  list: { gap: 2 },
  row: { alignItems: "center", flexDirection: "row", gap: tokens.spacing.sm, minHeight: 44, paddingVertical: tokens.spacing.xs },
  rowCopy: { flex: 1, minWidth: 0 },
  rowTitle: { fontFamily: tokens.font.bold, fontSize: 13 },
  count: { color: tokens.color.muted, fontFamily: tokens.font.semibold },
  hint: { color: tokens.color.ink2, fontFamily: tokens.font.regular, fontSize: 12, marginTop: 1 }
});
