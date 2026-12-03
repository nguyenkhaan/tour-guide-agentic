import { ChevronRight, CircleCheck, Hourglass, ShieldCheck, TriangleAlert, UserRoundSearch, Wallet, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { TripReviews } from "../../../api/client/tourGuideApi";
import { IconBadge, toneColor } from "../../../components/IconBadge";
import { SectionHeader } from "../../../components/SectionHeader";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { affectedCountLabel, groupByRule } from "../models/violationCopy";
import { styles } from "./ReviewSummary.styles";

type Report = TripReviews["reports"][number];

const reviewers: Array<{ id: Report["reviewer"]; label: string; Icon: LucideIcon }> = [
  { id: "local_expert", label: "Chuyên gia địa phương", Icon: UserRoundSearch },
  { id: "budget_checker", label: "Kiểm tra ngân sách", Icon: Wallet },
  { id: "safety_reviewer", label: "Kiểm tra an toàn", Icon: ShieldCheck }
];

type Props = { reviews: TripReviews; onSelectSlot?: (slotId: string) => void };

/** Three separate reviewer cards (never merged into one score); findings use Vietnamese rule copy. */
export function ReviewSummary({ reviews, onSelectSlot }: Props) {
  const missing = new Set(reviews.missing_reviewers);
  return <View style={styles.container} testID="trip-review-summary">
    <SectionHeader Icon={featureIcons.review} title={`Kết quả kiểm tra · vòng ${reviews.review_round}`} />
    {reviews.has_high_findings ? <View style={styles.highBanner}><TriangleAlert color={tokens.color.danger} size={16} /><Text style={styles.highText}>Có lưu ý cần xem trước khi khởi hành.</Text></View> : null}
    {reviewers.map((reviewer) => {
      const report = reviews.reports.find((item) => item.reviewer === reviewer.id);
      return <ReviewerCard Icon={reviewer.Icon} key={reviewer.id} label={reviewer.label} missing={missing.has(reviewer.id) || !report} onSelectSlot={onSelectSlot} report={report} />;
    })}
  </View>;
}

function ReviewerCard({ Icon, label, report, missing, onSelectSlot }: { Icon: LucideIcon; label: string; report?: Report; missing: boolean; onSelectSlot?: (slotId: string) => void }) {
  const groups = report ? groupByRule(report.findings) : [];
  const approved = report?.verdict === "approve";
  const StatusIcon = missing ? Hourglass : approved ? CircleCheck : TriangleAlert;
  const statusTone = missing ? "neutral" : approved ? "success" : "warning";
  const statusLabel = missing ? "Chưa hoàn thành" : approved ? "Đạt" : "Cần điều chỉnh";
  return <View style={[styles.card, missing ? styles.cardMissing : !approved ? styles.cardWarn : undefined]}>
    <View style={styles.cardHeader}>
      <IconBadge Icon={Icon} size="sm" tone={statusTone === "neutral" ? "neutral" : "primary"} />
      <Text numberOfLines={1} style={styles.cardTitle}>{label}</Text>
      <View style={styles.status}><StatusIcon color={toneColor(statusTone)} size={14} /><Text style={[styles.statusText, { color: toneColor(statusTone) }]}>{statusLabel}</Text></View>
    </View>
    {groups.map((group) => {
      const target = group.slotRefs[0];
      const count = affectedCountLabel(group);
      const color = toneColor(group.tone === "danger" ? "danger" : group.tone === "warning" ? "warning" : "info");
      return <Pressable accessibilityRole={target && onSelectSlot ? "button" : undefined} disabled={!target || !onSelectSlot} key={group.rule} onPress={() => target && onSelectSlot?.(target)} style={styles.finding}>
        <group.copy.Icon color={color} size={15} />
        <Text style={styles.findingText}><Text style={{ color, fontWeight: "700" }}>{group.copy.title}</Text>{count ? ` · ${count}` : ""}</Text>
        {target && onSelectSlot ? <ChevronRight color={tokens.color.muted} size={15} /> : null}
      </Pressable>;
    })}
  </View>;
}
