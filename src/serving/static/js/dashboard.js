(function (window, document) {
  "use strict";
  var app = window.ChurnApp;
  var select = document.getElementById("run-select");
  var status = document.getElementById("dashboard-status");
  var errorPanel = document.getElementById("dashboard-error");
  var charts = {};
  var requestSequence = 0;
  var activeRequest = null;
  var palette = ["#1677ee", "#16b8d4", "#f5b700", "#198754", "#dc3545", "#7b61ff"];
  var labels = { "Month-to-month": "Theo tháng", "One year": "Một năm", "Two year": "Hai năm", "Electronic check": "Séc điện tử", "Mailed check": "Séc giấy", "Bank transfer (automatic)": "Chuyển khoản tự động", "Credit card (automatic)": "Thẻ tín dụng tự động", HIGH: "Cao", MEDIUM: "Trung bình", LOW: "Thấp" };

  function destroyCharts() { Object.keys(charts).forEach(function (key) { if (charts[key] && typeof charts[key].destroy === "function") charts[key].destroy(); }); charts = {}; }
  function showError(message) { errorPanel.textContent = message; errorPanel.hidden = false; }
  function translated(value) { return labels[value] || value || "Chưa xác định"; }
  function rowsFor(data) { return Array.isArray(data) ? data : []; }
  function createChart(id, config) {
    var canvas = document.getElementById(id);
    if (!canvas || !window.Chart) return;
    if (charts[id] && typeof charts[id].destroy === "function") charts[id].destroy();
    charts[id] = new window.Chart(canvas.getContext("2d"), config);
  }
  function displayNumber(value) { return value === null || value === undefined || value === "" ? "-" : app.number(value); }
  function chartOptions() { return { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { usePointStyle: true, padding: 18 } } } }; }
  function renderCharts(data) {
    if (!window.Chart) { showError("Không tìm thấy Chart.js. Vui lòng tải lại trang hoặc kiểm tra kết nối."); return; }
    var overview = data.overview || {};
    var report = data.report || {};
    var service = report.serviceStatistics && report.serviceStatistics.statistics || {};
    var riskCounts = overview.riskCounts || {};
    var isPrediction = overview.churnBasis === "prediction";
    app.setText("churn-chart-eyebrow", isPrediction ? "CHURN DỰ ĐOÁN" : "CHURN THỰC TẾ");
    app.setText("churn-chart-title", isPrediction ? "Dự đoán ở lại và rời đi" : "Ở lại và rời đi");
    var churnLabels = ["Ở lại", "Rời đi"];
    createChart("churn-chart", { type: "doughnut", data: { labels: churnLabels, datasets: [{ data: [overview.actualStayed || 0, overview.actualChurned || 0], backgroundColor: ["#9bc5f8", "#dc3545"], borderWidth: 0 }] }, options: chartOptions() });
    ["Contract", "PaymentMethod"].forEach(function (dimension) {
      var rows = rowsFor(service[dimension]);
      createChart(dimension === "Contract" ? "contract-chart" : "payment-chart", { type: "bar", data: { labels: rows.map(function (row) { return translated(row.category); }), datasets: [{ label: "Tỷ lệ rời đi", data: rows.map(function (row) { return Number(row.churnRate || 0) * 100; }), backgroundColor: palette, borderRadius: 5 }] }, options: Object.assign(chartOptions(), { scales: { y: { beginAtZero: true, ticks: { callback: function (value) { return value + "%"; } } } } }) });
    });
    createChart("risk-chart", { type: "bar", data: { labels: ["Cao", "Trung bình", "Thấp"], datasets: [{ label: "Khách hàng", data: [riskCounts.HIGH || 0, riskCounts.MEDIUM || 0, riskCounts.LOW || 0], backgroundColor: ["#dc3545", "#f5b700", "#198754"], borderRadius: 5 }] }, options: Object.assign(chartOptions(), { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }) });
  }
  function renderMetrics(data) {
    var evaluation = data.evaluation || {};
    var metrics = evaluation.metrics || {};
    app.setText("model-version", (data.report && data.report.modelVersion) || "-");
    ["accuracy", "precision", "recall", "f1"].forEach(function (key) { app.setText("metric-" + key, app.percent(metrics[key])); });
    var matrix = evaluation.confusionMatrix || {};
    var matrixValues = {
      tp: matrix.TP !== undefined ? matrix.TP : matrix.tp,
      fp: matrix.FP !== undefined ? matrix.FP : matrix.fp,
      tn: matrix.TN !== undefined ? matrix.TN : matrix.tn,
      fn: matrix.FN !== undefined ? matrix.FN : matrix.fn
    };
    ["tp", "fp", "tn", "fn"].forEach(function (key) { app.setText("cm-" + key, displayNumber(matrixValues[key])); });
  }
  async function load(runId) {
    var sequence = ++requestSequence;
    if (activeRequest && typeof activeRequest.abort === "function") activeRequest.abort();
    activeRequest = typeof window.AbortController === "function" ? new window.AbortController() : null;
    destroyCharts(); errorPanel.hidden = true; app.setText(status, "Đang tải báo cáo...");
    try {
      var url = "/api/dashboard" + (runId ? "?runId=" + encodeURIComponent(runId) : "");
      var options = activeRequest ? { signal: activeRequest.signal } : undefined;
      var data = await app.fetchJson(url, options);
      if (sequence !== requestSequence) return;
      renderMetrics(data); renderCharts(data); app.setText(status, "Đã cập nhật lúc " + new Date().toLocaleTimeString("vi-VN"));
    } catch (error) {
      if (sequence !== requestSequence || error.name === "AbortError") return;
      showError(error.message || "Không thể tải dashboard."); app.setText(status, "Chưa thể tải báo cáo.");
    } finally {
      if (sequence === requestSequence) activeRequest = null;
    }
  }
  function fillRuns(items, selected) { while (select.firstChild) select.removeChild(select.firstChild); (Array.isArray(items) ? items : []).forEach(function (item) { var option = document.createElement("option"); option.value = String(item.runId || ""); option.textContent = String(item.runId || "Run không tên"); select.appendChild(option); }); if (select.options.length) select.value = Array.prototype.some.call(select.options, function (option) { return option.value === selected; }) ? selected : select.options[0].value; }
  async function init() { try { var response = await app.fetchJson("/api/runs"); fillRuns(response.items, new URLSearchParams(window.location.search).get("runId") || ""); await load(select.value); } catch (error) { showError(error.message || "Không thể tải danh sách run."); } }
  if (!app || !select) return;
  select.addEventListener("change", function () { load(select.value); });
  init();
})(window, document);
