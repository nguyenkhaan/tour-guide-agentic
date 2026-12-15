import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { ItineraryProposal, TourGuideApi, TripResponse } from "../../api/client/tourGuideApi";
import { ApiClientError } from "../../api/client/errors";
import { PlanBoardCard } from "../../features/trip/components/PlanBoardCard";
import { AppButton } from "../AppButton";

type Props = { proposal: ItineraryProposal; api: TourGuideApi; onOpen?: (tripId: string) => void };

export function ItineraryProposalCard({ proposal, api, onOpen }: Props) {
  const [current, setCurrent] = useState(proposal);
  const [savedTrip, setSavedTrip] = useState<TripResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [conflicted, setConflicted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [acknowledged, setAcknowledged] = useState(false);
  const key = useRef(`preview-${proposal.proposal_id}-${proposal.revision}`);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    let active = true;
    void api.getItineraryProposal?.(proposal.session_id, proposal.proposal_id)
      .then((value) => { if (active && value) setCurrent((previous) => previous.status === "applied" || previous.status === "cancelled" ? previous : value); })
      .catch(() => { if (active) setError("Chưa kiểm tra được trạng thái đề xuất. Hãy mở lại hội thoại."); });
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => { active = false; clearInterval(timer); };
  }, [api, proposal.session_id, proposal.proposal_id]);
  useEffect(() => {
    let active = true;
    if (current.status === "applied" && current.result_trip_id && api.getTrip) {
      void api.getTrip(current.result_trip_id).then((trip) => {
        if (active) setSavedTrip(trip);
      }).catch(() => { if (active) setError("Chuyến đi đã lưu nhưng chưa tải được thông tin. Hãy mở lại hội thoại."); });
    }
    return () => { active = false; };
  }, [api, current.status, current.result_trip_id]);
  const expired = Date.parse(current.expires_at) <= now;
  const pending = current.status === "awaiting_confirmation" && !expired && !conflicted;
  const act = async (confirm: boolean) => {
    if (busy || !pending) return;
    setBusy(true); setError(null);
    try {
      if (confirm) {
        if (!api.confirmItineraryProposal) throw new Error("unavailable");
        const result = await api.confirmItineraryProposal(current.session_id, current.proposal_id, {
          revision: current.revision, digest: current.digest, idempotency_key: key.current,
          acknowledge_high_findings: acknowledged
        });
        setCurrent(result.proposal);
        setSavedTrip(result.trip ?? null);
      } else {
        if (!api.cancelItineraryProposal) throw new Error("unavailable");
        setCurrent(await api.cancelItineraryProposal(current.session_id, current.proposal_id));
      }
    } catch (failure) {
      const conflict = failure instanceof ApiClientError && failure.kind === "conflict";
      if (conflict) setConflicted(true);
      try {
        const latest = await api.getItineraryProposal?.(current.session_id, current.proposal_id);
        if (latest) setCurrent(latest);
        if (conflict && latest?.status !== "applied") setError("Lịch trình hoặc dữ liệu đề xuất đã thay đổi. Hãy mở lại lịch trình và yêu cầu bản xem trước mới trước khi lưu.");
        else if (!latest || latest.status === "awaiting_confirmation") setError("Chưa xác nhận được kết quả. Hãy kiểm tra kết nối và đề xuất trước khi thử lại.");
      } catch { setError("Chưa đối soát được kết quả. Hãy mở lại hội thoại để kiểm tra."); }
    } finally { setBusy(false); }
  };
  return <View testID="itinerary-proposal-card" style={{ padding: 16, gap: 8 }}>
    <Text accessibilityRole="header">{current.title ?? "Bản xem trước chuyến đi"}</Text>
    <Text>{current.destination_id} · {current.profile.start_date} → {current.profile.end_date}</Text>
    <Text>Người lớn: {current.profile.travelers?.adults ?? "Chưa xác minh"} · Trẻ em: {current.profile.travelers?.children?.length ?? "Chưa xác minh"}</Text>
    <Text>Ngân sách: {current.profile.budget_vnd?.total == null ? "Chưa xác minh" : `${current.profile.budget_vnd?.total} VND`}</Text>
    <Text>Nhịp độ: {current.profile.pace ?? "Chưa xác minh"} · Di chuyển: {current.profile.transport ?? "Chưa xác minh"}</Text>
    <Text>Sở thích: {current.profile.interests?.join(", ") || "Chưa nêu"}</Text>
    <Text>Lưu trú: {current.profile.lodging == null ? "Chưa xác minh" : current.profile.lodging.mode === "none" ? "Không cần" : current.profile.lodging.mode === "selected" ? (current.profile.lodging.accommodation_poi_id ?? "Chưa xác minh") : "Để hệ thống chọn"}</Text>
    {current.profile.hard_constraints?.map((note, index) => <Text key={`constraint-${index}`}>{note}</Text>)}
    <Text>Chi phí đã xác minh: {current.validation.summary.total_cost_vnd} VND{current.validation.summary.has_incomplete_budget ? " — chưa đầy đủ, còn khoản chưa xác minh" : ""}</Text>
    <Text>Hết hạn: {current.expires_at}</Text>
    {current.operation === "update" ? <View testID="itinerary-update-diff" style={{ gap: 6 }}>
      <Text accessibilityRole="header">Thay đổi lịch trình · phiên bản gốc {current.base_version}</Text>
      <Text>Ngày thay đổi: {current.diff.changed_days.join(", ")}</Text>
      <Text>Thêm: {current.diff.added_count} · Bỏ: {current.diff.removed_count} · Sửa: {current.diff.modified_count}</Text>
      {current.diff.changes.map((change, index) => <View key={`${change.slot_id}-${index}`}>
        <Text>Ngày {change.day_number} · {{ added: "Thêm", removed: "Bỏ", modified: "Sửa" }[change.change_type]} · {change.before_poi_id ?? "Không có"} → {change.after_poi_id ?? "Không có"}</Text>
        <Text>Giờ: {change.before_start_time ?? "Không có"}–{change.before_end_time ?? "Không có"} → {change.after_start_time ?? "Không có"}–{change.after_end_time ?? "Không có"}</Text>
        <Text>Chi phí: {change.before_cost_vnd == null ? "Chưa xác minh" : `${change.before_cost_vnd} VND`} → {change.after_cost_vnd == null ? "Chưa xác minh" : `${change.after_cost_vnd} VND`}</Text>
      </View>)}
      <Text>Chênh lệch chi phí: {current.diff.cost_delta_status === "verified" && current.diff.cost_delta_vnd != null ? `${current.diff.cost_delta_vnd > 0 ? "+" : ""}${current.diff.cost_delta_vnd} VND` : "Chưa xác minh"}</Text>
      <Text>Booking tiếp tục dùng xác nhận riêng.</Text>
    </View> : null}
    {current.itinerary.days.map((day) => <View key={day.day_number}>
      <Text>Ngày {day.day_number} · {day.date}</Text>
      {day.slots.map((slot) => <View key={slot.slot_id}>
        <Text>{slot.start_time}–{slot.end_time} · {slot.poi_name ?? slot.poi_id}</Text>
        <Text>Chi phí: {slot.cost_vnd == null || slot.price_status !== "verified" ? "Chưa xác minh" : `${slot.cost_vnd} VND`}</Text>
        <Text>Giờ mở cửa: {slot.opening_hours_status === "verified" && slot.opening_hours ? slot.opening_hours : "Chưa xác minh"}</Text>
        <Text>Di chuyển: {slot.travel_minutes_from_prev == null || slot.travel_status !== "verified" ? "Chưa xác minh" : `${slot.travel_minutes_from_prev} phút`}</Text>
        {slot.note ? <Text>{slot.note}</Text> : null}
      </View>)}
    </View>)}
    {current.validation.violations.map((item, index) => <Text key={index}>{item.message}</Text>)}
    {!current.review.review_complete ? <Text>Đánh giá chưa hoàn tất.</Text> : null}
    {current.review.reports.flatMap((report) => report.findings.map((item, index) => <Text key={`${report.reviewer}-${index}`}>{item.message} — {item.suggestion}</Text>))}
    {current.review.has_high_findings && pending ? <AppButton label={acknowledged ? "Đã đọc cảnh báo quan trọng" : "Xác nhận đã đọc cảnh báo quan trọng"} onPress={() => setAcknowledged(!acknowledged)} /> : null}
    {error ? <Text accessibilityRole="alert">{error}</Text> : null}
    {current.status === "applied" ? <Text>{current.operation === "update" ? "Đã lưu thay đổi lịch trình." : "Đã lưu chuyến đi."}</Text> : <Text>{expired ? "Đề xuất đã hết hạn" : {
      preparing: "Đang chuẩn bị", awaiting_confirmation: "Chưa lưu — đang chờ bạn xác nhận",
      cancelled: "Đã hủy đề xuất", superseded: "Đã có đề xuất mới", expired: "Đề xuất đã hết hạn"
    }[current.status]}</Text>}
    {current.status === "applied" && savedTrip && onOpen ? <PlanBoardCard trip={{
      trip_id: savedTrip.trip_id, title: savedTrip.title, destination_id: savedTrip.destination_id,
      start_date: savedTrip.start_date, end_date: savedTrip.end_date, status: savedTrip.status,
      itinerary_confirmation: savedTrip.itinerary_confirmation,
      budget_total_vnd: savedTrip.planning_profile?.budget_vnd?.total,
      day_count: savedTrip.itinerary?.days.length,
      created_at: savedTrip.created_at
    }} onOpen={() => onOpen(savedTrip.trip_id)} /> : null}
    <AppButton label={current.operation === "update" ? "Lưu thay đổi lịch trình" : "Xác nhận lưu chuyến đi"} disabled={!pending || busy || (current.review.has_high_findings && !acknowledged)} onPress={() => void act(true)} />
    <AppButton label="Hủy đề xuất lịch trình" disabled={!pending || busy} onPress={() => void act(false)} />
  </View>;
}
