import { ChevronRight, CircleCheck, Hourglass, ShieldCheck, TriangleAlert, UserRoundSearch, Wallet, type LucideIcon } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import type { TripReviews } from "../../../api/client/tourGuideApi";
import { IconBadge, toneColor } from "../../../components/IconBadge";
import { SectionHeader } from "../../../components/SectionHeader";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import type { DayPlanDTO } from "../models/itineraryContracts";
import { describeRule, lookupRuleCopy, severityTone } from "../models/violationCopy";
import { styles } from "./ReviewSummary.styles";

type Report = TripReviews["reports"][number];

const reviewers: Array<{ id: Report["reviewer"]; label: string; Icon: LucideIcon }> = [
  { id: "local_expert", label: "Chuyên gia địa phương", Icon: UserRoundSearch },
  { id: "budget_checker", label: "Kiểm tra ngân sách", Icon: Wallet },
  { id: "safety_reviewer", label: "Kiểm tra an toàn", Icon: ShieldCheck }
];

const severityLabels = { high: "Mức cao", medium: "Mức trung bình", low: "Mức thấp" };

export function findReviewDetails(reviews: TripReviews | null, days: readonly DayPlanDTO[]) {
  if (!reviews) return [];
  const slots = new Map(days.flatMap((day) => day.slots.map((slot, index) => [
    slot.slot_id, { day: day.day_number, name: slot.poi_name || `Điểm dừng ${index + 1}`, time: slot.start_time.slice(0, 5) }
  ] as const)));
  return reviews.reports.flatMap((report) => report.findings.map((finding) => ({
    reviewer: report.reviewer,
    severity: finding.severity,
    copy: lookupRuleCopy(finding.rule),
    slot: slots.get(finding.slot_ref),
    slotRef: finding.slot_ref
  })));
}

type ReviewDetail = ReturnType<typeof findReviewDetails>[number];
type SelectSlot = (slotId: string) => void;

function FindingRow({ detail, showReviewer, onSelectSlot }: {
  detail: ReviewDetail; showReviewer?: boolean; onSelectSlot?: SelectSlot;
}) {
  const { reviewer, severity, copy, slot, slotRef } = detail;
  const reviewerName = reviewers.find((item) => item.id === reviewer)?.label;
  const fallback = describeRule("");
  const label = copy?.title ?? (severity === "high" ? "Chưa có mô tả cho cảnh báo này" : fallback.title);
  const location = slot ? `Ngày ${slot.day} · ${slot.time} · ${slot.name}` : "Hoạt động liên quan không còn trong lịch trình này.";
  const severityLabel = severityLabels[severity];
  const color = toneColor(severityTone(severity));
  const Icon = copy?.Icon ?? fallback.Icon;
  const contents = <>
    <Icon color={color} size={16} />
    <View style={styles.findingBody}>
      <Text style={[styles.findingTitle, { color }]}>{label}</Text>
      <Text style={styles.findingText}>{showReviewer && reviewerName ? `${reviewerName} · ` : ""}{severityLabel}</Text>
      <Text style={styles.findingText}>{location}</Text>
      {copy ? <Text style={styles.findingText}>{copy.hint}</Text> : null}
    </View>
  </>;

  return slot && onSelectSlot ? (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label}. ${reviewerName}. ${severityLabel}. ${location}`}
      accessibilityHint={copy ? `${copy.hint}. Mở điểm dừng trong lịch trình.` : "Mở điểm dừng trong lịch trình."}
      onPress={() => onSelectSlot(slotRef)}
      style={styles.finding}
    >
      {contents}
      <ChevronRight color={tokens.color.muted} size={16} />
    </Pressable>
  ) : <View style={styles.finding}>{contents}</View>;
}

export function HighReviewDetails({ details, onSelectSlot }: { details: readonly ReviewDetail[]; onSelectSlot?: SelectSlot }) {
  return <View style={styles.container} testID="high-review-details">
    <SectionHeader Icon={TriangleAlert} title="Cảnh báo mức cao" />
    <View style={styles.card}>
      {details.map((detail, index) => (
        <FindingRow detail={detail} key={`${detail.reviewer}-${detail.slotRef}-${index}`} showReviewer onSelectSlot={onSelectSlot} />
      ))}
    </View>
  </View>;
}

type Props = { reviews: TripReviews; details: readonly ReviewDetail[]; onSelectSlot?: SelectSlot };

export function ReviewSummary({ reviews, details, onSelectSlot }: Props) {
  const missing = new Set(reviews.missing_reviewers);
  return <View style={styles.container} testID="trip-review-summary">
    <SectionHeader Icon={featureIcons.review} title={`Kết quả kiểm tra · vòng ${reviews.review_round}`} />
    {reviews.has_high_findings ? <View style={styles.highBanner}><TriangleAlert color={tokens.color.danger} size={16} /><Text style={styles.highText}>Có lưu ý cần xem trước khi khởi hành.</Text></View> : null}
    {reviewers.map(({ id, label, Icon }) => {
      const report = reviews.reports.find((item) => item.reviewer === id);
      const isMissing = missing.has(id) || !report;
      const approved = report?.verdict === "approve";
      const StatusIcon = isMissing ? Hourglass : approved ? CircleCheck : TriangleAlert;
      const statusTone = isMissing ? "neutral" : approved ? "success" : "warning";
      const statusLabel = isMissing ? "Chưa hoàn thành" : approved ? "Đạt" : "Cần điều chỉnh";
      return <View key={id} style={[styles.card, isMissing ? styles.cardMissing : !approved ? styles.cardWarn : undefined]}>
        <View style={styles.cardHeader}>
          <IconBadge Icon={Icon} size="sm" tone={statusTone === "neutral" ? "neutral" : "primary"} />
          <Text style={styles.cardTitle}>{label}</Text>
          <View style={styles.status}><StatusIcon color={toneColor(statusTone)} size={14} /><Text style={[styles.statusText, { color: toneColor(statusTone) }]}>{statusLabel}</Text></View>
        </View>
        {details.filter((detail) => detail.reviewer === id).map((detail, index) => (
          <FindingRow detail={detail} key={`${detail.slotRef}-${index}`} onSelectSlot={onSelectSlot} />
        ))}
      </View>;
    })}
  </View>;
}
