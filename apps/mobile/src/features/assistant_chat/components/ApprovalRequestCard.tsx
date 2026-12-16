import { useState } from "react";
import { Pressable, Switch, Text, View } from "react-native";

import type { ApprovalRequest } from "../../../api/client/tourGuideApi";
import { AppButton } from "../../../components/AppButton";
import { styles } from "./ApprovalRequestCard.styles";

type ConfirmOptions = { consent_to_sensitive_storage: boolean };

type Props = {
  approval: ApprovalRequest;
  onConfirm: (approvalId: string, options: ConfirmOptions) => void;
  onCancel: (approvalId: string) => void;
  busy?: boolean;
  error?: string | null;
};

const TYPE_LABELS: Record<ApprovalRequest["action_type"], string> = {
  create_itinerary: "Lịch trình mới",
  adjust_itinerary: "Điều chỉnh lịch trình",
  memory_save: "Ghi nhớ"
};

const STATUS_LABELS: Record<ApprovalRequest["status"], string> = {
  pending: "Đang chờ",
  approved: "Đã xác nhận",
  cancelled: "Đã hủy",
  superseded: "Đã thay thế",
  expired: "Hết hạn",
  conflict: "Xung đột"
};

function formatVnd(value: number | null | undefined): string | null {
  if (value == null || !Number.isFinite(value)) return null;
  return `${Math.round(value).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".")} ₫`;
}

function formatBudgetValue(value: string | number | null | undefined): string {
  if (value == null) return "chưa có";
  if (typeof value === "string" && value.trim() === "") return "chưa có";
  return formatVnd(Number(value)) ?? "chưa có";
}

function formatCompactVnd(value: number): string {
  if (value >= 1_000) return `${Math.round(value / 1_000).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".")}k ₫`;
  return `${value} ₫`;
}

export function ApprovalRequestCard({ approval, onConfirm, onCancel, busy = false, error }: Props) {
  const [sensitiveConsent, setSensitiveConsent] = useState(false);
  const [showWarnings, setShowWarnings] = useState(false);
  const [showFindings, setShowFindings] = useState(false);
  const preview = approval.itinerary_preview ?? approval.adjustment_preview;
  const sensitiveRequired = approval.memory_preview?.requires_sensitive_consent === true;
  const closed = ["approved", "cancelled", "superseded", "expired", "conflict"].includes(approval.status);
  const disabled = busy || closed;
  const confirmDisabled = disabled || (sensitiveRequired && !sensitiveConsent);
  const warningLabel = preview?.costs?.has_unverified_cost || (preview?.costs?.unverified_cost_vnd ?? 0) > 0
    ? "Chi phí chưa xác minh"
    : null;

  return (
    <View style={styles.card} testID={`assistant-approval-card-${approval.approval_id}`}>
      <View style={styles.header}>
        <View style={styles.eyebrowRow}>
          <Text style={styles.typeLabel}>{TYPE_LABELS[approval.action_type]}</Text>
          <View style={styles.badge}>
            <Text style={styles.badgeText}>{STATUS_LABELS[approval.status]}</Text>
          </View>
        </View>
        <Text style={styles.title}>{approval.title}</Text>
        <Text style={styles.summary}>{approval.summary}</Text>
        {approval.status === "approved" ? <Text style={styles.approved}>Đề xuất đã được phê duyệt. Nội dung bên dưới là dữ liệu đã được xác nhận.</Text> : null}
      </View>

      {preview?.days?.length ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Lịch trình xem trước</Text>
          {preview.days.map((day) => (
            <View key={`${approval.approval_id}-day-${day.day_number}`} style={styles.day}>
              <Text style={styles.dayTitle}>Ngày {day.day_number} · {day.date}</Text>
              {day.slots.map((slot) => {
                const cost = formatVnd(slot.cost_vnd);
                return (
                  <View key={`${approval.approval_id}-${slot.slot_id}`} style={styles.slot}>
                    <Text style={styles.slotName}>{slot.poi_name ?? slot.poi_id ?? "Điểm dừng"}</Text>
                    <Text style={styles.meta}>
                      {slot.start_time.slice(0, 5)} - {slot.end_time.slice(0, 5)}
                      {cost ? ` · ${formatCompactVnd(slot.cost_vnd ?? 0)}` : " · giá chưa có"}
                    </Text>
                  </View>
                );
              })}
            </View>
          ))}
        </View>
      ) : null}

      {approval.adjustment_preview?.diff?.length ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Thay đổi trên máy chủ</Text>
          {approval.adjustment_preview.diff.map((item, index) => (
            <Text key={`${approval.approval_id}-diff-${index}`} style={styles.diffRow}>
              {item.change === "budget"
                ? `Ngân sách: ${formatBudgetValue(item.before)} → ${formatBudgetValue(item.after)}`
                : `${item.change === "added" ? "Thêm" : item.change === "removed" ? "Bỏ" : "Đổi"}: ${item.before ?? "trống"} → ${item.after ?? "trống"}`}
            </Text>
          ))}
        </View>
      ) : null}

      {preview?.costs ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Chi phí</Text>
          <Text style={styles.cost}>
            Tổng: {formatVnd(preview.costs.total_cost_vnd) ?? "chưa xác minh"}
          </Text>
          {warningLabel ? (
            <Text style={styles.warning}>
              {warningLabel}
            </Text>
          ) : null}
        </View>
      ) : null}

      {preview?.warnings?.length ? (
        <View style={styles.section}>
          <Pressable accessibilityRole="button" accessibilityState={{ expanded: showWarnings }} onPress={() => setShowWarnings(!showWarnings)} testID={`assistant-approval-warnings-${approval.approval_id}`}>
            <Text style={styles.sectionTitle}>Cảnh báo ({preview.warnings.length}) {showWarnings ? "▴" : "▾"}</Text>
          </Pressable>
          {showWarnings ? preview.warnings.map((warning) => <Text key={`${approval.approval_id}-${warning}`} style={styles.warning}>{warning}</Text>) : null}
        </View>
      ) : null}

      {preview?.review_findings?.length ? (
        <View style={styles.section}>
          <Pressable accessibilityRole="button" accessibilityState={{ expanded: showFindings }} onPress={() => setShowFindings(!showFindings)} testID={`assistant-approval-findings-${approval.approval_id}`}>
            <Text style={styles.sectionTitle}>Kết quả rà soát ({preview.review_findings.length}) {showFindings ? "▴" : "▾"}</Text>
          </Pressable>
          {showFindings ? preview.review_findings.map((finding) => <Text key={`${approval.approval_id}-${finding}`} style={styles.finding}>{finding}</Text>) : null}
        </View>
      ) : null}

      {approval.memory_preview ? (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Thông tin sẽ ghi nhớ</Text>
          <Text style={styles.summary}>{approval.memory_preview.statement}</Text>
          {sensitiveRequired ? (
            <View style={styles.consentRow}>
              <Text style={styles.consentLabel}>Đồng ý lưu thông tin nhạy cảm</Text>
              <Switch
                accessibilityLabel="Đồng ý lưu thông tin nhạy cảm"
                accessibilityRole="switch"
                disabled={disabled}
                onValueChange={setSensitiveConsent}
                testID={`assistant-approval-sensitive-consent-${approval.approval_id}`}
                value={sensitiveConsent}
              />
            </View>
          ) : null}
        </View>
      ) : null}

      {error ? (
        <View accessibilityRole="alert" style={styles.error}>
          <Text style={styles.errorText}>{error}</Text>
        </View>
      ) : null}

      <View style={styles.actions}>
        <AppButton
          disabled={confirmDisabled}
          fullWidth={false}
          label={approval.action_type === "memory_save" ? "Lưu" : "Xác nhận"}
          onPress={() => onConfirm(approval.approval_id, { consent_to_sensitive_storage: sensitiveConsent })}
          style={styles.action}
          testID={`assistant-approval-confirm-${approval.approval_id}`}
        />
        <AppButton
          disabled={disabled}
          fullWidth={false}
          label="Hủy"
          onPress={() => onCancel(approval.approval_id)}
          style={styles.action}
          testID={`assistant-approval-cancel-${approval.approval_id}`}
          variant="outline"
        />
      </View>
    </View>
  );
}
