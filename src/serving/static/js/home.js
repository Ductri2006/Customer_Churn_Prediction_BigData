(function (window, document) {
  "use strict";
  var app = window.ChurnApp;
  var select = document.getElementById("run-select");
  var status = document.getElementById("home-status");
  var errorPanel = document.getElementById("home-error");

  function showError(error) {
    if (!errorPanel) return;
    errorPanel.textContent = error && error.message ? error.message : "Không thể tải dữ liệu tổng quan.";
    errorPanel.hidden = false;
  }

  function fillRuns(items, selected) {
    if (!select) return;
    while (select.firstChild) select.removeChild(select.firstChild);
    var rows = Array.isArray(items) ? items : [];
    if (!rows.length) {
      var empty = document.createElement("option");
      empty.value = ""; empty.textContent = "Chưa có run dữ liệu"; select.appendChild(empty); return;
    }
    rows.forEach(function (item) {
      var option = document.createElement("option");
      option.value = String(item.runId || "");
      option.textContent = String(item.runId || "Run không tên");
      select.appendChild(option);
    });
    select.value = rows.some(function (item) { return String(item.runId) === selected; }) ? selected : String(rows[0].runId || "");
  }

  function renderOverview(data) {
    var values = data || {};
    ["totalCustomers", "actualChurned", "actualStayed"].forEach(function (key) {
      app.setText(document.querySelector('[data-kpi="' + key + '"]'), app.number(values[key]));
    });
    app.setText(document.querySelector('[data-kpi="actualChurnRate"]'), app.percent(values.actualChurnRate));
    var counts = values.riskCounts || {};
    ["HIGH", "MEDIUM", "LOW"].forEach(function (level) {
      app.setText(document.querySelector('[data-risk="' + level + '"]'), app.number(counts[level]));
    });
    app.setText(document.querySelector("[data-risk-scored]"), "Đã chấm điểm: " + app.number(values.scoredCustomers));
  }

  async function load(runId) {
    errorPanel.hidden = true;
    app.setText(status, "Đang tải tổng quan...");
    try {
      var url = "/api/overview" + (runId ? "?runId=" + encodeURIComponent(runId) : "");
      renderOverview(await app.fetchJson(url));
      app.setText(status, "Đã cập nhật lúc " + new Date().toLocaleTimeString("vi-VN"));
    } catch (error) {
      showError(error);
      app.setText(status, "Chưa thể tải tổng quan.");
    }
  }

  async function init() {
    try {
      var response = await app.fetchJson("/api/runs");
      var requested = new URLSearchParams(window.location.search).get("runId") || "";
      fillRuns(response.items, requested);
      await load(select ? select.value : requested);
    } catch (error) { showError(error); app.setText(status, "Chưa thể tải danh sách run."); }
  }

  if (!app || !select) return;
  select.addEventListener("change", function () { load(select.value); });
  init();
})(window, document);
