import { useCallback, useEffect, useMemo, useState } from 'react';
import { fetchAdminTraces } from '../api/traceApi';
import type {
  AdminTraceEvent,
  AdminTraceListResponse,
  AdminTraceRunGroup,
  TraceUcFilter,
} from '../types/trace';
import { formatCost, formatLatency, formatTokens } from '../utils/format';
import {
  formatPayloadScalar,
  formatTraceTimestamp,
  isStructuredValue,
  shortId,
  TRACE_EVENT_TYPE_LABELS,
  TRACE_PAYLOAD_FIELD_LABELS,
  TRACE_UC_TABS,
} from '../utils/traceLabels';
import { StatusPill } from './StatusPill';

interface TraceTabProps {
  refreshToken: number;
}

const DEFAULT_RUN_LIMIT = 100;

function getEventStatus(event: AdminTraceEvent): string {
  const raw = event.payload.status;
  if (typeof raw === 'string' && raw) return raw;
  return event.event_type === 'error' ? 'error' : 'success';
}

function getEventDurationMs(event: AdminTraceEvent): number | null {
  const raw = event.payload.duration_ms;
  return typeof raw === 'number' && Number.isFinite(raw) ? raw : null;
}

function isEventHighlighted(event: AdminTraceEvent, ucFilter: TraceUcFilter): boolean {
  if (ucFilter === 'all') return false;
  if (ucFilter === 'other') return event.matched_use_cases.length === 0;
  return event.matched_use_cases.includes(ucFilter);
}

export function TraceTab({ refreshToken }: TraceTabProps) {
  const [ucFilter, setUcFilter] = useState<TraceUcFilter>('all');
  const [destinationFilter, setDestinationFilter] = useState<string>('all');
  const [searchInput, setSearchInput] = useState<string>('');
  const [appliedSearch, setAppliedSearch] = useState<string>('');
  const [data, setData] = useState<AdminTraceListResponse | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string>('');
  const [expandAllJson, setExpandAllJson] = useState<boolean>(false);

  const loadTraces = useCallback(async () => {
    setLoading(true);
    setErrorMessage('');
    try {
      const response = await fetchAdminTraces({
        uc: ucFilter,
        destinationId: destinationFilter,
        search: appliedSearch,
        limit: DEFAULT_RUN_LIMIT,
      });
      setData(response);
      setSelectedRunId((prev) => {
        if (prev && response.runs.some((run) => run.run_id === prev)) return prev;
        return response.runs.length > 0 ? response.runs[0].run_id : null;
      });
    } catch (error) {
      setErrorMessage(
        error instanceof Error && error.message
          ? `Không tải được trace: ${error.message}`
          : 'Không tải được dữ liệu trace từ backend.'
      );
    } finally {
      setLoading(false);
    }
  }, [ucFilter, destinationFilter, appliedSearch]);

  useEffect(() => {
    void loadTraces();
  }, [loadTraces, refreshToken]);

  const activeRun: AdminTraceRunGroup | null = useMemo(() => {
    if (!data || !selectedRunId) return null;
    return data.runs.find((item) => item.run_id === selectedRunId) ?? null;
  }, [data, selectedRunId]);

  const activeUcMeta = useMemo(
    () => TRACE_UC_TABS.find((tab) => tab.id === ucFilter) ?? TRACE_UC_TABS[0],
    [ucFilter]
  );

  const handleSearchSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setAppliedSearch(searchInput);
  };

  const handleClearFilters = () => {
    setDestinationFilter('all');
    setSearchInput('');
    setAppliedSearch('');
  };

  const ucCounts = data?.uc_counts ?? {};

  return (
    <section id="panel-traces" role="tabpanel" aria-labelledby="tab-traces">
      <div className="panel trace-header">
        <div className="trace-top">
          <div>
            <p className="section-index">04 / EXECUTION TRACE INSPECTOR</p>
            <h3>Trace thực thi theo Use Case &amp; Run ID</h3>
            <p className="muted trace-subtitle">{activeUcMeta.subtitle}</p>
          </div>
          <div className="trace-header-actions">
            <button
              type="button"
              className="secondary"
              onClick={() => setExpandAllJson((prev) => !prev)}
              disabled={!activeRun}
            >
              {expandAllJson ? 'Thu gọn Raw JSON' : 'Mở tất cả Raw JSON'}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => void loadTraces()}
              disabled={loading}
            >
              {loading ? 'Đang tải…' : 'Tải lại trace'}
            </button>
          </div>
        </div>

        <nav className="trace-subtabs" role="tablist" aria-label="Lọc trace theo Use Case">
          {TRACE_UC_TABS.map((tab) => {
            const count = ucCounts[tab.id] ?? 0;
            const active = ucFilter === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                className={`trace-subtab${active ? ' active' : ''}`}
                onClick={() => setUcFilter(tab.id)}
              >
                <span>{tab.label}</span>
                <span className="trace-subtab-count">{count}</span>
              </button>
            );
          })}
        </nav>

        <form className="trace-filters" onSubmit={handleSearchSubmit}>
          <label className="inline-field">
            <span>ĐIỂM ĐẾN</span>
            <select
              value={destinationFilter}
              onChange={(event) => setDestinationFilter(event.target.value)}
            >
              <option value="all">Tất cả điểm đến</option>
              <option value="da-lat">Đà Lạt (da-lat)</option>
              <option value="nha-trang">Nha Trang (nha-trang)</option>
            </select>
          </label>

          <label className="inline-field trace-search-field">
            <span>TÌM THEO RUN_ID, TRIP_ID, USER_ID, NODE, TOOL, RULE</span>
            <input
              type="text"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Ví dụ: safety_reviewer, get_poi, 2148…"
            />
          </label>

          <div className="trace-filter-buttons">
            <button type="submit" disabled={loading}>
              Lọc
            </button>
            {destinationFilter !== 'all' || appliedSearch ? (
              <button type="button" className="secondary" onClick={handleClearFilters}>
                Xóa lọc
              </button>
            ) : null}
          </div>
        </form>

        {errorMessage ? (
          <p className="status" role="alert">
            {errorMessage}
          </p>
        ) : null}
      </div>

      {!data || data.runs.length === 0 ? (
        <div className="panel empty compact trace-empty">
          <span className="empty-icon">∅</span>
          <h3>
            {loading ? 'Đang tải danh sách trace…' : `Chưa có lượt chạy nào trong mục ${activeUcMeta.label}`}
          </h3>
          <p>
            {ucFilter === 'UC-07'
              ? 'Thao tác CRUD sở thích chạy FastAPI tất định (không ghi trace_events) và bộ nhớ được áp dụng cục bộ trong RAM để bảo vệ quyền riêng tư. Chỉ các lượt có node memory_* hoặc rule memory_* mới xuất hiện tại đây.'
              : 'Hãy thực hiện một tác vụ trên ứng dụng (tạo hồ sơ, lập lịch trình, thuyết minh, xử lý sự cố…) rồi bấm Tải lại trace.'}
          </p>
        </div>
      ) : (
        <div className="trace-layout">
          <aside className="panel trace-run-list" aria-label="Danh sách các run_id">
            <div className="trace-list-head">
              <strong>Danh sách Run ({data.total_runs})</strong>
              <span className="muted">{data.total_events} events</span>
            </div>
            <div className="trace-run-items">
              {data.runs.map((run) => {
                const selected = run.run_id === selectedRunId;
                const totalTokens = run.total_input_tokens + run.total_output_tokens;
                return (
                  <button
                    key={run.run_id}
                    type="button"
                    className={`trace-run-item${selected ? ' selected' : ''}`}
                    onClick={() => setSelectedRunId(run.run_id)}
                  >
                    <div className="trace-run-item-top">
                      <div className="trace-uc-badges">
                        {run.use_cases.map((tag) => (
                          <span
                            key={tag}
                            className={`trace-uc-badge${ucFilter === tag ? ' active' : ''}`}
                          >
                            {tag === 'other' ? 'Khác' : tag}
                          </span>
                        ))}
                      </div>
                      <StatusPill status={run.status} />
                    </div>

                    <div className="trace-run-id-row">
                      <code title={run.run_id}>run {shortId(run.run_id, 12)}</code>
                      <span className="muted">{run.destination_id ?? 'không rõ điểm đến'}</span>
                    </div>

                    <div className="trace-run-meta-row">
                      <span>{formatTraceTimestamp(run.ended_at)}</span>
                      <span>
                        {run.event_count} bước · {formatLatency(run.total_duration_ms)}
                      </span>
                    </div>

                    <div className="trace-run-meta-row">
                      <span>
                        LLM: {run.model_call_count} · Tool: {run.tool_call_count}
                      </span>
                      <span>
                        {totalTokens > 0 ? `${formatTokens(totalTokens)} tok` : '0 tok'}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>

          <div className="panel trace-detail">
            {!activeRun ? (
              <div className="empty compact">
                <p>Chọn một run_id bên trái để xem chi tiết từng bước thực thi.</p>
              </div>
            ) : (
              <>
                <div className="trace-detail-head">
                  <div>
                    <div className="trace-uc-badges">
                      {activeRun.use_cases.map((tag) => (
                        <span
                          key={tag}
                          className={`trace-uc-badge${ucFilter === tag ? ' active' : ''}`}
                        >
                          {tag === 'other' ? 'Khác' : tag}
                        </span>
                      ))}
                      <StatusPill status={activeRun.status} />
                    </div>
                    <h3 className="trace-detail-title">
                      Run <code>{activeRun.run_id}</code>
                    </h3>
                    <div className="trace-detail-ids">
                      <span>
                        <strong>Trip ID:</strong>{' '}
                        <code>{activeRun.trip_id ?? 'null (không gắn chuyến đi)'}</code>
                      </span>
                      <span>
                        <strong>User ID:</strong> <code>{activeRun.user_id ?? 'null'}</code>
                      </span>
                      <span>
                        <strong>Điểm đến:</strong>{' '}
                        <code>{activeRun.destination_id ?? 'null'}</code>
                      </span>
                      <span>
                        <strong>Khoảng thời gian:</strong>{' '}
                        {formatTraceTimestamp(activeRun.started_at)} →{' '}
                        {formatTraceTimestamp(activeRun.ended_at)}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="stats stats-4 trace-stats">
                  <article className="stat">
                    <span>SỐ BƯỚC / LLM / TOOL</span>
                    <strong>
                      {activeRun.event_count} / {activeRun.model_call_count} /{' '}
                      {activeRun.tool_call_count}
                    </strong>
                  </article>
                  <article className="stat">
                    <span>TỔNG THỜI GIAN</span>
                    <strong>{formatLatency(activeRun.total_duration_ms)}</strong>
                  </article>
                  <article className="stat">
                    <span>TOKEN (IN / OUT / CACHE)</span>
                    <strong>
                      {formatTokens(activeRun.total_input_tokens)} /{' '}
                      {formatTokens(activeRun.total_output_tokens)} /{' '}
                      {formatTokens(activeRun.total_cached_input_tokens)}
                    </strong>
                  </article>
                  <article className="stat">
                    <span>TỔNG CHI PHÍ (USD)</span>
                    <strong>{formatCost(activeRun.total_api_cost_usd)}</strong>
                  </article>
                </div>

                {ucFilter !== 'all' ? (
                  <p className="trace-highlight-note">
                    Các bước có viền xanh rêu nổi bật thuộc trực tiếp <strong>{activeUcMeta.label}</strong>; các bước còn lại trong cùng <code>run_id</code> vẫn được giữ nguyên để đảm bảo đầy đủ ngữ cảnh.
                  </p>
                ) : null}

                <ol className="trace-timeline">
                  {activeRun.events.map((item, index) => {
                    const highlighted = isEventHighlighted(item, ucFilter);
                    const eventStatus = getEventStatus(item);
                    const durationMs = getEventDurationMs(item);
                    const payloadEntries = Object.entries(item.payload);
                    const eventTypeLabel =
                      TRACE_EVENT_TYPE_LABELS[item.event_type] ?? item.event_type;

                    return (
                      <li
                        key={item.event_id}
                        className={`trace-timeline-item${highlighted ? ' is-highlighted' : ''}`}
                      >
                        <div className="trace-rail" aria-hidden="true">
                          <span
                            className={`trace-rail-dot is-${eventStatus}${highlighted ? ' is-highlighted' : ''}`}
                          >
                            {index + 1}
                          </span>
                          <span className="trace-rail-line" />
                        </div>

                        <div className={`trace-event-card${highlighted ? ' is-highlighted' : ''}`}>
                          <div className="trace-event-head">
                            <div className="trace-event-title-group">
                              <div>
                                <div className="trace-event-title">
                                  <strong>{eventTypeLabel}</strong>
                                  <code className="trace-node-chip">{item.node}</code>
                                  <code className="trace-type-chip">{item.event_type}</code>
                                  {highlighted ? (
                                    <span className="trace-match-badge">
                                      Thuộc {activeUcMeta.label}
                                    </span>
                                  ) : null}
                                </div>
                                <div className="trace-event-time">
                                  {formatTraceTimestamp(item.created_at)}
                                  {durationMs !== null ? ` · ${durationMs} ms` : ''}
                                </div>
                              </div>
                            </div>
                            <StatusPill status={eventStatus} />
                          </div>

                          <dl className="trace-kv-grid">
                            <div className="trace-kv-row">
                              <dt>Event ID</dt>
                              <dd>
                                <code>{item.event_id}</code>
                              </dd>
                            </div>
                            <div className="trace-kv-row">
                              <dt>Hết hạn (expires_at)</dt>
                              <dd>{formatTraceTimestamp(item.expires_at)}</dd>
                            </div>
                            {item.matched_use_cases.length > 0 ? (
                              <div className="trace-kv-row">
                                <dt>Nhóm Use Case</dt>
                                <dd>{item.matched_use_cases.join(', ')}</dd>
                              </div>
                            ) : null}

                            {payloadEntries.map(([key, value]) => {
                              const label = TRACE_PAYLOAD_FIELD_LABELS[key] ?? key;
                              const structured = isStructuredValue(value);
                              return (
                                <div
                                  key={key}
                                  className={`trace-kv-row${structured ? ' is-wide' : ''}`}
                                >
                                  <dt title={key}>
                                    {label} <span className="trace-field-key">({key})</span>
                                  </dt>
                                  <dd>
                                    {structured ? (
                                      <pre className="trace-json-inline">
                                        {formatPayloadScalar(value)}
                                      </pre>
                                    ) : (
                                      <code>{formatPayloadScalar(value)}</code>
                                    )}
                                  </dd>
                                </div>
                              );
                            })}
                          </dl>

                          <details
                            className="trace-raw-details"
                            open={expandAllJson}
                            key={`${item.event_id}-${expandAllJson ? 'open' : 'closed'}`}
                          >
                            <summary>Xem nguyên bản JSON đầy đủ của bản ghi trace_events</summary>
                            <pre className="trace-json-raw">{JSON.stringify(item, null, 2)}</pre>
                          </details>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
