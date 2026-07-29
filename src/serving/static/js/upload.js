(function (window, document) {
  "use strict";
  var app = window.ChurnApp;
  var form = document.getElementById("upload-form");
  var input = document.getElementById("upload-file");
  var submit = document.getElementById("upload-submit");
  var status = document.getElementById("upload-status");
  var errorPanel = document.getElementById("upload-error");
  var result = document.getElementById("upload-result");
  var download = document.getElementById("rejected-download");

  function text(id, value) { var node = document.getElementById(id); if (node) node.textContent = String(value === null || value === undefined ? "-" : value); }
  function showError(error) { errorPanel.textContent = error && error.message ? error.message : "Khong the upload tep tin."; errorPanel.hidden = false; }
  async function upload() {
    errorPanel.hidden = true;
    if (!input.files.length) return;
    submit.disabled = true;
    app.setText(status, "Dang xu ly...");
    var body = new FormData(); body.append("file", input.files[0]);
    try {
      var payload = await app.fetchJson("/api/upload", { method: "POST", body: body });
      result.hidden = false;
      text("upload-total", payload.totalRows); text("upload-success", payload.successRows); text("upload-rejected", payload.rejectedRows); text("upload-model-version", payload.modelVersion || "-");
      if (payload.rejectedUrl) { download.href = payload.rejectedUrl; download.hidden = false; } else { download.hidden = true; download.removeAttribute("href"); }
      app.setText(status, payload.status || "Da hoan tat");
      if (payload.runId) {
        app.setText(status, "Đã phân tích xong. Đang mở dashboard của file vừa upload...");
        window.setTimeout(function () {
          window.location.href = "/dashboard?runId=" + encodeURIComponent(payload.runId);
        }, 500);
      }
    } catch (error) { showError(error); app.setText(status, "Upload that bai."); }
    submit.disabled = false;
  }
  if (!app || !form || !input) return;
  form.addEventListener("submit", function (event) { event.preventDefault(); upload(); });
})(window, document);
