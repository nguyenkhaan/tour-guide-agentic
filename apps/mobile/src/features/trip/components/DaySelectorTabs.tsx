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
    gap: 8,
    paddingVertical: 6,
    paddingRight: 20
  },
  tab: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: "#F2F4FC",
    borderWidth: 1,
    borderColor: "#D1D3DB"
  },
  activeTab: {
    backgroundColor: tokens.color.primary,
    borderColor: tokens.color.primary
  },
  tabText: {
    fontSize: 14,
    fontWeight: "600",
    color: "#373B51"
  },
  activeTabText: {
    color: "#FFFFFF"
  }
});
