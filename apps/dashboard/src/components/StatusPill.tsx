import { statusLabels } from '../utils/format';

interface StatusPillProps {
  status: string;
}

export function StatusPill({ status }: StatusPillProps) {
  return <span className={`pill ${status}`}>{statusLabels[status] ?? status}</span>;
}
