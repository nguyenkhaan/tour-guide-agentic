import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  cancelAllEvalRuns,
  cancelEvalRun,
  fetchCatalog,
  fetchLatestReport,
  fetchRun,
  fetchRuns,
  startEvalRun,
} from './api/evalApi';
import { MonitorTab } from './components/MonitorTab';
import { OverviewTab } from './components/OverviewTab';
import { TraceTab } from './components/TraceTab';
import type {
  EvalDashboardResponse,
  EvalJobStatusResponse,
  EvalMode,
  EvalSuiteCatalogItem,
  StartEvalRunRequest,
} from './types/eval';

type DashboardTab = 'overview' | 'monitor' | 'traces';

export function App() {
  const [activeTab, setActiveTab] = useState<DashboardTab>('overview');
  const [traceRefreshToken, setTraceRefreshToken] = useState<number>(0);
  const [runMode, setRunMode] = useState<EvalMode>('live');
  const [latestReport, setLatestReport] = useState<EvalDashboardResponse | null>(null);
  const [catalogSuites, setCatalogSuites] = useState<EvalSuiteCatalogItem[]>([]);
  const [runsList, setRunsList] = useState<EvalJobStatusResponse[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string>('');
  const [cancellingJobIds, setCancellingJobIds] = useState<string[]>([]);
  const [cancellingAll, setCancellingAll] = useState<boolean>(false);

  const activeJob = useMemo(
    () => runsList.find((item) => item.job_id === selectedJobId) ?? null,
    [runsList, selectedJobId]
  );

  const hasRunningJob = useMemo(
    () => runsList.some((run) => run.status === 'queued' || run.status === 'running'),
    [runsList]
  );

  const loadLatestReport = useCallback(async () => {
    const report = await fetchLatestReport();
    setLatestReport(report);
  }, []);

  const loadRuns = useCallback(async () => {
    const data = await fetchRuns();
    const items = data.items || [];
    setRunsList(items);
    setSelectedJobId((prev) => {
      if (prev && items.some((run) => run.job_id === prev)) return prev;
      return items.length ? items[0].job_id : null;
    });
  }, []);

  const refreshAll = useCallback(async () => {
    setStatusMessage('Đang tải dữ liệu…');
    try {
      const [report, catalog, runs] = await Promise.all([
        fetchLatestReport(),
        fetchCatalog(),
        fetchRuns(),
      ]);
      setLatestReport(report);
      setCatalogSuites(catalog.suites || []);
      const items = runs.items || [];
      setRunsList(items);
      setSelectedJobId((prev) => {
        if (prev && items.some((run) => run.job_id === prev)) return prev;
        return items.length ? items[0].job_id : null;
      });
      setStatusMessage('');
      setTraceRefreshToken((prev) => prev + 1);
    } catch {
      setStatusMessage('Không tải được dữ liệu eval. Kiểm tra backend đang chạy và thử lại.');
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const shouldPoll =
    Boolean(selectedJobId) &&
    (activeJob?.status === 'queued' || activeJob?.status === 'running');

  useEffect(() => {
    if (!shouldPoll || !selectedJobId) return;

    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const snapshot = await fetchRun(selectedJobId);
        if (cancelled) return;
        setRunsList((prev) => {
          const exists = prev.some((item) => item.job_id === snapshot.job_id);
          if (!exists) return [snapshot, ...prev];
          return prev.map((item) => (item.job_id === snapshot.job_id ? snapshot : item));
        });
        if (snapshot.status !== 'queued' && snapshot.status !== 'running') {
          window.clearInterval(timer);
          await loadLatestReport();
        }
      } catch {
        window.clearInterval(timer);
        setStatusMessage('Không cập nhật được tiến độ. Hãy kiểm tra backend và thử cập nhật lại.');
      }
    }, 1500);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [shouldPoll, selectedJobId, loadLatestReport]);

  const mergeRuns = useCallback((updates: EvalJobStatusResponse[]) => {
    if (!updates.length) return;
    const byId = new Map(updates.map((item) => [item.job_id, item]));
    setRunsList((prev) => prev.map((item) => byId.get(item.job_id) ?? item));
  }, []);

  const handleCancelRun = useCallback(
    async (jobId: string) => {
      setCancellingJobIds((prev) => [...prev, jobId]);
      setStatusMessage('Đang dừng eval…');
      try {
        const job = await cancelEvalRun(jobId);
        mergeRuns([job]);
        setStatusMessage(
          job.status === 'failed' ? 'Đã dừng eval.' : 'Eval này đã kết thúc trước khi dừng.'
        );
      } catch (error) {
        setStatusMessage(
          error instanceof Error && error.message
            ? `Không dừng được eval: ${error.message}`
            : 'Không dừng được eval. Hãy thử lại.'
        );
      } finally {
        setCancellingJobIds((prev) => prev.filter((id) => id !== jobId));
      }
    },
    [mergeRuns]
  );

  const handleCancelAll = useCallback(async () => {
    if (!window.confirm('Dừng toàn bộ eval đang chạy hoặc đang chờ?')) return;
    setCancellingAll(true);
    setStatusMessage('Đang dừng toàn bộ eval…');
    try {
      const stopped = await cancelAllEvalRuns();
      mergeRuns(stopped.items);
      await loadRuns();
      setStatusMessage(
        stopped.items.length
          ? `Đã dừng ${stopped.items.length} eval.`
          : 'Không có eval nào đang chạy.'
      );
    } catch (error) {
      setStatusMessage(
        error instanceof Error && error.message
          ? `Không dừng được eval: ${error.message}`
          : 'Không dừng được eval. Hãy thử lại.'
      );
    } finally {
      setCancellingAll(false);
    }
  }, [loadRuns, mergeRuns]);

  const handleTabSwitch = (tab: DashboardTab) => {
    setActiveTab(tab);
    if (tab === 'monitor') {
      void loadRuns().catch(() => {
        setStatusMessage('Không tải được danh sách phiên chạy.');
      });
    } else if (tab === 'traces') {
      setTraceRefreshToken((prev) => prev + 1);
    }
  };

  const handleTriggerRun = useCallback(async (payload: StartEvalRunRequest) => {
    setStatusMessage('Đang khởi chạy eval…');
    try {
      const job = await startEvalRun(payload);
      setSelectedJobId(job.job_id);
      setRunsList((prev) => [job, ...prev.filter((item) => item.job_id !== job.job_id)]);
      setStatusMessage('');
      setActiveTab('monitor');
    } catch (error) {
      const message =
        error instanceof Error && error.message
          ? error.message
          : 'Không khởi chạy được eval. Hãy thử lại.';
      setStatusMessage(message);
    }
  }, []);

  return (
    <main className="shell">
      <header className="masthead">
        <span className="mark">
          TGA<span className="mark-dot">.</span>
        </span>
        <span className="eyebrow">Agent operations / 01</span>
      </header>

      <section className="hero">
        <p className="kicker">TOUR GUIDE AGENT / QUALITY</p>
        <h1>
          Eval <em>Control</em>
        </h1>
        <p className="intro">
          Chạy trực tiếp từng case hoặc toàn bộ suite eval, đồng thời theo dõi tiến độ thực thi và
          lượng token tiêu thụ theo thời gian thực.
        </p>
      </section>

      <section id="dashboard" aria-live="polite">
        <div className="toolbar">
          <div>
            <p className="section-index">02 / EVAL OPERATIONS</p>
            <h2>Chất lượng &amp; Thực thi Agent</h2>
          </div>
          <div className="toolbar-actions">
            <button
              id="cancel-all"
              type="button"
              className="danger"
              disabled={cancellingAll}
              onClick={() => void handleCancelAll()}
            >
              {cancellingAll ? 'Đang dừng…' : 'Dừng tất cả eval'}
            </button>
            <button id="refresh" type="button" className="secondary" onClick={() => void refreshAll()}>
              Cập nhật
            </button>
          </div>
        </div>

        <nav className="tabs" role="tablist" aria-label="Eval dashboard tabs">
          <button
            id="tab-overview"
            type="button"
            role="tab"
            className={`tab${activeTab === 'overview' ? ' active' : ''}`}
            aria-selected={activeTab === 'overview'}
            aria-controls="panel-overview"
            onClick={() => handleTabSwitch('overview')}
          >
            Tổng quan &amp; Chạy Eval
          </button>
          <button
            id="tab-monitor"
            type="button"
            role="tab"
            className={`tab${activeTab === 'monitor' ? ' active' : ''}`}
            aria-selected={activeTab === 'monitor'}
            aria-controls="panel-monitor"
            onClick={() => handleTabSwitch('monitor')}
          >
            Lịch sử, tiến độ &amp; Token{' '}
            {hasRunningJob ? <span className="live-dot" aria-label="Đang chạy" /> : null}
          </button>
          <button
            id="tab-traces"
            type="button"
            role="tab"
            className={`tab${activeTab === 'traces' ? ' active' : ''}`}
            aria-selected={activeTab === 'traces'}
            aria-controls="panel-traces"
            onClick={() => handleTabSwitch('traces')}
          >
            Trace thực thi
          </button>
        </nav>

        {activeTab === 'overview' ? (
          <OverviewTab
            runMode={runMode}
            onRunModeChange={setRunMode}
            hasRunningJob={hasRunningJob}
            catalogSuites={catalogSuites}
            latestReport={latestReport}
            onTriggerRun={(payload) => void handleTriggerRun(payload)}
          />
        ) : activeTab === 'monitor' ? (
          <MonitorTab
            runsList={runsList}
            selectedJobId={selectedJobId}
            activeJob={activeJob}
            hasRunningJob={hasRunningJob}
            onSelectJob={setSelectedJobId}
            onTriggerRun={(payload) => void handleTriggerRun(payload)}
            cancellingJobIds={cancellingJobIds}
            onCancelRun={(jobId) => void handleCancelRun(jobId)}
          />
        ) : (
          <TraceTab refreshToken={traceRefreshToken} />
        )}
      </section>

      <p id="status" role="status" className="status" aria-live="polite">
        {statusMessage}
      </p>

      <footer>
        <span>TOUR GUIDE AGENT</span>
        <span>Eval operations &amp; Token monitor</span>
      </footer>
    </main>
  );
}
