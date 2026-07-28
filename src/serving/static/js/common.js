(function (window) {
  "use strict";

  // Hàm dùng chung giúp mọi lời gọi API có cùng cách đọc JSON và báo lỗi.
  async function fetchJson(url, options) {
    var requestOptions = Object.assign({}, options || {});
    requestOptions.headers = Object.assign(
      { Accept: "application/json" },
      requestOptions.headers || {}
    );
    var response = await window.fetch(url, requestOptions);
    var body = null;
    try {
      body = await response.json();
    } catch (error) {
      body = null;
    }
    if (!response.ok) {
      var apiError = body && body.error ? body.error : {};
      var error = new Error(apiError.message || "Không thể gọi API");
      error.code = apiError.code || "HTTP_ERROR";
      error.fields = apiError.fields || {};
      error.status = response.status;
      throw error;
    }
    return body;
  }

  // Đổi một giá trị thành số an toàn để giao diện không hiện NaN.
  function number(value, fallback) {
    var parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : (fallback === undefined ? 0 : fallback);
  }

  function percent(value) {
    var parsed = Number(value);
    return Number.isFinite(parsed) ? (parsed * 100).toFixed(1) + "%" : "-";
  }

  // Chỉ dùng textContent để dữ liệu từ máy chủ không thể chèn HTML vào trang.
  function setText(elementOrId, value) {
    var element = typeof elementOrId === "string"
      ? document.getElementById(elementOrId)
      : elementOrId;
    if (element) {
      element.textContent = value === null || value === undefined ? "" : String(value);
    }
    return element;
  }

  window.ChurnApp = {
    fetchJson: fetchJson,
    number: number,
    percent: percent,
    setText: setText
  };
})(window);
