import { useEffect, useRef, type ReactNode } from "react";
import { AccessibilityInfo, Animated, View, type DimensionValue, type StyleProp, type ViewStyle } from "react-native";

import { useUiLanguage } from "../config/uiLanguage";
import { styles } from "./Skeleton.styles";
import { USE_NATIVE_DRIVER } from "../theme/motion";

type SkeletonGroupProps = {
  /** Screen-reader text for the whole placeholder (e.g. "Đang tải hội thoại…"). */
  label?: string;
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  testID?: string;
};

/**
 * Placeholder region shown while one block of data loads; the rest of the screen stays visible.
 * One pulse animation per group (not per block), disabled when the OS asks to reduce motion.
 */
export function SkeletonGroup({ label, children, style, testID }: SkeletonGroupProps) {
  const { language } = useUiLanguage();
  const opacity = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    let loop: Animated.CompositeAnimation | null = null;
    let cancelled = false;
    void AccessibilityInfo.isReduceMotionEnabled().catch(() => false).then((reduced) => {
      if (cancelled || reduced) return;
      loop = Animated.loop(Animated.sequence([
        Animated.timing(opacity, { duration: 700, toValue: 0.45, useNativeDriver: USE_NATIVE_DRIVER }),
        Animated.timing(opacity, { duration: 700, toValue: 1, useNativeDriver: USE_NATIVE_DRIVER })
      ]));
      loop.start();
    });
    return () => { cancelled = true; loop?.stop(); };
  }, [opacity]);
  return (
    <Animated.View
      accessibilityLabel={label ?? (language === "en" ? "Loading…" : "Đang tải…")}
      accessibilityLiveRegion="polite"
      accessibilityRole="progressbar"
      accessible
      style={[styles.group, style, { opacity }]}
      testID={testID ?? "skeleton"}
    >
      {children}
    </Animated.View>
  );
}

/** A grey block (`.sk` in the kit). */
export function SkeletonBlock({ width = "100%", height = 14, radius = 8, style }: { width?: DimensionValue; height?: number; radius?: number; style?: StyleProp<ViewStyle> }) {
  return <View style={[styles.block, { borderRadius: radius, height, width }, style]} />;
}

/** White list card: icon tile + two text lines (+ optional pill), matching session/memory/plan rows. */
export function SkeletonRowCard({ tile = 48, pill = true }: { tile?: number; pill?: boolean }) {
  return (
    <View style={styles.card}>
      <SkeletonBlock height={tile} radius={16} width={tile} />
      <View style={styles.cardCopy}>
        <SkeletonBlock height={14} width="55%" />
        <SkeletonBlock height={12} width="85%" />
        {pill ? <SkeletonBlock height={20} radius={999} width={96} /> : null}
      </View>
    </View>
  );
}

/** Text-only card (memory items, trace runs): overline, title, meta line. */
export function SkeletonTextCard() {
  return (
    <View style={[styles.card, styles.textCard]}>
      <SkeletonBlock height={10} width={80} />
      <SkeletonBlock height={16} width="70%" />
      <SkeletonBlock height={12} width="50%" />
    </View>
  );
}

export function SkeletonList({ count = 3, label, variant = "row" }: { count?: number; label?: string; variant?: "row" | "text" }) {
  return (
    <SkeletonGroup label={label} style={styles.list}>
      {Array.from({ length: count }, (_, index) => variant === "text" ? <SkeletonTextCard key={index} /> : <SkeletonRowCard key={index} />)}
    </SkeletonGroup>
  );
}

/** Two-column photo grid (guide cards). */
export function SkeletonGrid({ count = 4, label, height = 210 }: { count?: number; label?: string; height?: number }) {
  return (
    <SkeletonGroup label={label} style={styles.grid}>
      {Array.from({ length: count }, (_, index) => <View key={index} style={[styles.gridCell, { height }]}>
        <View style={styles.gridCaption}>
          <SkeletonBlock height={13} width="75%" />
          <SkeletonBlock height={10} width="45%" />
        </View>
      </View>)}
    </SkeletonGroup>
  );
}
