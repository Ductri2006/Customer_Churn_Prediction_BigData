(function (window, document) {
  "use strict";

  var form = document.getElementById("prediction-form");
  if (!form || !window.ChurnApp) return;

  var fields = Array.prototype.slice.call(form.querySelectorAll("[name]"));
  var result = document.getElementById("prediction-result");
  var status = document.getElementById("prediction-status");

  function clearFieldErrors() {
    fields.forEach(function (field) {
      var errorElement = document.getElementById("error-" + field.name);
      window.ChurnApp.setText(errorElement, "");
      field.removeAttribute("aria-invalid");
    });
  }

  function showFieldErrors(errorFields) {
    Object.keys(errorFields || {}).forEach(function (name) {
      var field = form.elements.namedItem(name);
      var errorElement = document.getElementById("error-" + name);
      if (errorElement) window.ChurnApp.setText(errorElement, errorFields[name]);
      if (field) field.setAttribute("aria-invalid", "true");
    });
  }

  function renderResult(data) {
    window.ChurnApp.setText("result-prediction", data.prediction);
    window.ChurnApp.setText("result-probability", window.ChurnApp.percent(data.probability));
    window.ChurnApp.setText("result-risk", data.riskLevel);
    window.ChurnApp.setText("result-model-version", data.modelVersion);
    window.ChurnApp.setText("result-created-at", window.ChurnApp.dateTime(data.createdAt));
    var resultTone = data.prediction === "CHURN" ? "result-danger" : "result-success";
    result.classList.remove("result-danger", "result-success");
    result.classList.add(resultTone);
    result.hidden = false;
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    clearFieldErrors();
    result.hidden = true;
    window.ChurnApp.setText(status, "Đang dự đoán...");
    var payload = Object.fromEntries(new FormData(form).entries());
    try {
      var data = await window.ChurnApp.fetchJson("/api/predict", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      renderResult(data);
      window.ChurnApp.setText(status, "Đã hoàn tất dự đoán.");
    } catch (error) {
      showFieldErrors(error.fields);
      window.ChurnApp.setText(status, error.message || "Không thể dự đoán.");
    }
  });
})(window, document);
