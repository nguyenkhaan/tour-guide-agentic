import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Pressable, Text, useWindowDimensions, View } from "react-native";
import { Check, ChevronDown, ChevronUp } from "lucide-react-native";

import type { CompanionStep } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { RECONNECTING_COPY, stageCopy, thinkingSummary } from "../stageCopy";
import { styles } from "./ThinkingSteps.styles";
import { USE_NATIVE_DRIVER } from "../../../theme/motion";

const NARROW_WIDTH = 360;

function PulsingDot() {
  const opacity = useRef(new Animated.Value(1)).current;
  const [reduceMotion, setReduceMotion] = useState(true);

  useEffect(() => {
    let alive = true;
    void AccessibilityInfo.isReduceMotionEnabled()
      .then((enabled) => { if (alive) setReduceMotion(enabled); })
      .catch(() => undefined);
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (reduceMotion) return;
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(opacity, { toValue: 0.3, duration: 450, useNativeDriver: USE_NATIVE_DRIVER }),
      Animated.timing(opacity, { toValue: 1, duration: 450, useNativeDriver: USE_NATIVE_DRIVER })
    ]));
    loop.start();
    return () => loop.stop();
  }, [opacity, reduceMotion]);

  return <Animated.View style={[styles.dot, { opacity }]} />;
}

/**
 * Agent progress (D-27): at most 3 small muted lines (2 under 360px) while running;
 * a one-line "thought for n s" toggle afterwards.
 */
export function ThinkingSteps({ steps, running, durationMs, language, reconnecting = false }: {
  steps: CompanionStep[];
  running: boolean;
  durationMs?: number;
  language: "vi" | "en";
  reconnecting?: boolean;
}) {
  const { width } = useWindowDimensions();
  const [expanded, setExpanded] = useState(false);

  if (!running) {
    if (!steps.length) return null;
    const summary = thinkingSummary(durationMs, language);
    const Toggle = expanded ? ChevronUp : ChevronDown;
    return <View style={styles.expanded}>
      <Pressable accessibilityRole="button" accessibilityLabel={summary} accessibilityState={{ expanded }}
        hitSlop={8} onPress={() => setExpanded((value) => !value)} style={styles.summary}>
        <Toggle color={tokens.color.muted} size={12} />
        <Text style={styles.text}>{summary}</Text>
      </Pressable>
      {expanded ? steps.map((step, index) => <View key={`${step.stage}-${index}`} style={styles.row} testID="thinking-step">
        <View style={styles.iconSlot}><Check color={tokens.color.muted} size={10} /></View>
        <Text numberOfLines={1} style={styles.text}>{stageCopy(step.stage, step.label, language)}</Text>
      </View>) : null}
    </View>;
  }

  const visible = steps.slice(-(width < NARROW_WIDTH ? 2 : 3));
  const lines = visible.map((step) => stageCopy(step.stage, step.label, language));
  if (reconnecting && lines.length) lines[lines.length - 1] = RECONNECTING_COPY[language];
  const current = lines[lines.length - 1] ?? "";

  // 22-tro-ly-chuyen-di: an AI bubble with `✓ done` green badges and a lime `… current` badge.
  return <View accessibilityLiveRegion="polite" accessibilityLabel={current} accessible style={styles.block} testID="thinking-steps">
    <View style={styles.badges}>
      {lines.map((line, index) => {
        const isCurrent = index === lines.length - 1;
        return <View key={`${visible[index].stage}-${visible[index].started_at}`} style={[styles.badge, isCurrent ? styles.badgeCurrent : styles.badgeDone]} testID="thinking-step">
          {isCurrent ? <PulsingDot /> : <Text style={styles.badgeDoneText}>✓</Text>}
          <Text numberOfLines={1} style={[styles.badgeText, isCurrent ? styles.badgeCurrentText : styles.badgeDoneText]}>{line}</Text>
        </View>;
      })}
    </View>
  </View>;
}
