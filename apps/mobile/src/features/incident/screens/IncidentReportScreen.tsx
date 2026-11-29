import { ArrowRight, CalendarClock, Check, CircleCheck, Clock, Lock, MapPin, Route, Ticket, TriangleAlert, Wallet } from "lucide-react-native";
import { useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";

import { AppButton } from "../../../components/AppButton";
import { AppScreen } from "../../../components/AppScreen";
import { DemoBanner } from "../../../components/DemoBanner";
import { IconBadge } from "../../../components/IconBadge";
import { ScreenHeader } from "../../../components/ScreenHeader";
import { SectionHeader } from "../../../components/SectionHeader";
import { StepProgressBar } from "../../../components/StepProgressBar";
import type { RootStackParamList } from "../../../navigation/types";
import { featureIcons } from "../../../theme/icons";
import { tokens } from "../../../theme/tokens";
import { DEMO_INCIDENT_TYPES, demoImpact, demoOptions, type DemoOption } from "../incident.demo";
import { styles } from "./IncidentReportScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "IncidentReport">;
type Step = 1 | 2 | 3 | 4 | 5;
const stepTitles: Record<Step, string> = { 1: "Bạn gặp vấn đề gì?", 2: "Phần lịch bị ảnh hưởng", 3: "Chọn phương án", 4: "Xác nhận thay đổi", 5: "Hoàn tất" };

export function IncidentReportScreen({ navigation, route }: Props) {
  const destinationId = route.params?.destinationId;
  const [step, setStep] = useState<Step>(1);
  const [type, setType] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [optionId, setOptionId] = useState<string | null>(null);
  const [declined, setDeclined] = useState(false);
  const impact = demoImpact(destinationId);
  const options = demoOptions(destinationId);
  const option = options.find((item) => item.id === optionId) ?? null;

  const back = () => { if (step > 1 && step < 5) setStep((step - 1) as Step); else navigation.goBack(); };

  return <AppScreen>
    <ScreenHeader backLabel={step > 1 && step < 5 ? "Bước trước" : "Quay lại lịch trình"} onBack={back} subtitle={step < 5 ? `Bước ${step}/4` : undefined} title="Báo sự cố" />
    <View style={styles.container} testID="incident-report-screen">
      <DemoBanner />
      {step < 5 ? <StepProgressBar currentStep={step} totalSteps={4} /> : null}
      <SectionHeader Icon={featureIcons.incident} title={stepTitles[step]} />

      {step === 1 ? <>
        <View style={styles.grid}>
          {DEMO_INCIDENT_TYPES.map((item) => {
            const active = type === item.id;
            return <Pressable accessibilityLabel={item.label} accessibilityRole="radio" accessibilityState={{ checked: active }} key={item.id} onPress={() => setType(item.id)} style={[styles.typeTile, active && styles.typeTileActive]} testID={`incident-type-${item.id}`}>
              <IconBadge Icon={item.Icon} tone={active ? "primary" : "neutral"} />
              <Text style={styles.typeLabel}>{item.label}</Text>
              <Text style={styles.typeCaption}>{item.caption}</Text>
              {active ? <View style={styles.check}><Check color={tokens.color.white} size={12} /></View> : null}
            </Pressable>;
          })}
        </View>
        <TextInput accessibilityLabel="Ghi chú thêm" multiline onChangeText={setNote} placeholder="Ghi chú thêm (không bắt buộc)" placeholderTextColor={tokens.color.muted} style={styles.note} value={note} />
        <AppButton disabled={!type} icon={ArrowRight} label="Xem phần bị ảnh hưởng" onPress={() => setStep(2)} testID="incident-next-impact" />
      </> : null}

      {step === 2 ? <>
        <View style={styles.card}>
          <View style={styles.cardHead}><CalendarClock color={tokens.color.primary} size={18} /><Text style={styles.cardTitle}>{impact.day}</Text></View>
          {impact.slots.map((slot) => {
            const Icon = slot.state === "done" ? Lock : slot.state === "affected" ? TriangleAlert : CircleCheck;
            const color = slot.state === "done" ? tokens.color.muted : slot.state === "affected" ? tokens.color.warningText : tokens.color.success;
            return <View key={slot.place} style={styles.slotRow}>
              <Text style={styles.slotTime}>{slot.time}</Text>
              <Icon color={color} size={16} />
              <View style={styles.slotCopy}><Text style={styles.slotPlace}>{slot.place}</Text>{slot.note ? <Text style={[styles.slotNote, { color }]}>{slot.note}</Text> : null}</View>
            </View>;
          })}
        </View>
        <InfoRow Icon={Lock} text="Điểm đã tham quan và đặt chỗ đã xác nhận được giữ nguyên." />
        <AppButton icon={ArrowRight} label="Xem phương án điều chỉnh" onPress={() => setStep(3)} testID="incident-next-options" />
      </> : null}

      {step === 3 ? <>
        {options.map((item, index) => <OptionCard active={optionId === item.id} index={index} key={item.id} onPress={() => setOptionId(item.id)} option={item} />)}
        <AppButton disabled={!optionId} icon={ArrowRight} label="Tiếp tục" onPress={() => setStep(4)} testID="incident-next-confirm" />
      </> : null}

      {step === 4 && option ? <>
        <OptionCard active index={options.indexOf(option)} option={option} />
        <InfoRow Icon={TriangleAlert} text="Lịch trình chỉ thay đổi khi bạn xác nhận." />
        <AppButton icon={Check} label="Xác nhận phương án" onPress={() => { setDeclined(false); setStep(5); }} testID="incident-confirm" />
        <AppButton label="Giữ nguyên lịch trình" onPress={() => { setDeclined(true); setStep(5); }} variant="outline" />
      </> : null}

      {step === 5 ? <View style={styles.done} testID="incident-done">
        <IconBadge Icon={CircleCheck} size="lg" tone="success" />
        <Text style={styles.doneTitle}>{declined ? "Đã giữ nguyên lịch trình" : "Đã ghi nhận lựa chọn"}</Text>
        <Text style={styles.doneText}>Đây là bản demo: lịch trình trên máy chủ chưa bị thay đổi.</Text>
        <AppButton label="Quay lại lịch trình" onPress={() => navigation.goBack()} variant="soft" />
      </View> : null}
    </View>
  </AppScreen>;
}

function InfoRow({ Icon, text }: { Icon: typeof Lock; text: string }) {
  return <View style={styles.info}><Icon color={tokens.color.info} size={16} /><Text style={styles.infoText}>{text}</Text></View>;
}

function OptionCard({ option, index, active, onPress }: { option: DemoOption; index: number; active: boolean; onPress?: () => void }) {
  const rows = [
    { Icon: MapPin, label: "Địa điểm", value: option.replacement },
    { Icon: Clock, label: "Giờ mới", value: option.newTime },
    { Icon: Route, label: "Di chuyển", value: option.travel },
    { Icon: Wallet, label: "Chi phí", value: option.cost },
    { Icon: Ticket, label: "Đặt chỗ", value: option.booking }
  ];
  return <Pressable accessibilityRole="radio" accessibilityState={{ checked: active, disabled: !onPress }} disabled={!onPress} onPress={onPress} style={[styles.option, active && styles.optionActive]} testID={`incident-option-${option.id}`}>
    <View style={styles.cardHead}><View style={[styles.optionIndex, active && styles.optionIndexActive]}><Text style={[styles.optionIndexText, active && styles.optionIndexTextActive]}>{index + 1}</Text></View><Text style={styles.cardTitle}>{option.title}</Text></View>
    {rows.map((row) => <View key={row.label} style={styles.factRow}><row.Icon color={tokens.color.muted} size={15} /><Text style={styles.factLabel}>{row.label}</Text><Text style={[styles.factValue, row.value === "Chưa xác minh" && styles.unverified]}>{row.value}</Text></View>)}
    {option.warning ? <View style={styles.factRow}><TriangleAlert color={tokens.color.warningText} size={15} /><Text style={styles.warning}>{option.warning}</Text></View> : null}
  </Pressable>;
}
