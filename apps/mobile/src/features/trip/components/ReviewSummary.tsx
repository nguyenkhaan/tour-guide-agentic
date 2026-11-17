import { Text, View } from "react-native";

import type { TripReviews } from "../../../api/client/tourGuideApi";
import { styles } from "./ReviewSummary.styles";

export function ReviewSummary({ reviews }: { reviews: TripReviews }) {
  const findings = reviews.reports.flatMap((report) => report.findings).slice(0, 3);
  return <View style={styles.container} testID="trip-review-summary">
    <View style={styles.header}><Text style={styles.title}>Kiểm tra lịch trình</Text><Text style={styles.meta}>Vòng {reviews.review_round}</Text></View>
    {reviews.completion_status !== "complete" ? <Text style={styles.pending}>Đang chờ {reviews.missing_reviewers.length || "một số"} reviewer hoàn tất.</Text> : null}
    {reviews.has_high_findings ? <Text style={[styles.finding, styles.high]}>Có lưu ý cần xem trước khi khởi hành.</Text> : null}
    {!reviews.has_high_findings && reviews.completion_status === "complete" ? <Text style={styles.finding}>Các reviewer chưa phát hiện vấn đề nghiêm trọng.</Text> : null}
    {findings.map((finding, index) => <Text key={`${finding.rule}-${index}`} numberOfLines={2} style={styles.finding}>· {finding.message}</Text>)}
  </View>;
}
