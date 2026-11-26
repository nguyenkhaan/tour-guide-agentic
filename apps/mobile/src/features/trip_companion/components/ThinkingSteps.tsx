import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, Pressable, Text, useWindowDimensions, View } from "react-native";
import { Check, ChevronDown, ChevronUp } from "lucide-react-native";

import type { CompanionStep } from "../../../api/client/tourGuideApi";
import { tokens } from "../../../theme/tokens";
import { RECONNECTING_COPY, stageCopy, thinkingSummary } from "../stageCopy";
import { styles } from "./ThinkingSteps.styles";

const OPACITY = [1, 0.7, 0.5];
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
      Animated.timing(opacity, { toValue: 0.3, duration: 450, useNativeDriver: true }),
      Animated.timing(opacity, { toValue: 1, duration: 450, useNativeDriver: true })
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
        <Toggle color={tokens.color.mutedStrong} size={12} />
        <Text style={styles.text}>{summary}</Text>
      </Pressable>
      {expanded ? steps.map((step, index) => <View key={`${step.stage}-${index}`} style={styles.row} testID="thinking-step">
        <View style={styles.iconSlot}><Check color={tokens.color.mutedStrong} size={10} /></View>
        <Text numberOfLines={1} style={styles.text}>{stageCopy(step.stage, step.label, language)}</Text>
      </View>) : null}
    </View>;
  }

  const visible = steps.slice(-(width < NARROW_WIDTH ? 2 : 3));
  const lines = visible.map((step) => stageCopy(step.stage, step.label, language));
  if (reconnecting && lines.length) lines[lines.length - 1] = RECONNECTING_COPY[language];
  const current = lines[lines.length - 1] ?? "";

  return <View accessibilityLiveRegion="polite" accessibilityLabel={current} accessible style={styles.block} testID="thinking-steps">
    {lines.map((line, index) => {
      const fromBottom = lines.length - 1 - index;
      const isCurrent = fromBottom === 0;
      return <View key={`${visible[index].stage}-${visible[index].started_at}`} style={[styles.row, { opacity: OPACITY[fromBottom] ?? 0.5 }]} testID="thinking-step">
        <View style={styles.iconSlot}>{isCurrent ? <PulsingDot /> : <Check color={tokens.color.mutedStrong} size={10} />}</View>
        <Text numberOfLines={1} style={styles.text}>{line}</Text>
      </View>;
    })}
  </View>;
}
