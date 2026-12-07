import { useState } from "react";
import { Text, View } from "react-native";

import { asApiClientError } from "../../../api/client/errors";
import type { MemoryProposal } from "../../../api/client/memoryApi";
import { AppButton } from "../../../components/AppButton";
import { memoryTitle } from "../../profile/components/MemoryValueEditor";
import { styles } from "./PlanMemoryRow.styles";

const expiredCopy = "Đề xuất lưu sở thích đã hết hạn. Bạn có thể nêu lại sở thích để nhận đề xuất mới.";
const failedCopy = "Chưa lưu được lựa chọn. Bạn có thể thử lại.";

/** Proposals that cannot be saved with one tap: they need consent or a replacement choice. */
export function needsMemoryDialog(proposal: MemoryProposal) {
  return proposal.requires_sensitive_consent || proposal.sensitivity === "sensitive" || proposal.conflicting_memory_ids.length > 0;
}

/** Inline "save these preferences?" row shown under a chat plan proposal (UC-07, design 2026-12-07). */
export function PlanMemoryRow({ proposals, onSave, onDiscard, onNeedsDialog, disabled }: {
  proposals: MemoryProposal[];
  onSave: (proposal: MemoryProposal) => Promise<void>;
  onDiscard: (proposal: MemoryProposal) => Promise<void>;
  onNeedsDialog: (proposal: MemoryProposal) => void;
  disabled: boolean;
}) {
  const [pending, setPending] = useState<"save" | "discard" | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (!proposals.length) return null;
  if (done) return <View style={styles.row}><Text accessibilityLiveRegion="polite" style={styles.text}>{done}</Text></View>;

  const run = async (action: "save" | "discard") => {
    if (pending) return;
    setPending(action);
    setError(null);
    try {
      for (const proposal of proposals) {
        if (action === "discard") await onDiscard(proposal);
        else if (needsMemoryDialog(proposal)) onNeedsDialog(proposal);
        else await onSave(proposal);
      }
      setDone(action === "save" ? "Đã lưu sở thích." : "Đã bỏ qua.");
    } catch (caught) {
      const failure = asApiClientError(caught);
      if (failure.status === 404 || failure.kind === "conflict") setDone(expiredCopy);
      else setError(failedCopy);
    } finally {
      setPending(null);
    }
  };

  const items = proposals.map((proposal) => memoryTitle(proposal.value)).join(", ");
  return (
    <View style={styles.row} testID="plan-memory-row">
      <Text style={styles.text}>{`Lưu "${items}" cho các chuyến sau?`}</Text>
      {error ? <Text accessibilityRole="alert" style={styles.error}>{error}</Text> : null}
      <View style={styles.actions}>
        <AppButton label="Lưu" accessibilityLabel="Lưu" size="compact" fullWidth={false}
          disabled={disabled || pending !== null} loading={pending === "save"} onPress={() => void run("save")} />
        <AppButton label="Không" accessibilityLabel="Không" size="compact" variant="outline" fullWidth={false}
          disabled={disabled || pending !== null} loading={pending === "discard"} onPress={() => void run("discard")} />
      </View>
    </View>
  );
}
