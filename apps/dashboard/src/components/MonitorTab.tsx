import { useMemo, useState } from 'react';
import type { EvalJobStatusResponse, StartEvalRunRequest } from '../types/eval';
import { formatCost, formatLatency, formatTokens, statusLabels } from '../utils/format';
import { StatusPill } from './StatusPill';

interface MonitorTabProps {
  runsList: EvalJobStatusResponse[];
  selectedJobId: string | null;
  activeJob: EvalJobStatusResponse | null;
  hasRunningJob: boolean;
  onSelectJob: (jobId: string) => void;
  onTriggerRun: (payload: StartEvalRunRequest) => void;
  cancellingJobIds: string[];
  onCancelRun: (jobId: string) => void;
}

function isActiveRun(run: EvalJobStatusResponse): boolean {
  return run.status === 'queued' || run.status === 'running';
}

function formatRunScope(run: EvalJobStatusResponse): string {
  if (run.job_id === 'latest-file') return `Báo cáo gần nhất (${run.report_file || 'file'})`;
  if (run.requested_case_ids && run.requested_case_ids.length) {
    return `${run.suite_id} · ${run.requested_case_ids.length} case`;
  }
  return run.suite_id || 'Tất cả suite';
}

type StatusFilter = 'all' | 'active' | 'pass' | 'fail';

function formatRunOptionLabel(run: EvalJobStatusResponse): string {
  const scope = formatRunScope(run);
  const timeLabel = new Date(run.started_at).toLocaleTimeString('vi-VN');
  const statusLabel = statusLabels[run.status] ?? run.status;
  return `[${statusLabel}] ${scope} · ${run.mode} · ${timeLabel}`;
}

export function MonitorTab({
  runsList,
  selectedJobId,
  activeJob,
  hasRunningJob,
  onSelectJob,
  onTriggerRun,
  cancellingJobIds,
  onCancelRun,
}: MonitorTabProps) {
  const [suiteFilter, setSuiteFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');

  const suiteIds = useMemo(() => {
    if (!activeJob) return [];
    return Array.from(new Set(activeJob.cases.map((c) => c.suite_id)));
  }, [activeJob]);

  const effectiveSuiteFilter =
    suiteFilter !== 'all' && suiteIds.includes(suiteFilter) ? suiteFilter : 'all';

  const maxTokens = useMemo(() => {
    if (!activeJob) return 1;
    return Math.max(
      1,
      ...activeJob.cases.map((c) => (typeof c.tokens === 'number' ? c.tokens : 0))
    );
  }, [activeJob]);

  const filteredCases = useMemo(() => {
    if (!activeJob) return [];
    return activeJob.cases.filter((item) => {
      if (effectiveSuiteFilter !== 'all' && item.suite_id !== effectiveSuiteFilter) return false;
      if (statusFilter === 'active' && !['pending', 'running'].includes(item.status)) return false;
      if (statusFilter === 'pass' && item.status !== 'pass') return false;
      if (statusFilter === 'fail' && !['fail', 'error'].includes(item.status)) return false;
      return true;
    });
  }, [activeJob, effectiveSuiteFilter, statusFilter]);

  const pct =
    activeJob && activeJob.total_cases > 0
      ? Math.round((activeJob.completed_cases / activeJob.total_cases) * 100)
      : 0;

  return (
    <section id="panel-monitor" role="tabpanel" aria-labelledby="tab-monitor">
      <div className="panel monitor-header">
        <div className="monitor-top">
          <div>
            <p className="section-index">03 / LIVE TELEMETRY</p>
            <h3>Lịch sử, tiến độ &amp; token từng case</h3>
          </div>
          <label className="inline-field run-picker">
            <span>LẦN CHẠY</span>
            <select
              id="run-select"
              value={selectedJobId ?? ''}
              onChange={(event) => onSelectJob(event.target.value)}
              disabled={!runsList.length}
            >
              {runsList.map((run) => (
                <option key={run.job_id} value={run.job_id}>
                  {formatRunOptionLabel(run)}
                </option>
              ))}
            </select>
          </label>
        </div>

        {runsList.length ? (
          <div className="table-wrap runs-table">
            <table>
              <thead>
                <tr>
                  <th>BẮT ĐẦU</th>
                  <th>PHẠM VI</th>
                  <th>CHẾ ĐỘ</th>
                  <th>TRẠNG THÁI</th>
                  <th>TIẾN ĐỘ</th>
                  <th>THAO TÁC</th>
                </tr>
              </thead>
              <tbody>
                {runsList.map((run) => {
                  const cancelling = cancellingJobIds.includes(run.job_id);
                  return (
                    <tr
                      key={run.job_id}
                      className={run.job_id === selectedJobId ? 'selected' : undefined}
                      onClick={() => onSelectJob(run.job_id)}
                    >
                      <td>{new Date(run.started_at).toLocaleString('vi-VN')}</td>
                      <td>
                        <span className="suite-title">{formatRunScope(run)}</span>
                        {run.error ? <span className="failure-text">{run.error}</span> : null}
                      </td>
                      <td>{run.mode === 'live' ? 'Live' : 'Offline'}</td>
                      <td>
                        <StatusPill status={run.status} />
                      </td>
                      <td>
                        {run.completed_cases} / {run.total_cases}
                      </td>
                      <td>
                        {isActiveRun(run) ? (
                          <button
                            type="button"
                            className="danger btn-sm"
                            disabled={cancelling}
                            onClick={(event) => {
                              event.stopPropagation();
                              onCancelRun(run.job_id);
                            }}
                          >
                            {cancelling ? 'Đang dừng…' : 'Dừng'}
                          </button>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : null}

        {!activeJob ? (
          <div id="monitor-empty" className="empty compact">
            <span className="empty-icon">∅</span>
            <h3>Chưa có phiên chạy nào</h3>
            <p>
              Chuyển sang tab <strong>Tổng quan &amp; Chạy Eval</strong> và bấm chạy một case hoặc
              suite để theo dõi tiến độ và token tại đây.
            </p>
          </div>
        ) : (
          <div id="monitor-content">
            <div className="progress-block">
              <div className="progress-meta">
                <StatusPill status={activeJob.status} />
                <strong>
                  {activeJob.completed_cases} / {activeJob.total_cases} case ({pct}%)
                </strong>
                <span className="muted">
                  {activeJob.current_case_id
                    ? `Đang chạy: ${activeJob.current_suite_id} / ${activeJob.current_case_id}`
                    : activeJob.error
                      ? `Lỗi job: ${activeJob.error}`
                      : ''}
                </span>
              </div>
              <progress value={activeJob.completed_cases} max={Math.max(activeJob.total_cases, 1)} />
              <div className="progress-sub">
                <span>
                  Bắt đầu: {new Date(activeJob.started_at).toLocaleString('vi-VN')}
                  {activeJob.finished_at
                    ? ` · Xong: ${new Date(activeJob.finished_at).toLocaleString('vi-VN')}`
                    : ''}
                </span>
                <span>
                  {activeJob.report_file
                    ? `File kết quả: evals/results/${activeJob.report_file}`
                    : `Chế độ: ${activeJob.mode === 'live' ? 'Live' : 'Offline'}`}
                </span>
              </div>
            </div>

            <div className="stats stats-4">
              <article className="stat">
                <span>TỔNG TOKEN</span>
                <strong>{formatTokens(activeJob.total_tokens)}</strong>
              </article>
              <article className="stat">
                <span>CHI PHÍ (USD)</span>
                <strong>{formatCost(activeJob.total_cost_usd)}</strong>
              </article>
              <article className="stat">
                <span>ĐỘ TRỄ TB</span>
                <strong>{formatLatency(activeJob.mean_latency_ms)}</strong>
              </article>
              <article className="stat stat-neutral">
                <span>ĐẠT / TRƯỢT / LỖI</span>
                <strong>
                  {activeJob.passed_cases} / {activeJob.failed_cases} / {activeJob.error_cases}
                </strong>
              </article>
            </div>

            <div className="filter-bar">
              <label className="inline-field">
                <span>LỌC SUITE</span>
                <select
                  id="filter-suite"
                  value={effectiveSuiteFilter}
                  onChange={(event) => setSuiteFilter(event.target.value)}
                >
                  <option value="all">Tất cả suite</option>
                  {suiteIds.map((sid) => (
                    <option key={sid} value={sid}>
                      {sid}
                    </option>
                  ))}
                </select>
              </label>
              <label className="inline-field">
                <span>LỌC TRẠNG THÁI</span>
                <select
                  id="filter-status"
                  value={statusFilter}
                  onChange={(event) => setStatusFilter(event.target.value as StatusFilter)}
                >
                  <option value="all">Tất cả</option>
                  <option value="active">Đang chạy / Chờ</option>
                  <option value="pass">Đạt</option>
                  <option value="fail">Trượt / Lỗi</option>
                </select>
              </label>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>CASE ID</th>
                    <th>SUITE / ĐÍCH</th>
                    <th>TRẠNG THÁI</th>
                    <th>TOKEN TIÊU THỤ</th>
                    <th>CHI PHÍ</th>
                    <th>ĐỘ TRỄ</th>
                    <th>CHI TIẾT / LỖI</th>
                    <th>THAO TÁC</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCases.map((item) => (
                    <tr key={`${item.suite_id}:${item.case_id}`}>
                      <td>
                        <span className="case-id">{item.case_id}</span>
                      </td>
                      <td>
                        <span className="suite-title">
                          {item.uc} · {item.suite_id}
                        </span>
                        <span className="suite-id">
                          {item.destination_id || 'unsupported / general'}
                        </span>
                      </td>
                      <td>
                        <StatusPill status={item.status} />
                      </td>
                      <td>
                        <div className="token-cell">
                          <span className="token-num">{formatTokens(item.tokens)}</span>
                          <progress
                            className="token-bar"
                            max={maxTokens}
                            value={typeof item.tokens === 'number' ? item.tokens : 0}
                          />
                        </div>
                      </td>
                      <td>{formatCost(item.cost_usd)}</td>
                      <td>{formatLatency(item.latency_ms)}</td>
                      <td>
                        {item.failures && item.failures.length ? (
                          <span className="failure-text">{item.failures.join('; ')}</span>
                        ) : item.status === 'pass' ? (
                          'OK'
                        ) : (
                          '—'
                        )}
                      </td>
                      <td>
                        <button
                          type="button"
                          className="secondary btn-sm"
                          disabled={hasRunningJob}
                          onClick={() =>
                            onTriggerRun({
                              mode: activeJob.mode,
                              suite_id: item.suite_id,
                              case_ids: [item.case_id],
                              write_report: false,
                            })
                          }
                        >
                          Chạy lại
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
