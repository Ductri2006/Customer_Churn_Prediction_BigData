(function (window, document) {
  "use strict";
  var app = window.ChurnApp;
  var form = document.getElementById("search-form");
  var select = document.getElementById("run-select");
  var results = document.getElementById("search-results");
  var status = document.getElementById("search-status");
  var errorPanel = document.getElementById("search-error");
  var count = document.getElementById("results-count");
  var pageLabel = document.getElementById("page-label");
  var previous = document.getElementById("prev-page");
  var next = document.getElementById("next-page");
  var exportLink = document.getElementById("export-link");
  var pageSize = 25;
  var page = 1;
  var items = [];
  var runId = "";

  function showError(error) { errorPanel.textContent = error && error.message ? error.message : "Không thể tìm kiếm."; errorPanel.hidden = false; }
  function clearResults() { while (results.firstChild) results.removeChild(results.firstChild); }
  function cell(value, className, field) { var element = document.createElement("td"); var emptyLabel = field === "prediction" ? "Chưa có dự đoán" : field === "riskLevel" ? "Chưa phân loại" : "-"; element.textContent = value === null || value === undefined || value === "" ? emptyLabel : String(value); if (className) element.className = className; return element; }
  function renderPage() {
    clearResults();
    var start = (page - 1) * pageSize;
    items.slice(start, start + pageSize).forEach(function (row) {
      var tr = document.createElement("tr");
      tr.appendChild(cell(row.customerID)); tr.appendChild(cell(row.Churn)); tr.appendChild(cell(row.prediction, "", "prediction"));
      var risk = cell(row.riskLevel, "risk-cell", "riskLevel"); if (row.riskLevel) { var badge = document.createElement("span"); badge.className = "risk-badge " + String(row.riskLevel).toLowerCase(); badge.textContent = String(row.riskLevel); risk.textContent = ""; risk.appendChild(badge); } tr.appendChild(risk);
      tr.appendChild(cell(row.Contract)); tr.appendChild(cell(row.InternetService)); tr.appendChild(cell(row.PaymentMethod)); results.appendChild(tr);
    });
    if (!items.length) { var empty = document.createElement("tr"); var message = document.createElement("td"); message.colSpan = 7; message.className = "empty-cell"; message.textContent = "Không tìm thấy khách hàng phù hợp."; empty.appendChild(message); results.appendChild(empty); }
    var pages = Math.max(1, Math.ceil(items.length / pageSize));
    app.setText(count, app.number(items.length) + " kết quả"); app.setText(pageLabel, "Trang " + page + " / " + pages); previous.disabled = page <= 1; next.disabled = page >= pages;
  }
  function queryParams() { var params = new URLSearchParams(new FormData(form)); if (runId) params.set("runId", runId); return params; }
  function updateExport(params) { if (!exportLink || !runId) return; var legacy = new URLSearchParams(params); legacy.delete("Churn"); exportLink.href = "/api/runs/" + encodeURIComponent(runId) + "/customers.csv?" + legacy.toString(); }
  async function search() { errorPanel.hidden = true; app.setText(status, "Đang tìm kiếm..."); var params = queryParams(); updateExport(params); try { var payload = await app.fetchJson("/api/search?" + params.toString()); items = Array.isArray(payload.items) ? payload.items.slice(0, 1000) : []; page = 1; renderPage(); app.setText(status, "Đã tìm thấy " + app.number(items.length) + " khách hàng."); } catch (error) { items = []; renderPage(); showError(error); app.setText(status, "Chưa thể tải kết quả."); } }
  function fillRuns(values, selected) { while (select.firstChild) select.removeChild(select.firstChild); (Array.isArray(values) ? values : []).forEach(function (item) { var option = document.createElement("option"); option.value = String(item.runId || ""); option.textContent = String(item.runId || "Run không tên"); select.appendChild(option); }); if (select.options.length) { select.value = Array.prototype.some.call(select.options, function (option) { return option.value === selected; }) ? selected : select.options[0].value; runId = select.value; } }
  async function init() { try { var response = await app.fetchJson("/api/runs"); fillRuns(response.items, new URLSearchParams(window.location.search).get("runId") || ""); if (runId) await search(); } catch (error) { showError(error); } }
  if (!app || !form || !select || !results) return;
  form.addEventListener("submit", function (event) { event.preventDefault(); search(); });
  select.addEventListener("change", function () { runId = select.value; search(); });
  previous.addEventListener("click", function () { if (page > 1) { page -= 1; renderPage(); } }); next.addEventListener("click", function () { if (page < Math.ceil(items.length / pageSize)) { page += 1; renderPage(); } });
  init();
})(window, document);
