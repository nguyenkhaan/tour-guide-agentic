(() => {
  let accessToken = null;
  let activeTab = 'overview';
  let catalogSuites = [];
  let runsList = [];
  let selectedJobId = null;
  let activeJobSnapshot = null;
  let pollTimer = null;

  const byId = (id) => document.getElementById(id);
  const setStatus = (message) => {
    byId('status').textContent = message;
  };
  const showDashboard = (visible) => {
    byId('dashboard').hidden = !visible;
    byId('login-panel').hidden = visible;
  };

  const cell = (row, text, className) => {
    const node = row.insertCell();
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };

  const formatMetric = (name, value) =>
    name.replaceAll('_', ' ') +
    ': ' +
    (typeof value === 'number' ? Number(value.toFixed(3)).toLocaleString('vi-VN') : value);

  const formatTokens = (val) => (typeof val === 'number' ? val.toLocaleString('vi-VN') : '—');
  const formatCost = (val) => (typeof val === 'number' ? '$' + val.toFixed(5) : '—');
  const formatLatency = (val) =>
    typeof val === 'number' ? (val >= 1000 ? (val / 1000).toFixed(2) + 's' : Math.round(val) + 'ms') : '—';

  const statusLabels = {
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
  };

  const makePill = (value) => {
    const badge = document.createElement('span');
    badge.className = 'pill ' + value;
    badge.textContent = statusLabels[value] || value;
    return badge;
  };

  async function apiFetch(url, options = {}) {
    const headers = Object.assign(
      { Authorization: 'Bearer ' + accessToken },
      options.headers || {}
    );
    const response = await fetch(url, Object.assign({ cache: 'no-store' }, options, { headers }));
    if (response.status === 401 || response.status === 403) {
      stopPolling();
      accessToken = null;
      showDashboard(false);
      setStatus(
        response.status === 403
          ? 'Tài khoản này không có quyền admin.'
          : 'Phiên đã hết hạn. Vui lòng đăng nhập lại.'
      );
      return null;
    }
    return response;
  }

  function switchTab(tab) {
    activeTab = tab;
    const isOverview = tab === 'overview';
    byId('tab-overview').classList.toggle('active', isOverview);
    byId('tab-overview').setAttribute('aria-selected', String(isOverview));
    byId('tab-monitor').classList.toggle('active', !isOverview);
    byId('tab-monitor').setAttribute('aria-selected', String(!isOverview));
    byId('panel-overview').hidden = !isOverview;
    byId('panel-monitor').hidden = isOverview;
    if (!isOverview && accessToken) {
      loadRuns();
    }
  }

  function hasRunningJob() {
    return runsList.some((r) => r.status === 'queued' || r.status === 'running');
  }

  function updateRunningIndicators() {
    const running = hasRunningJob();
    byId('live-dot').hidden = !running;
    byId('run-all').disabled = running;
    for (const btn of document.querySelectorAll('[data-eval-run-btn="true"]')) {
      btn.disabled = running;
    }
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function ensurePolling() {
    if (pollTimer !== null) return;
    pollTimer = setInterval(async () => {
      if (!accessToken || !selectedJobId) {
        stopPolling();
        return;
      }
      const res = await apiFetch('/api/admin/evals/runs/' + encodeURIComponent(selectedJobId));
      if (!res || !res.ok) {
        stopPolling();
        return;
      }
      const snapshot = await res.json();
      activeJobSnapshot = snapshot;
      const idx = runsList.findIndex((item) => item.job_id === snapshot.job_id);
      if (idx >= 0) runsList[idx] = snapshot;
      renderMonitor();
      updateRunningIndicators();
      if (snapshot.status !== 'queued' && snapshot.status !== 'running') {
        stopPolling();
        await loadLatestReport();
      }
    }, 1500);
  }

  async function loadLatestReport() {
    const response = await apiFetch('/api/admin/evals/latest');
    if (!response) return;
    if (!response.ok) throw new Error('latest_failed');
    const report = await response.json();
    byId('empty').hidden = Boolean(report.finished_at);
    byId('report').hidden = !report.finished_at;
    if (report.finished_at) {
      byId('passed').textContent = report.cases_passed.toLocaleString('vi-VN');
      byId('failed').textContent = (report.cases_total - report.cases_passed).toLocaleString('vi-VN');
      byId('mode').textContent = report.mode === 'live' ? 'Live' : 'Offline';
      byId('finished').textContent = 'Hoàn tất: ' + new Date(report.finished_at).toLocaleString('vi-VN');
      byId('suite-count').textContent = report.suites.length + ' suite';
      const body = byId('suites');
      body.replaceChildren();
      for (const suite of report.suites) {
        const row = body.insertRow();
        const title = row.insertCell();
        const strong = document.createElement('span');
        strong.className = 'suite-title';
        strong.textContent = suite.uc + ' · ' + suite.title;
        title.append(strong);
        const id = document.createElement('span');
        id.className = 'suite-id';
        id.textContent = suite.suite_id;
        title.append(id);
        row.insertCell().append(makePill(suite.status));
        cell(
          row,
          suite.metrics.case_count == null
            ? '—'
            : `${suite.metrics.passed ?? 0}/${suite.metrics.case_count - (suite.metrics.passed ?? 0)}`
        );
        const metric = Object.entries(suite.metrics).find(
          ([name]) => !['case_count', 'passed'].includes(name)
        );
        cell(row, metric ? formatMetric(...metric) : 'Chưa có chỉ số');
      }
    }
  }

  async function loadCatalog() {
    const response = await apiFetch('/api/admin/evals/catalog');
    if (!response) return;
    if (!response.ok) throw new Error('catalog_failed');
    const data = await response.json();
    catalogSuites = data.suites || [];
    renderCatalog();
  }

  function renderCatalog() {
    const container = byId('catalog-list');
    container.replaceChildren();
    const selectedMode = byId('run-mode').value;
    const running = hasRunningJob();

    for (const suite of catalogSuites) {
      const details = document.createElement('details');
      details.className = 'suite-card';

      const summary = document.createElement('summary');
      const left = document.createElement('div');
      left.className = 'suite-card-left';
      const title = document.createElement('span');
      title.className = 'suite-title';
      title.textContent = `${suite.uc} · ${suite.title}`;
      const sub = document.createElement('span');
      sub.className = 'suite-id';
      sub.textContent = `${suite.suite_id} · ${suite.cases.length} case · modes: ${suite.modes.join(', ')}`;
      left.append(title, sub);

      const right = document.createElement('div');
      right.className = 'suite-card-right';
      right.append(makePill(suite.status));

      const canRunSuite = suite.status === 'ready' && suite.modes.includes(selectedMode);
      const runSuiteBtn = document.createElement('button');
      runSuiteBtn.type = 'button';
      runSuiteBtn.className = 'btn-sm';
      runSuiteBtn.dataset.evalRunBtn = 'true';
      runSuiteBtn.textContent = 'Chạy cả suite';
      runSuiteBtn.disabled = running || !canRunSuite;
      runSuiteBtn.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        triggerRun({ mode: selectedMode, suite_id: suite.suite_id });
      });
      right.append(runSuiteBtn);

      summary.append(left, right);
      details.append(summary);

      const wrap = document.createElement('div');
      wrap.className = 'case-list-wrap';
      if (!suite.cases.length) {
        const note = document.createElement('p');
        note.className = 'muted';
        note.textContent = 'Chưa có fixture case cho suite này.';
        wrap.append(note);
      } else {
        const grid = document.createElement('div');
        grid.className = 'case-grid';
        for (const item of suite.cases) {
          const row = document.createElement('div');
          row.className = 'case-row';
          const meta = document.createElement('div');
          meta.className = 'case-meta';
          const code = document.createElement('span');
          code.className = 'case-id';
          code.textContent = item.case_id;
          meta.append(code);
          if (item.destination_id) {
            const dest = document.createElement('span');
            dest.className = 'dest-tag';
            dest.textContent = item.destination_id;
            meta.append(dest);
          }

          const runCaseBtn = document.createElement('button');
          runCaseBtn.type = 'button';
          runCaseBtn.className = 'secondary btn-sm';
          runCaseBtn.dataset.evalRunBtn = 'true';
          runCaseBtn.textContent = 'Chạy case';
          runCaseBtn.disabled = running || !canRunSuite;
          runCaseBtn.addEventListener('click', () => {
            triggerRun({
              mode: selectedMode,
              suite_id: suite.suite_id,
              case_ids: [item.case_id],
              write_report: false,
            });
          });
          row.append(meta, runCaseBtn);
          grid.append(row);
        }
        wrap.append(grid);
      }
      details.append(wrap);
      container.append(details);
    }
  }

  async function triggerRun(payload) {
    setStatus('Đang khởi chạy eval…');
    try {
      const response = await apiFetch('/api/admin/evals/runs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!response) return;
      if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        setStatus(err.detail || 'Không thể khởi chạy eval.');
        return;
      }
      const job = await response.json();
      selectedJobId = job.job_id;
      activeJobSnapshot = job;
      runsList = [job, ...runsList.filter((item) => item.job_id !== job.job_id)];
      setStatus('');
      switchTab('monitor');
      populateRunSelect();
      renderMonitor();
      updateRunningIndicators();
      ensurePolling();
    } catch {
      setStatus('Không khởi chạy được eval. Hãy thử lại.');
    }
  }

  async function loadRuns() {
    const response = await apiFetch('/api/admin/evals/runs');
    if (!response) return;
    if (!response.ok) throw new Error('runs_failed');
    const data = await response.json();
    runsList = data.items || [];
    if (!selectedJobId || !runsList.some((r) => r.job_id === selectedJobId)) {
      selectedJobId = runsList.length ? runsList[0].job_id : null;
    }
    activeJobSnapshot = runsList.find((r) => r.job_id === selectedJobId) || null;
    populateRunSelect();
    renderMonitor();
    updateRunningIndicators();
    if (
      activeJobSnapshot &&
      (activeJobSnapshot.status === 'queued' || activeJobSnapshot.status === 'running')
    ) {
      ensurePolling();
    } else {
      stopPolling();
    }
  }

  function populateRunSelect() {
    const select = byId('run-select');
    select.replaceChildren();
    for (const run of runsList) {
      const option = document.createElement('option');
      option.value = run.job_id;
      const scope =
        run.job_id === 'latest-file'
          ? 'Báo cáo gần nhất (' + (run.report_file || 'file') + ')'
          : run.requested_case_ids && run.requested_case_ids.length
            ? `${run.suite_id} · ${run.requested_case_ids.length} case`
            : run.suite_id || 'Tất cả suite';
      const timeLabel = new Date(run.started_at).toLocaleTimeString('vi-VN');
      option.textContent = `[${statusLabels[run.status] || run.status}] ${scope} · ${run.mode} · ${timeLabel}`;
      if (run.job_id === selectedJobId) option.selected = true;
      select.append(option);
    }
  }

  function populateSuiteFilter(job) {
    const filter = byId('filter-suite');
    const current = filter.value || 'all';
    const suiteIds = Array.from(new Set(job.cases.map((c) => c.suite_id)));
    filter.replaceChildren();
    const allOpt = document.createElement('option');
    allOpt.value = 'all';
    allOpt.textContent = 'Tất cả suite';
    filter.append(allOpt);
    for (const sid of suiteIds) {
      const opt = document.createElement('option');
      opt.value = sid;
      opt.textContent = sid;
      if (sid === current) opt.selected = true;
      filter.append(opt);
    }
  }

  function renderMonitor() {
    const job = activeJobSnapshot;
    byId('monitor-empty').hidden = Boolean(job);
    byId('monitor-content').hidden = !job;
    if (!job) return;

    const pill = byId('job-status-pill');
    pill.className = 'pill ' + job.status;
    pill.textContent = statusLabels[job.status] || job.status;

    const pct = job.total_cases > 0 ? Math.round((job.completed_cases / job.total_cases) * 100) : 0;
    byId('job-progress-text').textContent = `${job.completed_cases} / ${job.total_cases} case (${pct}%)`;
    const progressEl = byId('job-progress');
    progressEl.max = Math.max(job.total_cases, 1);
    progressEl.value = job.completed_cases;

    byId('job-current').textContent = job.current_case_id
      ? `Đang chạy: ${job.current_suite_id} / ${job.current_case_id}`
      : job.error
        ? `Lỗi job: ${job.error}`
        : '';

    const startedText = 'Bắt đầu: ' + new Date(job.started_at).toLocaleString('vi-VN');
    const finishedText = job.finished_at
      ? ' · Xong: ' + new Date(job.finished_at).toLocaleString('vi-VN')
      : '';
    byId('job-meta-time').textContent = startedText + finishedText;
    byId('job-meta-report').textContent = job.report_file
      ? 'File kết quả: evals/results/' + job.report_file
      : 'Chế độ: ' + (job.mode === 'live' ? 'Live' : 'Offline');

    byId('mon-tokens').textContent = formatTokens(job.total_tokens);
    byId('mon-cost').textContent = formatCost(job.total_cost_usd);
    byId('mon-latency').textContent = formatLatency(job.mean_latency_ms);
    byId('mon-outcomes').textContent = `${job.passed_cases} / ${job.failed_cases} / ${job.error_cases}`;

    populateSuiteFilter(job);
    renderMonitorCases(job);
  }

  function renderMonitorCases(job) {
    const suiteFilter = byId('filter-suite').value;
    const statusFilter = byId('filter-status').value;
    const tbody = byId('monitor-cases');
    tbody.replaceChildren();

    const maxTokens = Math.max(
      1,
      ...job.cases.map((c) => (typeof c.tokens === 'number' ? c.tokens : 0))
    );
    const running = hasRunningJob();

    for (const item of job.cases) {
      if (suiteFilter !== 'all' && item.suite_id !== suiteFilter) continue;
      if (statusFilter === 'active' && !['pending', 'running'].includes(item.status)) continue;
      if (statusFilter === 'pass' && item.status !== 'pass') continue;
      if (statusFilter === 'fail' && !['fail', 'error'].includes(item.status)) continue;

      const row = tbody.insertRow();
      const idCell = row.insertCell();
      const code = document.createElement('span');
      code.className = 'case-id';
      code.textContent = item.case_id;
      idCell.append(code);

      const suiteCell = row.insertCell();
      const sTitle = document.createElement('span');
      sTitle.className = 'suite-title';
      sTitle.textContent = `${item.uc} · ${item.suite_id}`;
      const sDest = document.createElement('span');
      sDest.className = 'suite-id';
      sDest.textContent = item.destination_id || 'unsupported / general';
      suiteCell.append(sTitle, sDest);

      row.insertCell().append(makePill(item.status));

      const tokenCell = row.insertCell();
      const tokenWrap = document.createElement('div');
      tokenWrap.className = 'token-cell';
      const tokenNum = document.createElement('span');
      tokenNum.className = 'token-num';
      tokenNum.textContent = formatTokens(item.tokens);
      const tokenBar = document.createElement('progress');
      tokenBar.className = 'token-bar';
      tokenBar.max = maxTokens;
      tokenBar.value = typeof item.tokens === 'number' ? item.tokens : 0;
      tokenWrap.append(tokenNum, tokenBar);
      tokenCell.append(tokenWrap);

      cell(row, formatCost(item.cost_usd));
      cell(row, formatLatency(item.latency_ms));

      const detailCell = row.insertCell();
      if (item.failures && item.failures.length) {
        const failSpan = document.createElement('span');
        failSpan.className = 'failure-text';
        failSpan.textContent = item.failures.join('; ');
        detailCell.append(failSpan);
      } else {
        detailCell.textContent = item.status === 'pass' ? 'OK' : '—';
      }

      const actionCell = row.insertCell();
      const rerunBtn = document.createElement('button');
      rerunBtn.type = 'button';
      rerunBtn.className = 'secondary btn-sm';
      rerunBtn.dataset.evalRunBtn = 'true';
      rerunBtn.textContent = 'Chạy lại';
      rerunBtn.disabled = running;
      rerunBtn.addEventListener('click', () => {
        triggerRun({
          mode: job.mode,
          suite_id: item.suite_id,
          case_ids: [item.case_id],
          write_report: false,
        });
      });
      actionCell.append(rerunBtn);
    }
  }

  async function refreshAll() {
    setStatus('Đang tải dữ liệu…');
    try {
      await Promise.all([loadLatestReport(), loadCatalog(), loadRuns()]);
      setStatus('');
    } catch {
      setStatus('Không tải được dữ liệu eval. Hãy thử lại.');
    }
  }

  byId('login-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    setStatus('Đang đăng nhập…');
    const button = event.currentTarget.querySelector('button');
    button.disabled = true;
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: byId('email').value,
          password: byId('password').value,
        }),
        cache: 'no-store',
      });
      byId('password').value = '';
      if (!response.ok) {
        setStatus('Không đăng nhập được. Kiểm tra tài khoản và mật khẩu.');
        return;
      }
      const session = await response.json();
      if (session.role !== 'admin') {
        setStatus('Tài khoản này không có quyền admin.');
        return;
      }
      accessToken = session.access_token;
      showDashboard(true);
      await refreshAll();
    } catch {
      setStatus('Không kết nối được máy chủ. Hãy thử lại.');
    } finally {
      button.disabled = false;
    }
  });

  byId('tab-overview').addEventListener('click', () => switchTab('overview'));
  byId('tab-monitor').addEventListener('click', () => switchTab('monitor'));
  byId('run-mode').addEventListener('change', () => renderCatalog());
  byId('run-all').addEventListener('click', () => {
    triggerRun({ mode: byId('run-mode').value, write_report: true });
  });
  byId('run-select').addEventListener('change', (event) => {
    selectedJobId = event.target.value;
    activeJobSnapshot = runsList.find((r) => r.job_id === selectedJobId) || null;
    renderMonitor();
    if (
      activeJobSnapshot &&
      (activeJobSnapshot.status === 'queued' || activeJobSnapshot.status === 'running')
    ) {
      ensurePolling();
    } else {
      stopPolling();
    }
  });
  byId('filter-suite').addEventListener('change', () => {
    if (activeJobSnapshot) renderMonitorCases(activeJobSnapshot);
  });
  byId('filter-status').addEventListener('change', () => {
    if (activeJobSnapshot) renderMonitorCases(activeJobSnapshot);
  });
  byId('refresh').addEventListener('click', refreshAll);
  byId('logout').addEventListener('click', () => {
    stopPolling();
    accessToken = null;
    selectedJobId = null;
    activeJobSnapshot = null;
    showDashboard(false);
    byId('report').hidden = true;
    setStatus('Đã đăng xuất khỏi dashboard.');
  });
})();
