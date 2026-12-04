import type {
  EvalDashboardResponse,
  EvalMode,
  EvalSuiteCatalogItem,
  StartEvalRunRequest,
} from '../types/eval';
import { formatMetric } from '../utils/format';
import { StatusPill } from './StatusPill';

interface OverviewTabProps {
  runMode: EvalMode;
  onRunModeChange: (mode: EvalMode) => void;
  hasRunningJob: boolean;
  catalogSuites: EvalSuiteCatalogItem[];
  latestReport: EvalDashboardResponse | null;
  onTriggerRun: (payload: StartEvalRunRequest) => void;
}

export function OverviewTab({
  runMode,
  onRunModeChange,
  hasRunningJob,
  catalogSuites,
  latestReport,
  onTriggerRun,
}: OverviewTabProps) {
  const hasReport = Boolean(latestReport?.finished_at);

  return (
    <section id="panel-overview" role="tabpanel" aria-labelledby="tab-overview">
      <div className="panel runner-bar">
        <div className="runner-bar-copy">
          <p className="section-index">02A / RUNNER</p>
          <h3>Chạy eval trực tiếp</h3>
          <p className="muted">
            Chọn chế độ chạy rồi bấm chạy toàn bộ suite, từng suite, hoặc mở rộng để chạy riêng
            từng case.
          </p>
        </div>
        <div className="runner-controls">
          <label className="inline-field">
            <span>CHẾ ĐỘ</span>
            <select
              id="run-mode"
              value={runMode}
              onChange={(event) => onRunModeChange(event.target.value as EvalMode)}
            >
              <option value="live">Live (Model thật)</option>
              <option value="offline">Offline (Mock)</option>
            </select>
          </label>
          <button
            id="run-all"
            type="button"
            disabled={hasRunningJob}
            onClick={() => onTriggerRun({ mode: runMode, write_report: true })}
          >
            Chạy tất cả suite (Ready)
          </button>
        </div>
      </div>

      <div id="catalog-section" className="catalog-section">
        <div className="section-head">
          <p className="section-index">02B / SUITES &amp; CASES</p>
          <h3>Danh sách Suite &amp; từng Case</h3>
        </div>
        <div id="catalog-list" className="catalog-list">
          {catalogSuites.map((suite) => {
            const canRunSuite = suite.status === 'ready' && suite.modes.includes(runMode);
            return (
              <details key={suite.suite_id} className="suite-card">
                <summary>
                  <div className="suite-card-left">
                    <span className="suite-title">
                      {suite.uc} · {suite.title}
                    </span>
                    <span className="suite-id">
                      {suite.suite_id} · {suite.cases.length} case · modes:{' '}
                      {suite.modes.join(', ')}
                    </span>
                  </div>
                  <div className="suite-card-right">
                    <StatusPill status={suite.status} />
                    <button
                      type="button"
                      className="btn-sm"
                      disabled={hasRunningJob || !canRunSuite}
                      onClick={(event) => {
                        event.preventDefault();
                        event.stopPropagation();
                        onTriggerRun({ mode: runMode, suite_id: suite.suite_id });
                      }}
                    >
                      Chạy cả suite
                    </button>
                  </div>
                </summary>

                <div className="case-list-wrap">
                  {!suite.cases.length ? (
                    <p className="muted">Chưa có fixture case cho suite này.</p>
                  ) : (
                    <div className="case-grid">
                      {suite.cases.map((item) => (
                        <div key={item.case_id} className="case-row">
                          <div className="case-meta">
                            <span className="case-id">{item.case_id}</span>
                            {item.destination_id ? (
                              <span className="dest-tag">{item.destination_id}</span>
                            ) : null}
                          </div>
                          <button
                            type="button"
                            className="secondary btn-sm"
                            disabled={hasRunningJob || !canRunSuite}
                            onClick={() =>
                              onTriggerRun({
                                mode: runMode,
                                suite_id: suite.suite_id,
                                case_ids: [item.case_id],
                                write_report: false,
                              })
                            }
                          >
                            Chạy case
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </details>
            );
          })}
        </div>
      </div>

      <div className="section-head">
        <p className="section-index">02C / LATEST SAVED REPORT</p>
        <h3>Báo cáo mới nhất trên máy chủ</h3>
      </div>

      {!hasReport || !latestReport ? (
        <div id="empty" className="panel empty">
          <span className="empty-icon">∅</span>
          <h3>Chưa có kết quả eval</h3>
          <p>
            Bấm nút chạy ở trên hoặc chạy lệnh CLI của dự án. Khi file kết quả xuất hiện trong{' '}
            <code>evals/results/</code>, số liệu sẽ hiện ở đây.
          </p>
        </div>
      ) : (
        <div id="report">
          <div className="stats">
            <article className="stat">
              <span>CASE ĐẠT</span>
              <strong>{latestReport.cases_passed.toLocaleString('vi-VN')}</strong>
            </article>
            <article className="stat">
              <span>CASE TRƯỢT</span>
              <strong>
                {(latestReport.cases_total - latestReport.cases_passed).toLocaleString('vi-VN')}
              </strong>
            </article>
            <article className="stat">
              <span>CHẾ ĐỘ</span>
              <strong>{latestReport.mode === 'live' ? 'Live' : 'Offline'}</strong>
            </article>
          </div>

          <div className="run-meta">
            <span>
              Hoàn tất: {new Date(latestReport.finished_at ?? '').toLocaleString('vi-VN')}
            </span>
            <span>{latestReport.suites.length} suite</span>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>USE CASE / SUITE</th>
                  <th>TRẠNG THÁI</th>
                  <th>ĐẠT / TRƯỢT</th>
                  <th>CHỈ SỐ CHÍNH</th>
                </tr>
              </thead>
              <tbody>
                {latestReport.suites.map((suite) => {
                  const primaryMetric = Object.entries(suite.metrics).find(
                    ([name]) => !['case_count', 'passed'].includes(name)
                  );
                  const passFailText =
                    suite.metrics.case_count == null
                      ? '—'
                      : `${suite.metrics.passed ?? 0}/${suite.metrics.case_count - (suite.metrics.passed ?? 0)}`;

                  return (
                    <tr key={suite.suite_id}>
                      <td>
                        <span className="suite-title">
                          {suite.uc} · {suite.title}
                        </span>
                        <span className="suite-id">{suite.suite_id}</span>
                      </td>
                      <td>
                        <StatusPill status={suite.status} />
                      </td>
                      <td>{passFailText}</td>
                      <td>
                        {primaryMetric
                          ? formatMetric(primaryMetric[0], primaryMetric[1])
                          : 'Chưa có chỉ số'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
