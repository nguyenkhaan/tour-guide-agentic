import { Pressable, ScrollView, StyleSheet, Text } from "react-native";
import { tokens } from "../../../theme/tokens";

interface DayItem {
  dayNumber: number;
  dateLabel: string;
}

interface DaySelectorTabsProps {
  availableDays: DayItem[];
  activeDayNumber: number;
  onSelectDay: (dayNumber: number) => void;
}

export function DaySelectorTabs({
  availableDays,
  activeDayNumber,
  onSelectDay
}: DaySelectorTabsProps) {
  return (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      accessibilityRole="tablist"
      testID="day-selector-tabs"
      contentContainerStyle={styles.container}
    >
      {availableDays.map((day) => {
        const isActive = day.dayNumber === activeDayNumber;
        return (
          <Pressable
            key={day.dayNumber}
            accessibilityRole="tab"
            accessibilityState={{ selected: isActive }}
            accessibilityLabel={day.dateLabel}
            onPress={() => onSelectDay(day.dayNumber)}
            style={[styles.tab, isActive && styles.activeTab]}
          >
            <Text style={[styles.tabText, isActive && styles.activeTabText]}>
              {day.dateLabel}
            </Text>
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    paddingVertical: 4,
    paddingRight: 28
  },
  tab: {
    minHeight: 44,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 999,
    backgroundColor: tokens.color.primarySoft,
    borderWidth: 1,
    borderColor: tokens.color.borderStrong,
    justifyContent: "center",
    alignItems: "center"
  },
  activeTab: {
    backgroundColor: tokens.color.primary,
    borderColor: tokens.color.primary,
    shadowColor: tokens.color.primary,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.22,
    shadowRadius: 4,
    elevation: 2
  },
  tabText: {
    fontSize: 13,
    fontWeight: "600",
    color: tokens.color.textTertiary
  },
  activeTabText: {
    color: tokens.color.white,
    fontWeight: "700"
  }
});
