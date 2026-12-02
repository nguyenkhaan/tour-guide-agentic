(() => {
  let accessToken = null;
  const byId = (id) => document.getElementById(id);
  const status = (message) => { byId('status').textContent = message; };
  const showDashboard = (visible) => { byId('dashboard').hidden = !visible; byId('login-panel').hidden = visible; };
  const cell = (row, text, className) => { const node = row.insertCell(); node.textContent = text; if (className) node.className = className; return node; };
  const formatMetric = (name, value) => name.replaceAll('_', ' ') + ': ' + (typeof value === 'number' ? Number(value.toFixed(3)).toLocaleString('vi-VN') : value);
  async function refresh() {
    status('Đang tải kết quả…');
    try {
      const response = await fetch('/api/admin/evals/latest', { headers: { Authorization: 'Bearer ' + accessToken }, cache: 'no-store' });
      if (response.status === 401 || response.status === 403) { accessToken = null; showDashboard(false); status(response.status === 403 ? 'Tài khoản này không có quyền admin.' : 'Phiên đã hết hạn. Vui lòng đăng nhập lại.'); return; }
      if (!response.ok) throw new Error();
      const report = await response.json();
      byId('empty').hidden = Boolean(report.finished_at);
      byId('report').hidden = !report.finished_at;
      if (report.finished_at) {
        byId('passed').textContent = report.cases_passed.toLocaleString('vi-VN');
        byId('failed').textContent = (report.cases_total - report.cases_passed).toLocaleString('vi-VN');
        byId('mode').textContent = report.mode === 'live' ? 'Live' : 'Offline';
        byId('finished').textContent = 'Hoàn tất: ' + new Date(report.finished_at).toLocaleString('vi-VN');
        byId('suite-count').textContent = report.suites.length + ' suite';
        const body = byId('suites'); body.replaceChildren();
        for (const suite of report.suites) {
          const row = body.insertRow();
          const title = row.insertCell();
          const strong = document.createElement('span'); strong.className = 'suite-title'; strong.textContent = suite.uc + ' · ' + suite.title; title.append(strong);
          const id = document.createElement('span'); id.className = 'suite-id'; id.textContent = suite.suite_id; title.append(id);
          const badge = document.createElement('span'); badge.className = 'pill ' + suite.status; badge.textContent = ({ passed: 'Đạt', failed: 'Trượt', not_ready: 'Chưa sẵn sàng', skipped: 'Bỏ qua' })[suite.status] || suite.status; row.insertCell().append(badge);
          cell(row, suite.metrics.case_count == null ? '—' : `${suite.metrics.passed ?? 0}/${suite.metrics.case_count - (suite.metrics.passed ?? 0)}`);
          const metric = Object.entries(suite.metrics).find(([name]) => !['case_count', 'passed'].includes(name));
          cell(row, metric ? formatMetric(...metric) : 'Chưa có chỉ số');
        }
      }
      status('');
    } catch { status('Không tải được kết quả eval. Hãy thử lại.'); }
  }
  byId('login-form').addEventListener('submit', async (event) => {
    event.preventDefault(); status('Đang đăng nhập…');
    const button = event.currentTarget.querySelector('button'); button.disabled = true;
    try {
      const response = await fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: byId('email').value, password: byId('password').value }), cache: 'no-store' });
      byId('password').value = '';
      if (!response.ok) { status('Không đăng nhập được. Kiểm tra tài khoản và mật khẩu.'); return; }
      const session = await response.json();
      if (session.role !== 'admin') { status('Tài khoản này không có quyền admin.'); return; }
      accessToken = session.access_token; showDashboard(true); await refresh();
    } catch { status('Không kết nối được máy chủ. Hãy thử lại.'); }
    finally { button.disabled = false; }
  });
  byId('refresh').addEventListener('click', refresh);
  byId('logout').addEventListener('click', () => { accessToken = null; showDashboard(false); byId('report').hidden = true; status('Đã đăng xuất khỏi dashboard.'); });
})();
