import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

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

export function DaySelectorTabs({ availableDays, activeDayNumber, onSelectDay }: DaySelectorTabsProps) {
  return (
    <ScrollView
      accessibilityRole="tablist"
      contentContainerStyle={styles.container}
      horizontal
      showsHorizontalScrollIndicator={false}
      testID="day-selector-tabs"
    >
      {availableDays.map((day) => {
        const isActive = day.dayNumber === activeDayNumber;
        return (
          <Pressable
            accessibilityLabel={day.dateLabel}
            accessibilityRole="tab"
            accessibilityState={{ selected: isActive }}
            key={day.dayNumber}
            onPress={() => onSelectDay(day.dayNumber)}
            style={[styles.tab, isActive && styles.activeTab]}
          >
            <Text style={[styles.tabText, isActive && styles.activeTabText]}>{day.dateLabel}</Text>
            <View style={[styles.underline, isActive && styles.underlineActive]} />
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  activeTab: {
    backgroundColor: tokens.color.card
  },
  activeTabText: {
    color: tokens.color.ink,
    fontFamily: tokens.font.bold
  },
  container: {
    alignItems: "center",
    borderBottomColor: tokens.color.line,
    borderBottomWidth: 1,
    flexDirection: "row",
    gap: 8,
    paddingBottom: 2,
    paddingRight: 28,
    paddingTop: 4
  },
  tab: {
    alignItems: "center",
    borderRadius: tokens.radius.pill,
    justifyContent: "center",
    minHeight: 44,
    paddingHorizontal: 14,
    paddingTop: 8
  },
  tabText: {
    color: tokens.color.faint,
    fontFamily: tokens.font.semibold,
    fontSize: 13.5
  },
  underline: {
    backgroundColor: "transparent",
    borderRadius: 2,
    height: 2.5,
    marginTop: 6,
    width: "75%"
  },
  underlineActive: {
    backgroundColor: tokens.color.ink
  }
});
