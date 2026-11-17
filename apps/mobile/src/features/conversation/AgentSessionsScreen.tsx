import { useCallback, useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Archive, MessageCirclePlus } from "lucide-react-native";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { asApiClientError } from "../../api/client/errors";
import type { AgentSession } from "../../api/client/tourGuideApi";
import { AppButton } from "../../components/AppButton";
import { AppScreen } from "../../components/AppScreen";
import { BottomNavigator, type FooterTab } from "../../components/BottomNavigator";
import { EmptyState, RetryState, ScreenLoader } from "../../components/AsyncState";
import { tokens } from "../../theme/tokens";
import type { RootStackParamList } from "../../navigation/types";
import { navigateFooterTab } from "../../navigation/footerNavigation";
import { useAuth } from "../auth/AuthContext";
import { styles } from "./AgentSessionsScreen.styles";

type Props = NativeStackScreenProps<RootStackParamList, "AgentSessions">;
export function AgentSessionsScreen({ navigation }: Props) {
  const { api, logout } = useAuth(); const [filter, setFilter] = useState<"active" | "archived">("active"); const [sessions, setSessions] = useState<AgentSession[]>([]); const [state, setState] = useState<"loading" | "ready" | "unavailable" | "unauthorized">("loading"); const [creating, setCreating] = useState(false);
  const load = useCallback(async () => { setState("loading"); try { const page = await api.listAgentSessions({ status: filter }); setSessions(page.items ?? []); setState("ready"); } catch (error) { setState(asApiClientError(error).kind === "unauthorized" ? "unauthorized" : "unavailable"); } }, [api, filter]);
  useEffect(() => { void load(); }, [load]);
  const create = async () => { setCreating(true); try { const item = await api.createAgentSession({}); setSessions((current) => [item, ...current]); navigation.navigate("AgentSessionDetail", { agentSessionId: item.agent_session_id, title: item.title ?? "Cuộc trò chuyện" }); } finally { setCreating(false); } };
  const archive = async (id: string) => { const item = await api.updateAgentSession(id, { status: "archived" }); setSessions((current) => filter === "active" ? current.filter((x) => x.agent_session_id !== item.agent_session_id) : current.map((x) => x.agent_session_id === item.agent_session_id ? item : x)); };
  const selectTab = (tab: FooterTab) => navigateFooterTab(navigation, tab, "sessions");
  return <AppScreen footer={<BottomNavigator activeTab="sessions" onSelect={selectTab} />}><View style={styles.header}><Text style={styles.nav}>Hội thoại</Text></View><View style={styles.content}><Text style={styles.title}>Hành trình cùng AI</Text><Text style={styles.subtitle}>Xem lại các cuộc trao đổi và tiếp tục lập kế hoạch chuyến đi.</Text><View style={styles.filters}><Filter active={filter === "active"} label="Đang hoạt động" onPress={() => setFilter("active")} /><Filter active={filter === "archived"} label="Đã lưu trữ" onPress={() => setFilter("archived")} /></View>{state === "loading" ? <ScreenLoader label="Đang tải hội thoại…" /> : null}{state === "unavailable" ? <RetryState title="Không thể tải hội thoại" message="Dịch vụ tạm thời không khả dụng." onRetry={() => void load()} /> : null}{state === "unauthorized" ? <RetryState title="Cần đăng nhập" message="Phiên đăng nhập đã hết hạn." actionLabel="Đăng xuất" onRetry={() => void logout()} /> : null}{state === "ready" && !sessions.length ? <EmptyState title="Chưa có hội thoại" message="Bắt đầu cuộc trò chuyện mới để lưu lịch sử trao đổi với AI." /> : null}<View style={styles.list}>{sessions.map((item) => <Card key={item.agent_session_id} onArchive={() => void archive(item.agent_session_id)} onPress={() => navigation.navigate("AgentSessionDetail", { agentSessionId: item.agent_session_id, title: item.title ?? "Cuộc trò chuyện" })} session={item} />)}</View>{filter === "active" ? <AppButton label="Cuộc hội thoại mới" loading={creating} onPress={() => void create()} /> : null}</View></AppScreen>;
}
function Filter({ active, label, onPress }: { active: boolean; label: string; onPress: () => void }) { return <Pressable accessibilityRole="button" accessibilityState={{ selected: active }} onPress={onPress} style={[styles.filter, active && styles.filterActive]}><Text style={[styles.filterText, active && styles.filterTextActive]}>{label}</Text></Pressable>; }
function Card({ session, onArchive, onPress }: { session: AgentSession; onArchive: () => void; onPress: () => void }) { const date = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(session.updated_at)); return <View style={styles.card}><Pressable accessibilityRole="button" onPress={onPress} style={styles.cardMain}><View style={styles.cardTop}><View style={styles.icon}><MessageCirclePlus color={tokens.color.primary} size={20} /></View><View style={styles.text}><Text numberOfLines={1} style={styles.cardTitle}>{session.title ?? "Cuộc trò chuyện mới"}</Text><Text numberOfLines={2} style={styles.summary}>{session.summary ?? "Chưa có tóm tắt cuộc hội thoại."}</Text></View></View></Pressable><View style={styles.cardFooter}><Text style={styles.date}>Cập nhật {date}</Text>{session.status === "active" ? <Pressable accessibilityLabel="Lưu trữ hội thoại" accessibilityRole="button" onPress={onArchive} style={styles.archive}><Archive color={tokens.color.primary} size={17} /><Text style={styles.archiveText}>Lưu trữ</Text></Pressable> : null}</View></View>; }
