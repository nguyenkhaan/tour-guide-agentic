export const statusLabels: Record<string, string> = {
  passed: 'Đạt',
  failed: 'Trượt',
  not_ready: 'Chưa sẵn sàng',
  skipped: 'Bỏ qua',
  ready: 'Sẵn sàng',
  planned: 'Chưa sẵn sàng',
  queued: 'Đang chờ',
  running: 'Đang chạy',
  completed: 'Hoàn tất',
  pending: 'Chờ chạy',
  pass: 'Đạt',
  fail: 'Trượt',
  error: 'Lỗi',
  success: 'Hoàn tất',
  unavailable: 'Không khả dụng',
};

export function formatMetric(name: string, value: number | string): string {
  const formatted =
    typeof value === 'number'
      ? Number(value.toFixed(3)).toLocaleString('vi-VN')
      : value;
  return `${name.replaceAll('_', ' ')}: ${formatted}`;
}

export function formatTokens(val: number | null | undefined): string {
  return typeof val === 'number' ? val.toLocaleString('vi-VN') : '—';
}

export function formatCost(val: number | null | undefined): string {
  return typeof val === 'number' ? `$${val.toFixed(5)}` : '—';
}

export function formatLatency(val: number | null | undefined): string {
  if (typeof val !== 'number') return '—';
  return val >= 1000 ? `${(val / 1000).toFixed(2)}s` : `${Math.round(val)}ms`;
}
