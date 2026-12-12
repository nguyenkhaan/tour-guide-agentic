import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useCallback, useEffect, useRef, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { ConfirmMemoryProposal, MemoryItem, MemoryProposal, MemoryProposalResult } from "../../../api/client/memoryApi";
import { AppButton } from "../../../components/AppButton";
import { useAuth } from "../../auth/AuthContext";
import { destinationLabel } from "../../guide/guideCatalog";
import { formatMemoryDate, memoryTitle } from "./MemoryValueEditor";
import { tokens } from "../../../theme/tokens";
import { styles } from "./MemorySuggestionDialog.styles";

type DecisionListener = (proposalId: string, text: string) => void;
type Prompt = { remaining: MemoryProposal[]; notice?: string; after?: () => void; onDecision?: DecisionListener };
type ProposalAction = "save" | "discard" | "trip_only";
const expiredMessage = "Đề xuất đã hết hạn hoặc không còn khả dụng. Bạn có thể nêu lại sở thích để nhận đề xuất mới.";
const kindLabels: Record<MemoryProposal["kind"], string> = {
  food_preference: "Ăn uống", pace: "Nhịp độ", general_note: "Ghi chú chung",
  dietary_allergy: "Dị ứng", mobility: "Hỗ trợ di chuyển", visited_poi: "Địa điểm đã ghé"
};

function isCurrent(proposal: MemoryProposal) {
  return Date.parse(proposal.confirmation_expires_at) > Date.now();
}

export function useMemorySuggestion() {
  const [prompt, setPrompt] = useState<Prompt | null>(null);
  const reset = useCallback(() => setPrompt(null), []);
  const offer = useCallback((result: MemoryProposalResult | null | undefined, after?: () => void, onDecision?: DecisionListener) => {
    if (!result) {
      after?.();
      return;
    }
    const remaining = result.status === "proposed" ? result.proposals.filter(isCurrent) : [];
    const notice = result.status === "needs_clarification"
      ? result.message
      : result.status === "unavailable"
        ? "Chưa thể đưa ra đề xuất lưu sở thích lúc này."
        : remaining.length ? undefined : expiredMessage;
    // Nothing to choose: inside a conversation the notice becomes an inline assistant note instead of
    // a blocking "Đề xuất sở thích" modal that only says "Tiếp tục".
    if (!remaining.length && onDecision) {
      if (notice) onDecision(`memory-notice-${Date.now().toString(36)}`, notice);
      after?.();
      return;
    }
    setPrompt({ remaining, notice, after, onDecision });
  }, []);
  const current = prompt?.remaining[0];
  const finish = () => {
    setPrompt(null);
    prompt?.after?.();
  };
  const resolve = (message?: string) => {
    if (!prompt) return;
    const remaining = prompt.remaining.filter((item) => item.proposal_id !== current?.proposal_id && isCurrent(item));
    if (!remaining.length && !message) finish();
    else setPrompt({ ...prompt, remaining, notice: message });
  };
  const dialog = !prompt ? null : current ? (
    <ProposalDialog key={current.proposal_id} proposal={current} notice={prompt.notice} onDecision={prompt.onDecision} onResolve={resolve} />
  ) : prompt.notice ? (
    <SuggestionModal title="Đề xuất sở thích" onBack={finish}>
      <Text accessibilityLiveRegion="polite" style={styles.text}>{prompt.notice}</Text>
      <AppButton label="Tiếp tục" onPress={finish} />
    </SuggestionModal>
  ) : null;
  return { offer, dialog, reset };
}

function ProposalDialog({ proposal, notice, onDecision, onResolve }: {
  proposal: MemoryProposal; notice?: string; onDecision?: DecisionListener; onResolve: (message?: string) => void;
}) {
  const { memoryApi, rememberTripOnlyMemory } = useAuth();
  const [selected, setSelected] = useState<MemoryItem | null>(null);
  const [consenting, setConsenting] = useState(false);
  const [pendingAction, setPendingAction] = useState<ProposalAction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const request = useRef<AbortController | null>(null);
  const actions = proposal.available_actions ?? ["save", "discard"];
  const version = proposal.trip_version;
  const tripVersion = actions.includes("trip_only") && proposal.trip_id
    && typeof version === "number" && Number.isInteger(version) && version > 0 ? version : null;
  const canApplyToTrip = tripVersion !== null;
  const busy = pendingAction !== null;
  const sensitive = proposal.requires_sensitive_consent || proposal.sensitivity === "sensitive";
  const conflicts = proposal.conflicting_memories.filter((item) => proposal.conflicting_memory_ids.includes(item.memory_id));
  const needsReplacement = proposal.conflicting_memory_ids.length > 0;

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (busy) return;
    const wait = Math.max(0, Date.parse(proposal.confirmation_expires_at) - Date.now());
    const timer = setTimeout(() => { if (!request.current) onResolve(expiredMessage); }, Math.min(wait, 2_147_483_647));
    return () => clearTimeout(timer);
  }, [busy, onResolve, proposal.confirmation_expires_at]);

  const respond = async (action: ProposalAction, consent = false) => {
    if (request.current || !actions.includes(action)) return;
    if (action === "trip_only" && tripVersion === null) return;
    if (!isCurrent(proposal)) { onResolve(expiredMessage); return; }
    if (action === "save" && ((sensitive && !consent) || (needsReplacement && !selected))) return;
    const controller = new AbortController();
    request.current = controller;
    setPendingAction(action);
    setError(null);
    try {
      if (action === "trip_only" && tripVersion !== null) {
        const receipt = await memoryApi.applyMemoryToTrip(proposal.proposal_id, { expected_version: tripVersion }, controller.signal);
        if (controller.signal.aborted) return;
        if (receipt.trip_id !== proposal.trip_id || receipt.storage !== "session_only") {
          setError("Chưa xác nhận được lưu ý tạm cho chuyến này. Bạn có thể thử lại.");
          return;
        }
        const remembered = rememberTripOnlyMemory(receipt);
        if (remembered) onDecision?.(proposal.proposal_id, "Đã áp dụng sở thích cho riêng chuyến này.");
        onResolve(remembered ? "Đã thêm lưu ý tạm để lập hoặc tối ưu lịch trình chuyến này." : expiredMessage);
        return;
      }
      if (action === "save") {
        const body: ConfirmMemoryProposal = {
          consent_to_sensitive_storage: consent,
          ...(selected ? { replace_memory_id: selected.memory_id, expected_updated_at: selected.updated_at } : {})
        };
        await memoryApi.confirmMemoryProposal(proposal.proposal_id, body, controller.signal);
      } else if (action === "discard") {
        await memoryApi.declineMemoryProposal(proposal.proposal_id, controller.signal);
      }
      if (!controller.signal.aborted) {
        onDecision?.(proposal.proposal_id, action === "save" ? "Sở thích của bạn đã được lưu." : "Đã bỏ qua đề xuất lưu sở thích.");
        onResolve(action === "save" ? "Đã lưu sở thích." : undefined);
      }
    } catch (caught) {
      if (controller.signal.aborted) return;
      const failure = asApiClientError(caught);
      if (failure.status === 404) onResolve(action === "discard" ? undefined : expiredMessage);
      else if (failure.kind === "conflict") onResolve("Hồ sơ hoặc sở thích đã thay đổi. Hãy nêu lại sở thích để nhận đề xuất mới.");
      else if (failure.kind === "unauthorized" || failure.status === 403) {
        onResolve("Phiên hiện tại không còn quyền xử lý đề xuất. Hãy đăng nhập lại nếu cần.");
      } else {
        setError(action === "save" ? "Chưa xác nhận được kết quả lưu. Bạn có thể thử lại."
          : action === "trip_only" ? "Chưa xác nhận được lưu ý tạm cho chuyến này. Bạn có thể thử lại."
          : "Chưa gửi được lựa chọn bỏ qua. Bạn có thể thử lại hoặc đóng đề xuất.");
      }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPendingAction(null);
    }
  };

  const goBack = () => {
    if (busy) return;
    if (consenting) { setConsenting(false); return; }
    if (actions.includes("discard")) void respond("discard");
    else onResolve();
  };
  const title = consenting ? "Lưu thông tin nhạy cảm?"
    : canApplyToTrip ? "Bạn muốn dùng sở thích này thế nào?" : "Lưu sở thích cho chuyến sau?";
  return <SuggestionModal title={title} onBack={goBack}>
    {notice ? <Text accessibilityLiveRegion="polite" style={styles.text}>{notice}</Text> : null}
    {/* PRO-03: the user's own words, a `.mem` summary (red wash when sensitive), then real scope and retention */}
    <Text style={styles.text}>Trợ lý nhận thấy bạn muốn <Text style={styles.quote}>“{proposal.source}”</Text>. Lưu lại cho các chuyến sau?</Text>
    <View style={[styles.mem, sensitive && styles.memSensitive]}>
      <View style={styles.memOverline}>
        {sensitive ? <MaterialIcons color={tokens.color.alertRed} name="lock" size={13} /> : null}
        <Text style={[styles.overline, sensitive && styles.overlineSensitive]}>{`${kindLabels[proposal.kind]} · ${sensitive ? "nhạy cảm" : "thông thường"}`}</Text>
      </View>
      <Text style={styles.memTitle}>{memoryTitle(proposal.value)}</Text>
      <View style={styles.kv}><Text style={styles.kvKey}>Phạm vi</Text><Text style={styles.kvValue}>{proposal.scope === "global" ? "Mọi chuyến đi" : destinationLabel(proposal.destination_id ?? "")}</Text></View>
      <View style={[styles.kv, styles.kvLast]}><Text style={styles.kvKey}>Thời hạn</Text><Text style={styles.kvValue}>{proposal.retention_days} ngày</Text></View>
    </View>
    <Text style={styles.caption}>{consenting
      ? "Bạn đồng ý lưu thông tin nhạy cảm trong 30 ngày kể từ lúc xác nhận."
      : `Nếu bạn đồng ý, nội dung được lưu trong ${proposal.retention_days} ngày. Bạn có thể xóa bất cứ lúc nào.`}</Text>
    {!consenting && needsReplacement ? <>
      <Text style={styles.summary}>{canApplyToTrip
        ? "Khi lưu cho chuyến sau, chọn sở thích đã lưu mà bạn muốn thay thế"
        : "Chọn sở thích đã lưu mà bạn muốn thay thế"}</Text>
      {conflicts.map((item) => <Pressable key={item.memory_id} accessibilityRole="radio" disabled={busy}
        accessibilityState={{ selected: selected?.memory_id === item.memory_id, disabled: busy }}
        onPress={() => setSelected(item)} style={[styles.conflict, selected?.memory_id === item.memory_id && styles.selected]}>
        <MemoryDetails item={item} />
        <Text style={styles.quote}>“{item.source}”</Text>
        <Text style={styles.text}>Hết hạn {formatMemoryDate(item.expires_at)}</Text>
      </Pressable>)}
    </> : null}
    {consenting && selected ? <View style={styles.preview}>
      <Text style={styles.summary}>Sở thích sẽ được thay thế</Text>
      <MemoryDetails item={selected} />
    </View> : null}
    {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
    {/* Stacked like the kit sheet: save first, trip-only when offered, then decline/back */}
    <View style={styles.actions}>
      {actions.includes("save") ? <AppButton label={consenting ? "Xác nhận lưu" : needsReplacement ? "Lưu thay thế" : "Đồng ý lưu"}
        disabled={busy || (needsReplacement && !selected)} loading={pendingAction === "save"} onPress={() => {
          if (sensitive && !consenting) { setError(null); setConsenting(true); }
          else void respond("save", consenting);
        }} /> : null}
      {!consenting && canApplyToTrip ? <AppButton label="Chỉ dùng cho chuyến này" variant="soft"
        disabled={busy} loading={pendingAction === "trip_only"} onPress={() => void respond("trip_only")} /> : null}
      {consenting || actions.includes("discard") ? <AppButton label={consenting ? "Quay lại" : "Không lưu"} variant="outline"
        disabled={busy} onPress={goBack} /> : null}
    </View>
    {error || (!actions.includes("save") && !actions.includes("discard") && !canApplyToTrip) ?
      <AppButton label="Đóng đề xuất" variant="outline" disabled={busy} onPress={() => onResolve()} /> : null}
  </SuggestionModal>;
}

function MemoryDetails({ item }: { item: MemoryItem | MemoryProposal }) {
  const { value } = item;
  return <>
    <Text style={styles.summary}>{memoryTitle(value)}</Text>
    <Text style={styles.text}>{kindLabels[item.kind]} · {item.sensitivity === "sensitive" ? "Nhạy cảm" : "Thông thường"}</Text>
    <Text style={styles.text}>Phạm vi · {item.scope === "global" ? "Mọi chuyến đi" : destinationLabel(item.destination_id ?? "")}</Text>
    {"max_walking_km_per_day" in value && value.max_walking_km_per_day != null ?
      <Text style={styles.text}>Đi bộ tối đa {value.max_walking_km_per_day} km mỗi ngày</Text> : null}
    {"requires_step_free_access" in value && value.requires_step_free_access != null ?
      <Text style={styles.text}>{value.requires_step_free_access ? "Cần lối đi không bậc thang" : "Không yêu cầu lối đi không bậc thang"}</Text> : null}
    {("cuisine_or_dish" in value || "item" in value) && value.note ? <Text style={styles.text}>{value.note}</Text> : null}
  </>;
}

/** PRO-03 bottom sheet: grab, `psychology` itile + title, scrollable body. */
function SuggestionModal({ title, onBack, children }: { title: string; onBack: () => void; children: React.ReactNode }) {
  return <Modal transparent animationType="slide" visible onRequestClose={onBack}>
    <View style={styles.backdrop}>
      <View accessibilityViewIsModal style={styles.card} testID="memory-suggestion-dialog">
        <View style={styles.grab} />
        <View style={styles.header}>
          <View importantForAccessibility="no" style={styles.icon}><MaterialIcons color={tokens.color.roamBlue} name="psychology" size={22} /></View>
          <View style={styles.headerCopy}>
            <Text accessibilityRole="header" style={styles.title}>{title}</Text>
            <Text style={styles.caption}>Trợ lý muốn ghi nhớ cho chuyến sau</Text>
          </View>
        </View>
        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.content}>{children}</ScrollView>
      </View>
    </View>
  </Modal>;
}
