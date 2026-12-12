import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { ChevronRight, CircleCheck, CircleHelp, ShieldCheck, TriangleAlert, UserRoundSearch, Wallet, type LucideIcon } from "lucide-react-native";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";

import type { TripReviews } from "../../../api/client/tourGuideApi";
import { IconBadge, toneColor } from "../../../components/IconBadge";
import { SectionHeader } from "../../../components/SectionHeader";
import { featureIcons } from "../../../theme/icons";
import { useUiLanguage } from "../../../config/uiLanguage";
import { tokens } from "../../../theme/tokens";
import { getItinerarySlotLabels, type DayPlanDTO } from "../models/itineraryContracts";
import { describeRule, lookupRuleCopy, severityTone } from "../models/violationCopy";
import { styles } from "./ReviewSummary.styles";

type Report = TripReviews["reports"][number];

const reviewersVi: Array<{ id: Report["reviewer"]; label: string; Icon: LucideIcon }> = [
  { id: "local_expert", label: "Chuyên gia địa phương", Icon: UserRoundSearch },
  { id: "budget_checker", label: "Kiểm tra ngân sách", Icon: Wallet },
  { id: "safety_reviewer", label: "Kiểm tra an toàn", Icon: ShieldCheck }
];
const reviewersEn: Array<{ id: Report["reviewer"]; label: string; Icon: LucideIcon }> = [
  { id: "local_expert", label: "Local expert", Icon: UserRoundSearch },
  { id: "budget_checker", label: "Budget checker", Icon: Wallet },
  { id: "safety_reviewer", label: "Safety reviewer", Icon: ShieldCheck }
];

const severityLabelsVi = { high: "Mức cao", medium: "Mức trung bình", low: "Mức thấp" };
const severityLabelsEn = { high: "High", medium: "Medium", low: "Low" };

export function findReviewDetails(reviews: TripReviews | null, days: readonly DayPlanDTO[]) {
  if (!reviews) return [];
  const slots = getItinerarySlotLabels(days);
  return reviews.reports.flatMap((report) => report.findings.map((finding) => ({
    reviewer: report.reviewer,
    severity: finding.severity,
    rule: finding.rule,
    copy: lookupRuleCopy(finding.rule),
    slotLabel: slots.get(finding.slot_ref),
    slotRef: finding.slot_ref
  })));
}

type ReviewDetail = ReturnType<typeof findReviewDetails>[number];
type SelectSlot = (slotId: string) => void;

function FindingRow({ detail, showReviewer, onSelectSlot }: {
  detail: ReviewDetail; showReviewer?: boolean; onSelectSlot?: SelectSlot;
}) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const reviewers = en ? reviewersEn : reviewersVi;
  const severityLabels = en ? severityLabelsEn : severityLabelsVi;
  const { reviewer, severity, copy, slotLabel, slotRef } = detail;
  const reviewerName = reviewers.find((item) => item.id === reviewer)?.label;
  const fallback = describeRule("");
  const label = copy?.title ?? (severity === "high" ? (en ? "No description for this alert" : "Chưa có mô tả cho cảnh báo này") : fallback.title);
  const location = slotLabel ?? (en ? "The related stop is no longer in this itinerary." : "Hoạt động liên quan không còn trong lịch trình này.");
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

  return slotLabel && onSelectSlot ? (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label}. ${reviewerName}. ${severityLabel}. ${location}`}
      accessibilityHint={copy ? `${copy.hint}. ${en ? "Open stop in itinerary." : "Mở điểm dừng trong lịch trình."}` : (en ? "Open stop in itinerary." : "Mở điểm dừng trong lịch trình.")}
      onPress={() => onSelectSlot(slotRef)}
      style={styles.finding}
    >
      {contents}
      <ChevronRight color={tokens.color.muted} size={16} />
    </Pressable>
  ) : <View style={styles.finding}>{contents}</View>;
}

export function HighReviewDetails({ details, onSelectSlot }: { details: readonly ReviewDetail[]; onSelectSlot?: SelectSlot }) {
  const { language } = useUiLanguage();
  const en = language === "en";
  return <View style={styles.container} testID="high-review-details">
    <SectionHeader Icon={TriangleAlert} title={en ? "High-severity alerts" : "Cảnh báo mức cao"} />
    <View style={styles.card}>
      {details.map((detail, index) => (
        <FindingRow detail={detail} key={`${detail.reviewer}-${detail.slotRef}-${index}`} showReviewer onSelectSlot={onSelectSlot} />
      ))}
    </View>
  </View>;
}

type Props = { reviews: TripReviews; details: readonly ReviewDetail[]; highDetailsShownSeparately?: boolean; onSelectSlot?: SelectSlot };

export function ReviewSummary({ reviews, details, highDetailsShownSeparately, onSelectSlot }: Props) {
  const { language } = useUiLanguage();
  const en = language === "en";
  const reviewers = en ? reviewersEn : reviewersVi;
  const missing = new Set(reviews.missing_reviewers);
  const [collapsedMap, setCollapsedMap] = useState<Partial<Record<Report["reviewer"], boolean>>>({});
  const toggleReviewer = (id: Report["reviewer"]) => {
    setCollapsedMap((prev) => ({ ...prev, [id]: !prev[id] }));
  };
  return <View style={styles.container} testID="trip-review-summary">
    <SectionHeader Icon={featureIcons.review} title={en ? `Review results · round ${reviews.review_round}` : `Kết quả kiểm tra · vòng ${reviews.review_round}`} />
    {reviews.has_high_findings ? <View style={styles.highBanner}><TriangleAlert color={tokens.color.danger} size={16} /><Text style={styles.highText}>{en ? "There are important notes to review before departure." : "Có lưu ý cần xem trước khi khởi hành."}</Text></View> : null}
    {reviewers.map(({ id, label, Icon }) => {
      const report = reviews.reports.find((item) => item.reviewer === id);
      const isMissing = missing.has(id) || !report;
      const findings = details.filter((detail) => detail.reviewer === id);
      const visibleFindings = findings.filter((detail) => !highDetailsShownSeparately || detail.severity !== "high");
      const highCount = findings.filter((detail) => detail.severity === "high").length;
      const hasBody = Boolean((highDetailsShownSeparately && highCount > 0) || visibleFindings.length > 0);
      const isExpanded = !collapsedMap[id];
      const approved = report?.verdict === "approve";
      const StatusIcon = isMissing ? CircleHelp : approved ? CircleCheck : TriangleAlert;
      const statusTone = isMissing ? "neutral" : approved ? "success" : "warning";
      const statusLabel = isMissing ? (en ? "No result yet" : "Chưa nhận được kết quả") : approved ? (en ? "Passed" : "Đạt") : (en ? "Needs adjustment" : "Cần điều chỉnh");
      return <View key={id} style={[styles.card, isMissing ? styles.cardMissing : !approved ? styles.cardWarn : undefined]}>
        <Pressable
          accessibilityLabel={label}
          accessibilityRole="button"
          accessibilityState={{ expanded: hasBody ? isExpanded : undefined }}
          disabled={!hasBody}
          onPress={() => toggleReviewer(id)}
          style={styles.cardHeader}
          testID={`review-card-toggle-${id}`}
        >
          <IconBadge Icon={Icon} size="sm" tone={statusTone === "neutral" ? "neutral" : "primary"} />
          <Text style={styles.cardTitle}>{label}</Text>
          <View style={styles.status}><StatusIcon color={toneColor(statusTone)} size={14} /><Text style={[styles.statusText, { color: toneColor(statusTone) }]}>{statusLabel}</Text></View>
          {hasBody ? (
            <MaterialIcons
              color={tokens.color.slateMuted}
              name={isExpanded ? "expand-less" : "expand-more"}
              size={22}
            />
          ) : null}
        </Pressable>
        {hasBody && isExpanded ? (
          <>
            {highDetailsShownSeparately && highCount > 0 ? <Text style={styles.findingText}>
              {en ? `${highCount} alert(s) listed under “High-severity alerts” below.` : `${highCount} cảnh báo ở mục “Cảnh báo mức cao” bên dưới.`}
            </Text> : null}
            {visibleFindings.map((detail, index) => (
              <FindingRow detail={detail} key={`${detail.slotRef}-${index}`} onSelectSlot={onSelectSlot} />
            ))}
          </>
        ) : null}
      </View>;
    })}
  </View>;
}
