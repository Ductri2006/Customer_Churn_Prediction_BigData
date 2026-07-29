(function (window, document) {
  "use strict";

  async function fetchJson(url, options) {
    var requestOptions = Object.assign({}, options || {});
    requestOptions.headers = Object.assign({ Accept: "application/json" }, requestOptions.headers || {});
    var response;
    try {
      response = await window.fetch(url, requestOptions);
    } catch (networkError) {
      var unavailable = new Error("Không thể kết nối tới máy chủ.");
      unavailable.code = "NETWORK_ERROR";
      throw unavailable;
    }
    var body = null;
    try { body = await response.json(); } catch (parseError) { body = null; }
    if (!response.ok) {
      var apiError = body && body.error ? body.error : {};
      var error = new Error(apiError.message || "Yêu cầu không thành công.");
      error.code = apiError.code || "HTTP_ERROR";
      error.fields = apiError.fields || {};
      error.status = response.status;
      throw error;
    }
    return body || {};
  }

  function number(value, fallback) {
    var parsed = Number(value);
    if (!Number.isFinite(parsed)) return fallback === undefined ? "0" : fallback;
    return new Intl.NumberFormat("vi-VN").format(parsed);
  }

  function percent(value) {
    if (value === null || value === undefined || value === "") return "-";
    var parsed = Number(value);
    return Number.isFinite(parsed) ? (parsed * 100).toFixed(1) + "%" : "-";
  }

  function dateTime(value) {
    if (!value) return "-";
    var date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return new Intl.DateTimeFormat("vi-VN", {
      timeZone: "Asia/Ho_Chi_Minh",
      dateStyle: "short",
      timeStyle: "medium"
    }).format(date);
  }

  function runLabel(item) {
    var run = item || {};
    return "Lần chạy: " + String(run.runId || "không tên");
  }

  function setText(elementOrId, value) {
    var element = typeof elementOrId === "string" ? document.getElementById(elementOrId) : elementOrId;
    if (element) element.textContent = value === null || value === undefined ? "" : String(value);
    return element;
  }

  function setupNavigation() {
    var toggle = document.querySelector(".nav-toggle");
    var links = document.querySelector(".nav-links");
    if (!toggle || !links) return;
    toggle.addEventListener("click", function () {
      var open = links.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  setupNavigation();
  window.ChurnApp = { fetchJson: fetchJson, number: number, percent: percent, dateTime: dateTime, runLabel: runLabel, setText: setText, setupNavigation: setupNavigation };
})(window, document);
