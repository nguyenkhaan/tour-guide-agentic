import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react-native";
import { Pressable, Text, View } from "react-native";

import { tokens } from "../../theme/tokens";
import { demoSurfaces, DEMO_UNAVAILABLE_COPY } from "./demoSurfaces";
import { styles } from "./DemoSurfaceCatalog.styles";

export function DemoSurfaceCatalog() {
  const [expanded, setExpanded] = useState(false);
  const visibleSurfaces = demoSurfaces.filter((item) => item.source !== "hidden");
  const demoCount = visibleSurfaces.filter((item) => item.source === "demo").length;

  return (
    <View style={styles.container} testID="demo-surface-catalog">
      <Pressable accessibilityRole="button" accessibilityState={{ expanded }} onPress={() => setExpanded((current) => !current)} style={styles.header}>
        <View style={styles.headerCopy}>
          <Text style={styles.title}>Khả năng trong bản demo</Text>
          <Text style={styles.summary}>{visibleSurfaces.length} chức năng · {demoCount} đang chờ backend</Text>
        </View>
        {expanded ? <ChevronUp color={tokens.color.muted} size={20} /> : <ChevronDown color={tokens.color.muted} size={20} />}
      </Pressable>
      {expanded ? <View style={styles.list}>
        {visibleSurfaces.map((item) => {
          const isDemo = item.source === "demo";
          return <View key={item.id} style={styles.row}>
            <View style={styles.rowHeader}>
              <View style={styles.number}><Text style={styles.numberText}>{item.id}</Text></View>
              <View style={styles.rowCopy}><Text style={styles.rowTitle}>{item.title}</Text><Text style={styles.route}>{item.route}</Text></View>
            </View>
            <View accessibilityLabel={isDemo ? DEMO_UNAVAILABLE_COPY : item.statusCopy} style={[styles.status, isDemo ? styles.statusDemo : styles.statusApi]}>
              <Text style={[styles.statusText, isDemo ? styles.statusDemoText : styles.statusApiText]}>{item.statusCopy}</Text>
            </View>
          </View>;
        })}
      </View> : null}
    </View>
  );
}
