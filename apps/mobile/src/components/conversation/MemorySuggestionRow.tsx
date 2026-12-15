import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";

import { asApiClientError } from "../../api/client/errors";
import type { MemoryApi, MemoryProposal, MemoryProposalResult } from "../../api/client/memoryApi";
import { AppButton } from "../AppButton";
import { destinationLabel } from "../../features/guide/guideCatalog";
import { formatMemoryDate } from "../../features/profile/components/MemoryValueEditor";
import { styles } from "./MemorySuggestionRow.styles";

const EXPIRED_COPY =
  "Đề xuất lưu sở thích đã hết hạn hoặc không còn khả dụng. Bạn có thể nêu lại sở thích nếu muốn lưu.";
const FAILED_COPY = "Chưa xử lý được lựa chọn. Bạn có thể thử lại.";
const SAVED_COPY = "Đã lưu sở thích cho các lần tư vấn sau.";
const DECLINED_COPY = "Đã hủy lưu sở thích.";

const PACE_LABELS = {
  relaxed: "nhịp độ thư thả",
  moderate: "nhịp độ vừa phải",
  packed: "nhịp độ dày lịch"
} as const;

export function isMemoryProposalExpired(proposal: MemoryProposal, now = Date.now()): boolean {
  const expiresAt = Date.parse(proposal.confirmation_expires_at);
  return Number.isNaN(expiresAt) || expiresAt <= now;
}

export function needsConsentOrChoiceDialog(proposal: MemoryProposal): boolean {
  const canTripOnly =
    Boolean(proposal.available_actions?.includes("trip_only")) &&
    Boolean(proposal.trip_id) &&
    typeof proposal.trip_version === "number" &&
    Number.isInteger(proposal.trip_version) &&
    proposal.trip_version > 0;
  return (
    proposal.requires_sensitive_consent ||
    proposal.sensitivity === "sensitive" ||
    proposal.conflicting_memory_ids.length > 0 ||
    canTripOnly
  );
}

export function preferencePhrase(proposal: MemoryProposal): string {
  const { value } = proposal;
  if ("preferred_pace" in value) return `ưu tiên ${PACE_LABELS[value.preferred_pace]}`;
  if ("cuisine_or_dish" in value) {
    const verb = value.preference === "dislike" ? "không thích" : "thích";
    return `${verb} ${value.cuisine_or_dish}`;
  }
  if ("label_vi" in value) return `cần lưu ý dị ứng ${value.label_vi}`;
  if ("visited_date" in value) return `đã ghé địa điểm vào ${formatMemoryDate(value.visited_date)}`;
  if (proposal.kind === "mobility") return `cần hỗ trợ di chuyển (${value.note})`;
  return `có lưu ý "${value.note}"`;
}

function scopeAndRetentionPreview(proposal: MemoryProposal): string {
  const scope =
    proposal.scope === "destination" && proposal.destination_id
      ? `Riêng ${destinationLabel(proposal.destination_id)}`
      : "Tất cả chuyến đi";
  const sensitive = proposal.requires_sensitive_consent || proposal.sensitivity === "sensitive";
  const retention = sensitive
    ? `Lưu tối đa ${proposal.retention_days} ngày · cần xác nhận riêng`
    : `Lưu tối đa ${proposal.retention_days} ngày`;
  return `${scope} · ${retention}`;
}

export type MemorySuggestionRowProps = {
  suggestion: MemoryProposalResult;
  memoryApi: Pick<MemoryApi, "confirmMemoryProposal" | "declineMemoryProposal">;
  onNeedsDialog: (proposal: MemoryProposal, onOutcome: (message: string) => void) => void;
  onResolved?: (proposalId: string, outcome: "saved" | "declined" | "expired") => void;
  disabled?: boolean;
};

type ItemState = "idle" | "saving" | "declining" | "resolved" | "expired";

function ProposalSuggestionItem({
  proposal,
  memoryApi,
  onNeedsDialog,
  onResolved,
  disabled = false
}: {
  proposal: MemoryProposal;
  memoryApi: Pick<MemoryApi, "confirmMemoryProposal" | "declineMemoryProposal">;
  onNeedsDialog: (proposal: MemoryProposal, onOutcome: (message: string) => void) => void;
  onResolved?: (proposalId: string, outcome: "saved" | "declined" | "expired") => void;
  disabled?: boolean;
}) {
  const [state, setState] = useState<ItemState>(() =>
    isMemoryProposalExpired(proposal) ? "expired" : "idle"
  );
  const [statusMessage, setStatusMessage] = useState<string | null>(() =>
    isMemoryProposalExpired(proposal) ? EXPIRED_COPY : null
  );
  const [error, setError] = useState<string | null>(null);
  const inFlight = useRef(false);

  useEffect(() => {
    if (state !== "idle") return;
    const wait = Date.parse(proposal.confirmation_expires_at) - Date.now();
    if (Number.isNaN(wait) || wait <= 0) {
      setState("expired");
      setStatusMessage(EXPIRED_COPY);
      onResolved?.(proposal.proposal_id, "expired");
      return;
    }
    const timer = setTimeout(() => {
      if (!inFlight.current) {
        setState("expired");
        setStatusMessage(EXPIRED_COPY);
        onResolved?.(proposal.proposal_id, "expired");
      }
    }, Math.min(wait, 2_147_483_647));
    return () => clearTimeout(timer);
  }, [onResolved, proposal.confirmation_expires_at, proposal.proposal_id, state]);

  const sensitive = proposal.requires_sensitive_consent || proposal.sensitivity === "sensitive";
  const isTerminal = state === "resolved" || state === "expired";
  const busy = state === "saving" || state === "declining";

  const handleSave = async () => {
    if (disabled || busy || isTerminal || inFlight.current) return;
    if (isMemoryProposalExpired(proposal)) {
      setState("expired");
      setStatusMessage(EXPIRED_COPY);
      onResolved?.(proposal.proposal_id, "expired");
      return;
    }
    setError(null);
    if (needsConsentOrChoiceDialog(proposal)) {
      onNeedsDialog(proposal, (message) => {
        setState("resolved");
        setStatusMessage(message);
        onResolved?.(proposal.proposal_id, "saved");
      });
      return;
    }
    inFlight.current = true;
    setState("saving");
    try {
      await memoryApi.confirmMemoryProposal(proposal.proposal_id, {
        consent_to_sensitive_storage: false
      });
      setState("resolved");
      setStatusMessage(SAVED_COPY);
      onResolved?.(proposal.proposal_id, "saved");
    } catch (caught) {
      const failure = asApiClientError(caught);
      if (
        failure.status === 404 ||
        failure.status === 401 ||
        failure.status === 403 ||
        failure.status === 409
      ) {
        setState("expired");
        setStatusMessage(EXPIRED_COPY);
        onResolved?.(proposal.proposal_id, "expired");
      } else {
        setState("idle");
        setError(FAILED_COPY);
      }
    } finally {
      inFlight.current = false;
    }
  };

  const handleCancel = async () => {
    if (disabled || busy || isTerminal || inFlight.current) return;
    setError(null);
    inFlight.current = true;
    setState("declining");
    try {
      await memoryApi.declineMemoryProposal(proposal.proposal_id);
      setState("resolved");
      setStatusMessage(DECLINED_COPY);
      onResolved?.(proposal.proposal_id, "declined");
    } catch (caught) {
      const failure = asApiClientError(caught);
      if (
        failure.status === 404 ||
        failure.status === 401 ||
        failure.status === 403 ||
        failure.status === 409
      ) {
        setState("expired");
        setStatusMessage(EXPIRED_COPY);
        onResolved?.(proposal.proposal_id, "expired");
      } else {
        setState("idle");
        setError(FAILED_COPY);
      }
    } finally {
      inFlight.current = false;
    }
  };

  if (state === "resolved" && statusMessage) {
    return (
      <View style={styles.card} testID={`memory-suggestion-resolved-${proposal.proposal_id}`}>
        <Text accessibilityLiveRegion="polite" style={styles.statusText}>
          {statusMessage}
        </Text>
      </View>
    );
  }

  return (
    <View style={styles.card} testID="memory-suggestion-row">
      <Text style={styles.prompt}>
        {`Tôi thấy bạn ${preferencePhrase(proposal)}, bạn có muốn lưu sở thích này cho những lần tư vấn sau?`}
      </Text>
      <Text style={sensitive ? styles.sensitiveBadge : styles.meta}>
        {scopeAndRetentionPreview(proposal)}
      </Text>
      {state === "expired" && statusMessage ? (
        <Text accessibilityLiveRegion="polite" style={styles.statusText}>
          {statusMessage}
        </Text>
      ) : null}
      {error ? (
        <Text accessibilityRole="alert" style={styles.error}>
          {error}
        </Text>
      ) : null}
      <View style={styles.actions}>
        <AppButton
          accessibilityLabel="Lưu sở thích"
          disabled={disabled || busy || isTerminal}
          fullWidth={false}
          label="Lưu"
          loading={state === "saving"}
          onPress={() => void handleSave()}
          size="compact"
          testID="memory-suggestion-save"
        />
        <AppButton
          accessibilityLabel="Hủy lưu sở thích"
          disabled={disabled || busy || isTerminal}
          fullWidth={false}
          label="Hủy"
          loading={state === "declining"}
          onPress={() => void handleCancel()}
          size="compact"
          testID="memory-suggestion-cancel"
          variant="outline"
        />
      </View>
    </View>
  );
}

/**
 * Post-answer inline memory save suggestion shown ONLY after the assistant reply completes (D-29 §8).
 * Separate from itinerary confirmation buttons; sensitive/conflicting saves open MemorySuggestionDialog.
 */
export function MemorySuggestionRow({
  suggestion,
  memoryApi,
  onNeedsDialog,
  onResolved,
  disabled = false
}: MemorySuggestionRowProps) {
  if (suggestion.status === "proposed") {
    if (!suggestion.proposals.length) return null;
    return (
      <>
        {suggestion.proposals.map((proposal) => (
          <ProposalSuggestionItem
            disabled={disabled}
            key={proposal.proposal_id}
            memoryApi={memoryApi}
            onNeedsDialog={onNeedsDialog}
            onResolved={onResolved}
            proposal={proposal}
          />
        ))}
      </>
    );
  }
  if (suggestion.status === "needs_clarification" && suggestion.message) {
    return (
      <View style={styles.card} testID="memory-suggestion-note">
        <Text accessibilityLiveRegion="polite" style={styles.statusText}>
          {suggestion.message}
        </Text>
      </View>
    );
  }
  if (suggestion.status === "unavailable") {
    return (
      <View style={styles.card} testID="memory-suggestion-note">
        <Text accessibilityLiveRegion="polite" style={styles.statusText}>
          Chưa thể đưa ra đề xuất lưu sở thích lúc này.
        </Text>
      </View>
    );
  }
  return null;
}
