import type { AppIcon } from "../../../theme/icons";
import { Modal, Text, View } from "react-native";

import { AppButton } from "../../../components/AppButton";
import { IconBadge, type IconTone } from "../../../components/IconBadge";
import { styles } from "./ConfirmDialog.styles";

type ConfirmDialogProps = {
  visible: boolean;
  Icon: AppIcon;
  tone?: IconTone;
  title: string;
  message: string;
  confirmLabel: string;
  confirmVariant?: "primary" | "danger";
  cancelLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
  testID?: string;
};

/** Centered `.dialog` card (08-profile.html PRO-04) used before destructive or consent-bound actions. */
export function ConfirmDialog({ visible, Icon, tone = "primary", title, message, confirmLabel, confirmVariant = "primary", cancelLabel, onConfirm, onCancel, testID }: ConfirmDialogProps) {
  return (
    <Modal animationType="fade" onRequestClose={onCancel} transparent visible={visible}>
      <View style={styles.backdrop}>
        <View accessibilityViewIsModal style={styles.card} testID={testID}>
          <IconBadge Icon={Icon} size="lg" tone={tone} />
          <Text accessibilityRole="header" style={styles.title}>{title}</Text>
          <Text style={styles.message}>{message}</Text>
          {/* `.dialog`: primary/destructive action first, cancel underneath */}
          <View style={styles.actions}>
            <AppButton label={confirmLabel} onPress={onConfirm} variant={confirmVariant} />
            {cancelLabel ? <AppButton label={cancelLabel} onPress={onCancel} variant="outline" /> : null}
          </View>
        </View>
      </View>
    </Modal>
  );
}
