import type { LucideIcon } from "lucide-react-native";
import { Modal, Text, View } from "react-native";

import { AppButton } from "../../../components/AppButton";
import { IconBadge, type IconTone } from "../../../components/IconBadge";
import { styles } from "./ConfirmDialog.styles";

type ConfirmDialogProps = {
  visible: boolean;
  Icon: LucideIcon;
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

/** Centered confirmation card used before destructive or consent-bound actions. */
export function ConfirmDialog({ visible, Icon, tone = "primary", title, message, confirmLabel, confirmVariant = "primary", cancelLabel, onConfirm, onCancel, testID }: ConfirmDialogProps) {
  return (
    <Modal animationType="fade" onRequestClose={onCancel} transparent visible={visible}>
      <View style={styles.backdrop}>
        <View accessibilityViewIsModal style={styles.card} testID={testID}>
          <IconBadge Icon={Icon} size="lg" tone={tone} />
          <Text accessibilityRole="header" style={styles.title}>{title}</Text>
          <Text style={styles.message}>{message}</Text>
          <View style={styles.actions}>
            {cancelLabel ? <AppButton fullWidth={false} label={cancelLabel} onPress={onCancel} style={styles.action} variant="outline" /> : null}
            <AppButton fullWidth={false} label={confirmLabel} onPress={onConfirm} style={styles.action} variant={confirmVariant} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
