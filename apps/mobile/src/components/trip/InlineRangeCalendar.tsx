import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { tokens } from "../../theme/tokens";

const WEEKDAYS_HEADER = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
const WEEKDAYS_SHORT = ["CN", "Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7"];

function parseDmy(raw: string): Date | null {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(raw.trim());
  if (!m) return null;
  const d = new Date(Number(m[3]), Number(m[2]) - 1, Number(m[1]));
  if (
    Number.isNaN(d.getTime()) ||
    d.getFullYear() !== Number(m[3]) ||
    d.getMonth() !== Number(m[2]) - 1 ||
    d.getDate() !== Number(m[1])
  ) {
    return null;
  }
  return d;
}

function formatDmy(date: Date): string {
  const dd = String(date.getDate()).padStart(2, "0");
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  return `${dd}/${mm}/${date.getFullYear()}`;
}

function formatShortVi(raw: string): string | null {
  const d = parseDmy(raw);
  if (!d) return null;
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  return `${WEEKDAYS_SHORT[d.getDay()]}, ${dd}/${mm}`;
}

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

interface InlineRangeCalendarProps {
  startDate: string;
  endDate: string;
  minDate: Date;
  startDateError?: string;
  endDateError?: string;
  onChangeStartDate: (value: string) => void;
  onChangeEndDate: (value: string) => void;
}

export function InlineRangeCalendar({
  startDate,
  endDate,
  minDate,
  startDateError,
  endDateError,
  onChangeStartDate,
  onChangeEndDate
}: InlineRangeCalendarProps) {
  const parsedStart = useMemo(() => parseDmy(startDate), [startDate]);
  const parsedEnd = useMemo(() => parseDmy(endDate), [endDate]);
  const initialRef = parsedStart ?? minDate;
  const [viewYear, setViewYear] = useState(initialRef.getFullYear());
  const [viewMonth, setViewMonth] = useState(initialRef.getMonth());
  const [pickingEnd, setPickingEnd] = useState(false);

  const minTs = startOfDay(minDate);
  const startTs = parsedStart ? startOfDay(parsedStart) : null;
  const endTs = parsedEnd ? startOfDay(parsedEnd) : null;

  const cells = useMemo(() => {
    const first = new Date(viewYear, viewMonth, 1);
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
    // Monday-first offset (0 = Mon ... 6 = Sun)
    const leadingBlanks = (first.getDay() + 6) % 7;
    const list: Array<Date | null> = [];
    for (let i = 0; i < leadingBlanks; i += 1) list.push(null);
    for (let day = 1; day <= daysInMonth; day += 1) {
      list.push(new Date(viewYear, viewMonth, day));
    }
    while (list.length % 7 !== 0) list.push(null);
    return list;
  }, [viewMonth, viewYear]);

  const handleSelectDay = (date: Date) => {
    const ts = startOfDay(date);
    if (ts < minTs) return;
    const formatted = formatDmy(date);
    if (pickingEnd && startTs !== null && ts >= startTs) {
      const diffDays = Math.round((ts - startTs) / 86_400_000) + 1;
      if (diffDays <= 5) {
        onChangeEndDate(formatted);
        setPickingEnd(false);
        return;
      }
    }
    onChangeStartDate(formatted);
    onChangeEndDate(formatted);
    setPickingEnd(true);
  };

  const shiftMonth = (delta: number) => {
    const next = new Date(viewYear, viewMonth + delta, 1);
    setViewYear(next.getFullYear());
    setViewMonth(next.getMonth());
  };

  const startShort = formatShortVi(startDate);
  const endShort = formatShortVi(endDate);

  return (
    <View style={styles.root}>
      {/* `.range` box matching 03-plan.html PLAN-03 */}
      <View style={styles.rangeBox}>
        <View style={styles.rangeCol}>
          <Text style={styles.rangeOverline}>KHỞI HÀNH</Text>
          <TextInput
            accessibilityLabel="Ngày khởi hành"
            keyboardType="numbers-and-punctuation"
            maxLength={10}
            onChangeText={onChangeStartDate}
            placeholder="DD/MM/YYYY"
            placeholderTextColor={tokens.color.slateFaint}
            style={styles.rangeInput}
            value={startDate}
          />
          {startShort ? <Text style={styles.rangeSub}>{startShort}</Text> : null}
        </View>

        <View style={styles.rangeArrow}>
          <MaterialIcons color={tokens.color.lagoon} name="arrow-forward" size={20} />
        </View>

        <View style={[styles.rangeCol, styles.rangeColRight]}>
          <Text style={[styles.rangeOverline, styles.textRight]}>KẾT THÚC</Text>
          <TextInput
            accessibilityLabel="Ngày kết thúc"
            keyboardType="numbers-and-punctuation"
            maxLength={10}
            onChangeText={onChangeEndDate}
            placeholder="DD/MM/YYYY"
            placeholderTextColor={tokens.color.slateFaint}
            style={[styles.rangeInput, styles.textRight]}
            value={endDate}
          />
          {endShort ? <Text style={[styles.rangeSub, styles.textRight]}>{endShort}</Text> : null}
        </View>
      </View>

      {/* Month header */}
      <View style={styles.monthRow}>
        <Pressable
          accessibilityLabel="Tháng trước"
          accessibilityRole="button"
          onPress={() => shiftMonth(-1)}
          style={styles.monthBtn}
        >
          <MaterialIcons color={tokens.color.inkSoft} name="chevron-left" size={20} />
        </Pressable>
        <Text style={styles.monthLabel}>{`Tháng ${viewMonth + 1}, ${viewYear}`}</Text>
        <Pressable
          accessibilityLabel="Tháng sau"
          accessibilityRole="button"
          onPress={() => shiftMonth(1)}
          style={styles.monthBtn}
        >
          <MaterialIcons color={tokens.color.inkSoft} name="chevron-right" size={20} />
        </Pressable>
      </View>

      {/* `.cal` 7-column range calendar grid */}
      <View style={styles.weekRow}>
        {WEEKDAYS_HEADER.map((h) => (
          <View key={h} style={styles.cellWrap}>
            <Text style={styles.weekHeader}>{h}</Text>
          </View>
        ))}
      </View>

      <View style={styles.grid}>
        {cells.map((date, idx) => {
          if (!date) {
            return <View key={`blank-${idx}`} style={styles.cellWrap} />;
          }
          const ts = startOfDay(date);
          const isPast = ts < minTs;
          const isStart = startTs !== null && ts === startTs;
          const isEnd = endTs !== null && ts === endTs;
          const isEdge = isStart || isEnd;
          const isBetween =
            startTs !== null && endTs !== null && ts > startTs && ts < endTs;
          const isWithin5DayHint =
            pickingEnd &&
            startTs !== null &&
            ts > startTs &&
            ts <= startTs + 4 * 86_400_000;
          return (
            <View key={formatDmy(date)} style={styles.cellWrap}>
              <Pressable
                accessibilityLabel={formatDmy(date)}
                accessibilityRole="button"
                accessibilityState={{ disabled: isPast, selected: isEdge }}
                disabled={isPast}
                onPress={() => handleSelectDay(date)}
                style={[
                  styles.dayCell,
                  isWithin5DayHint && styles.dayCellHint,
                  isBetween && styles.dayCellIn,
                  isEdge && styles.dayCellEdge
                ]}
              >
                <Text
                  style={[
                    styles.dayText,
                    isPast && styles.dayTextMute,
                    isWithin5DayHint && styles.dayTextHint,
                    isBetween && styles.dayTextIn,
                    isEdge && styles.dayTextEdge
                  ]}
                >
                  {date.getDate()}
                </Text>
              </Pressable>
            </View>
          );
        })}
      </View>

      {startDateError ? (
        <Text accessibilityRole="alert" style={styles.errorText}>{startDateError}</Text>
      ) : null}
      {endDateError ? (
        <Text accessibilityRole="alert" style={styles.errorText}>{endDateError}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { gap: 10 },
  rangeBox: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderRadius: tokens.radius.lg,
    flexDirection: "row",
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 12
  },
  rangeCol: { flex: 1, gap: 2, minWidth: 0 },
  rangeColRight: { alignItems: "flex-end" },
  rangeOverline: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 10.5,
    letterSpacing: 0.7
  },
  rangeInput: {
    color: tokens.color.ink,
    fontFamily: tokens.font.extrabold,
    fontSize: 16,
    minHeight: 24,
    padding: 0,
    width: "100%"
  },
  rangeSub: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.semibold,
    fontSize: 12
  },
  rangeArrow: {
    alignItems: "center",
    justifyContent: "center",
    paddingHorizontal: 4
  },
  textRight: { textAlign: "right" },
  monthRow: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    marginTop: 2
  },
  monthBtn: {
    alignItems: "center",
    backgroundColor: tokens.color.skyGround,
    borderRadius: 16,
    height: 32,
    justifyContent: "center",
    width: 32
  },
  monthLabel: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.bold,
    fontSize: 14
  },
  weekRow: {
    flexDirection: "row"
  },
  grid: {
    flexDirection: "row",
    flexWrap: "wrap",
    rowGap: 4
  },
  cellWrap: {
    alignItems: "center",
    justifyContent: "center",
    width: "14.2857%"
  },
  weekHeader: {
    color: tokens.color.slateMuted,
    fontFamily: tokens.font.bold,
    fontSize: 11,
    paddingVertical: 4
  },
  dayCell: {
    alignItems: "center",
    height: 36,
    justifyContent: "center",
    width: "100%"
  },
  dayCellIn: {
    backgroundColor: tokens.color.lagoonWash
  },
  dayCellHint: {
    backgroundColor: "rgba(37, 99, 235, 0.10)",
    borderRadius: 10
  },
  dayCellEdge: {
    backgroundColor: tokens.color.lagoonInk,
    borderRadius: 12,
    width: 36
  },
  dayText: {
    color: tokens.color.inkSoft,
    fontFamily: tokens.font.semibold,
    fontSize: 13
  },
  dayTextMute: {
    color: tokens.color.slateFaint,
    textDecorationLine: "line-through"
  },
  dayTextHint: {
    color: tokens.color.roamBlueDeep,
    fontFamily: tokens.font.bold
  },
  dayTextIn: {
    color: tokens.color.lagoonInk,
    fontFamily: tokens.font.bold
  },
  dayTextEdge: {
    color: tokens.color.white,
    fontFamily: tokens.font.extrabold
  },
  errorText: {
    color: tokens.color.alertRed,
    fontFamily: tokens.font.semibold,
    fontSize: 12.5,
    lineHeight: 18
  }
});
