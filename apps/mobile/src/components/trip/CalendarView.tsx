import { CalendarDays, ChevronLeft, ChevronRight, Search, X } from "lucide-react-native";
import { useEffect, useMemo, useState } from "react";
import { Modal, Pressable, ScrollView, Text, TextInput, useWindowDimensions, View } from "react-native";

import { tokens } from "../../theme/tokens";
import { styles } from "./CalendarView.styles";

type CalendarViewProps = {
  label: string;
  value: string;
  onSelect: (value: string) => void;
  /** Days before this date are shown disabled and cannot be picked. */
  minDate?: Date;
};

const weekdayLabels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const monthFormatter = new Intl.DateTimeFormat("vi-VN", { month: "long", year: "numeric" });

export function CalendarView({ label, value, onSelect, minDate }: CalendarViewProps) {
  const { width, height } = useWindowDimensions();
  const isTablet = width >= 600;
  const selected = parseDate(value);
  const [visible, setVisible] = useState(false);
  const [displayedMonth, setDisplayedMonth] = useState(() => selected ?? new Date());
  const [monthInput, setMonthInput] = useState(String(displayedMonth.getMonth() + 1));
  const [yearInput, setYearInput] = useState(String(displayedMonth.getFullYear()));
  const [jumpError, setJumpError] = useState<string | null>(null);
  const days = useMemo(() => calendarDays(displayedMonth), [displayedMonth]);
  const minDay = minDate ? startOfDay(minDate) : null;
  const atMinMonth = Boolean(minDay && displayedMonth.getFullYear() * 12 + displayedMonth.getMonth() <= minDay.getFullYear() * 12 + minDay.getMonth());

  useEffect(() => {
    setMonthInput(String(displayedMonth.getMonth() + 1));
    setYearInput(String(displayedMonth.getFullYear()));
  }, [displayedMonth]);

  const open = () => {
    setDisplayedMonth(selected && (!minDay || selected >= minDay) ? selected : (minDay ?? new Date()));
    setVisible(true);
  };
  const jumpToMonth = () => {
    const month = Number(monthInput);
    const year = Number(yearInput);
    if (!Number.isInteger(month) || month < 1 || month > 12 || !Number.isInteger(year) || year < 1900 || year > 2100) {
      setJumpError("Nhập tháng từ 1–12 và năm từ 1900–2100.");
      return;
    }
    if (minDay && year * 12 + month - 1 < minDay.getFullYear() * 12 + minDay.getMonth()) {
      setJumpError("Không thể chọn tháng đã qua.");
      return;
    }
    setJumpError(null);
    setDisplayedMonth(new Date(year, month - 1, 1));
  };
  const choose = (date: Date) => {
    onSelect(formatDate(date));
    setVisible(false);
  };

  return (
    <>
      <Pressable accessibilityLabel={`Mở lịch ${label}`} accessibilityRole="button" onPress={open} style={styles.trigger}>
        <CalendarDays color={tokens.color.primary} size={21} strokeWidth={2} />
      </Pressable>
      <Modal animationType={isTablet ? "fade" : "slide"} onRequestClose={() => setVisible(false)} transparent visible={visible}>
        <Pressable accessibilityLabel="Đóng lịch khi bấm bên ngoài" onPress={() => setVisible(false)} style={[styles.overlay, isTablet && styles.overlayTablet]}>
          <Pressable
            accessibilityLabel={`Chọn ${label}`}
            accessibilityViewIsModal
            onPress={(event) => event.stopPropagation()}
            style={[styles.sheet, isTablet && styles.modalCardTablet, isTablet && { maxHeight: Math.round(height * 0.85) }]}
            testID="calendar-modal-card"
          >
            <ScrollView bounces={false} showsVerticalScrollIndicator={false}>
              <View style={styles.sheetHeader}>
                <Text style={styles.sheetTitle}>Chọn {label.toLocaleLowerCase("vi")}</Text>
                <Pressable accessibilityLabel="Đóng lịch" accessibilityRole="button" onPress={() => setVisible(false)} style={styles.closeButton}><X color={tokens.color.text} size={22} /></Pressable>
              </View>
              <View style={styles.monthControls}>
                <MonthButton direction="previous" disabled={atMinMonth} onPress={() => setDisplayedMonth((month) => addMonths(month, -1))} />
                <Text style={styles.monthLabel}>{capitalizeMonth(monthFormatter.format(displayedMonth))}</Text>
                <MonthButton direction="next" onPress={() => setDisplayedMonth((month) => addMonths(month, 1))} />
              </View>
              <View style={styles.jumpControls}>
                <View style={styles.jumpField}><Text style={styles.jumpLabel}>Tháng</Text><TextInput accessibilityLabel="Nhập tháng" keyboardType="number-pad" maxLength={2} onChangeText={setMonthInput} style={styles.jumpInput} value={monthInput} /></View>
                <View style={styles.jumpField}><Text style={styles.jumpLabel}>Năm</Text><TextInput accessibilityLabel="Nhập năm" keyboardType="number-pad" maxLength={4} onChangeText={setYearInput} style={styles.jumpInput} value={yearInput} /></View>
                <Pressable accessibilityLabel="Xem lịch theo tháng năm" accessibilityRole="button" onPress={jumpToMonth} style={styles.jumpButton}><Search color={tokens.color.white} size={18} /><Text style={styles.jumpButtonLabel}>Xem lịch</Text></Pressable>
              </View>
              {jumpError ? <Text accessibilityRole="alert" style={styles.jumpError}>{jumpError}</Text> : null}
              <View style={styles.grid}>{weekdayLabels.map((day) => <Text key={day} style={styles.weekday}>{day}</Text>)}{days.map((date, index) => <DayButton date={date} disabled={Boolean(date && minDay && date < minDay)} key={`${date?.toISOString() ?? "blank"}-${index}`} onSelect={choose} selected={sameDay(date, selected)} />)}</View>
            </ScrollView>
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

function MonthButton({ direction, disabled = false, onPress }: { direction: "previous" | "next"; disabled?: boolean; onPress: () => void }) {
  const Icon = direction === "previous" ? ChevronLeft : ChevronRight;
  return <Pressable accessibilityLabel={direction === "previous" ? "Tháng trước" : "Tháng sau"} accessibilityRole="button" accessibilityState={{ disabled }} disabled={disabled} onPress={onPress} style={[styles.monthButton, disabled && styles.monthButtonDisabled]}><Icon color={disabled ? tokens.color.faint : tokens.color.primary} size={22} /></Pressable>;
}

function DayButton({ date, disabled, selected, onSelect }: { date: Date | null; disabled: boolean; selected: boolean; onSelect: (date: Date) => void }) {
  if (!date) return <View style={styles.day} />;
  return <Pressable accessibilityLabel={formatDate(date)} accessibilityRole="button" accessibilityState={{ disabled, selected }} disabled={disabled} onPress={() => onSelect(date)} style={[styles.day, selected && styles.daySelected]}><Text style={[styles.dayLabel, selected && styles.dayLabelSelected, disabled && styles.dayLabelDisabled]}>{date.getDate()}</Text></Pressable>;
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

function parseDate(value: string): Date | null {
  const [day, month, year] = value.split("/").map(Number);
  if (!day || !month || !year) return null;
  const parsed = new Date(year, month - 1, day);
  return parsed.getFullYear() === year && parsed.getMonth() === month - 1 && parsed.getDate() === day ? parsed : null;
}

function formatDate(date: Date): string {
  return `${String(date.getDate()).padStart(2, "0")}/${String(date.getMonth() + 1).padStart(2, "0")}/${date.getFullYear()}`;
}

function calendarDays(month: Date): Array<Date | null> {
  const year = month.getFullYear();
  const monthIndex = month.getMonth();
  const firstWeekday = (new Date(year, monthIndex, 1).getDay() + 6) % 7;
  const length = new Date(year, monthIndex + 1, 0).getDate();
  const dates = [...Array<Date | null>(firstWeekday).fill(null), ...Array.from({ length }, (_, index) => new Date(year, monthIndex, index + 1))];
  return [...dates, ...Array<Date | null>(42 - dates.length).fill(null)];
}

function addMonths(month: Date, amount: number): Date {
  return new Date(month.getFullYear(), month.getMonth() + amount, 1);
}

function sameDay(left: Date | null, right: Date | null): boolean {
  return Boolean(left && right && left.getFullYear() === right.getFullYear() && left.getMonth() === right.getMonth() && left.getDate() === right.getDate());
}

function capitalizeMonth(value: string): string {
  return `${value.charAt(0).toLocaleUpperCase("vi")}${value.slice(1)}`;
}
