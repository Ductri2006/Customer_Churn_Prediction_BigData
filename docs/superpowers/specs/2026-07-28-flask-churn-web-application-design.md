# Thiết kế Web Application dự đoán Customer Churn bằng Flask

Ngày: 2026-07-28  
Trạng thái: Đã được người dùng duyệt qua từng phần

## 1. Mục tiêu

Xây dựng một web application cơ bản phục vụ đồ án Customer Churn Big Data. Ứng dụng dùng Flask, HTML, CSS và JavaScript để:

- Trực quan hóa dữ liệu khách hàng đã được Module A làm sạch.
- Hiển thị kết quả đánh giá Logistic Regression từ Module D.
- Dự đoán trực tiếp khả năng một khách hàng rời dịch vụ.
- Tìm kiếm khách hàng và kết quả dự đoán trong MongoDB.
- Upload CSV khách hàng mới để dự đoán hàng loạt bằng model hiện tại.

Ứng dụng không chạy lại Hadoop hoặc huấn luyện model trong HTTP request. Pipeline A -> B -> C -> D tiếp tục là luồng batch riêng.

## 2. Phạm vi phiên bản đầu

Ứng dụng có năm trang:

1. Trang chủ.
2. Dashboard phân tích.
3. Dự đoán một khách hàng.
4. Tìm kiếm khách hàng.
5. Upload CSV để batch prediction.

Không triển khai đăng nhập, phân quyền, quản lý tài khoản, lịch chạy Hadoop hoặc huấn luyện lại model từ giao diện web.

## 3. Lựa chọn công nghệ

- Backend và web server: Flask.
- Template: Jinja HTML.
- Giao diện: CSS riêng và JavaScript thuần.
- Biểu đồ: Chart.js.
- Serving database: MongoDB, có thể kiểm tra bằng MongoDB Compass.
- Model: Logistic Regression pipeline trong `churn_pipeline.joblib`.
- Batch source of truth: HDFS và các artifact của Concept 1.

Hướng này được chọn thay cho React vì phù hợp với web application cơ bản, dễ chạy bằng một lệnh và dễ giải thích cho người mới học.

## 4. Kiến trúc tổng thể

### 4.1. Luồng batch

```text
CSV gốc
  -> Module A: validation, cleaning, TRAIN/TEST split
  -> HDFS: dữ liệu sạch và dữ liệu batch
  -> Module B: Logistic Regression training
  -> churn_pipeline.joblib + model metadata
  -> Module C: batch prediction trên TEST
  -> Module D: evaluation và final report
  -> MongoDB serving collections
```

### 4.2. Luồng dự đoán trực tiếp

```text
Form khách hàng
  -> Flask validate 19 features
  -> PredictionService dùng model đã nạp
  -> probability + CHURN/STAY + riskLevel
  -> lưu web_predictions
  -> trả kết quả cho giao diện
```

### 4.3. Luồng upload

```text
CSV khách hàng mới
  -> Flask kiểm tra file và schema
  -> validate từng dòng
  -> model predict theo batch
  -> dòng đúng lưu web_predictions
  -> dòng sai đưa vào rejected result
  -> upload_jobs lưu thống kê của lần upload
```

## 5. Ranh giới trách nhiệm

### Flask application

- Render năm trang Jinja.
- Cung cấp JSON API cho dashboard, dự đoán, tìm kiếm và upload.
- Chuyển lỗi nghiệp vụ thành thông báo tiếng Việt và HTTP status phù hợp.
- Không chứa trực tiếp logic xử lý model hoặc câu query MongoDB phức tạp.

### PredictionService

- Nạp model artifact một lần khi ứng dụng khởi động.
- Kiểm tra metadata và thứ tự features.
- Chuyển form hoặc CSV row thành đúng kiểu dữ liệu model yêu cầu.
- Gọi `predict_proba`.
- Dùng threshold trong metadata để phân loại `CHURN` hoặc `STAY`.
- Dùng các ngưỡng hiện tại để phân loại rủi ro:
  - `HIGH`: probability >= 0.70.
  - `MEDIUM`: probability >= 0.40 và < 0.70.
  - `LOW`: probability < 0.40.

### MongoDB repository

- Đóng gói toàn bộ thao tác đọc, ghi và tìm kiếm MongoDB.
- Có InMemoryRepository tương ứng để test không cần MongoDB thật.
- Không trộn dữ liệu dự đoán từ web với báo cáo đánh giá batch.

### Importer

- Import dữ liệu sạch sau Module A vào `cleaned_customers`.
- Import Module C prediction detail vào `prediction_details`.
- Import Module D final report vào `evaluation_reports`.
- Dùng upsert key ổn định để chạy lại không tạo bản ghi trùng.

## 6. Cấu hình runtime

Các biến môi trường:

- `MONGO_URI`, mặc định `mongodb://localhost:27017`.
- `MONGO_DATABASE`, mặc định `customer_churn`.
- `MODEL_PATH`, đường dẫn tới `churn_pipeline.joblib` dùng cho dự đoán web.
- `PORT`, mặc định `5000`.
- `UPLOAD_MAX_MB`, mặc định `10`.
- `UPLOAD_MAX_ROWS`, mặc định `10000`.
- `WEB_ARTIFACT_ROOT`, mặc định `artifacts/web`, dùng để lưu rejected CSV của Upload.

Nếu `MODEL_PATH` chưa được cấu hình hoặc artifact không hợp lệ, dashboard và tìm kiếm vẫn hoạt động. Trang Dự đoán và Upload hiển thị trạng thái chưa sẵn sàng và không làm Flask bị crash.

## 7. MongoDB collections

### 7.1. `cleaned_customers`

Nguồn: dữ liệu hợp lệ sau JT-A1.

Khóa ổn định:

```text
_id = runId:customerID
```

Trường chính:

- `runId`.
- `customerID`.
- Toàn bộ 19 features.
- `Churn` thực tế nếu dữ liệu có nhãn.
- `importedAt`.

Collection này cung cấp tổng khách hàng, số khách hàng thực tế đã rời đi và dữ liệu tìm kiếm đầy đủ. Với Telco CSV hiện tại, tổng hợp dự kiến là 7.043 khách hàng hợp lệ.

### 7.2. `prediction_details`

Nguồn: Module C batch prediction.

Khóa ổn định:

```text
_id = runId:customerID
```

Collection giữ `probability`, `prediction`, `riskLevel`, `modelVersion`, các dimension chính và `featureSnapshot`. Dữ liệu này phục vụ risk distribution và kết quả model trên run đã chọn.

### 7.3. `evaluation_reports`

Nguồn: Module D final report.

Khóa ổn định:

```text
_id = runId
```

Collection chứa confusion matrix, accuracy, precision, recall, F1, service statistics và segment statistics. Các metric chỉ dựa trên tập TEST để giữ đúng phương pháp đánh giá Machine Learning.

### 7.4. `web_predictions`

Nguồn: form dự đoán trực tiếp hoặc file Upload.

Trường chính:

- `requestId` dạng UUID làm `_id`.
- `customerID`.
- `source`: `FORM` hoặc `UPLOAD`.
- `uploadId` nếu nguồn là Upload.
- `modelVersion`.
- `probability` dạng số thực.
- `prediction`: `CHURN` hoặc `STAY`.
- `riskLevel`: `HIGH`, `MEDIUM` hoặc `LOW`.
- `featureSnapshot` dạng document.
- `createdAt`.

Dữ liệu này không được dùng để tính lại accuracy hoặc confusion matrix của Module D.

### 7.5. `upload_jobs`

Trường chính:

- `uploadId` làm `_id`.
- `originalFilename`.
- `modelVersion`.
- `status`: `PROCESSING`, `SUCCESS`, `PARTIAL_SUCCESS` hoặc `FAILED`.
- `totalRows`.
- `successRows`.
- `rejectedRows`.
- `createdAt` và `completedAt`.
- Tóm tắt lý do lỗi theo nhóm.

## 8. Các trang web

### 8.1. Trang chủ `/`

- Thanh điều hướng xanh dương giống ảnh tham khảo.
- Tiêu đề “Hệ thống dự đoán khả năng khách hàng rời đi”.
- Bốn KPI:
  - Tổng khách hàng.
  - Đã rời đi.
  - Còn lại.
  - Tỷ lệ rời đi.
- KPI lấy từ `cleaned_customers`, không dùng số giả trong HTML.
- Khối phân loại rủi ro lấy từ `prediction_details` của run đang chọn và ghi rõ số khách hàng đã được chấm điểm.
- Ba lối tắt tới Dự đoán, Tìm kiếm và Dashboard.

### 8.2. Dashboard `/dashboard`

- Dropdown chọn `runId`.
- KPI model: model version, accuracy, precision, recall và F1.
- Donut chart phân bố Churn thực tế từ `cleaned_customers`.
- Bar chart theo loại hợp đồng.
- Pie hoặc bar chart theo phương thức thanh toán.
- Chart theo InternetService, tenure segment và risk level.
- Confusion matrix hiển thị TP, FP, TN, FN.
- Biểu đồ dùng Chart.js và dữ liệu JSON từ Flask API.

### 8.3. Dự đoán `/prediction`

Form chia thành các nhóm dễ học:

- Nhận diện: `customerID`.
- Cá nhân: `gender`, `SeniorCitizen`, `Partner`, `Dependents`.
- Thời gian và chi phí: `tenure`, `MonthlyCharges`, `TotalCharges`.
- Điện thoại và Internet: `PhoneService`, `MultipleLines`, `InternetService`.
- Dịch vụ bổ sung: `OnlineSecurity`, `OnlineBackup`, `DeviceProtection`, `TechSupport`, `StreamingTV`, `StreamingMovies`.
- Hợp đồng và thanh toán: `Contract`, `PaperlessBilling`, `PaymentMethod`.

Kết quả bên phải hiển thị:

- `CHURN` hoặc `STAY`.
- Xác suất rời đi dạng phần trăm.
- Mức rủi ro.
- Model version.
- Thời điểm dự đoán.
- Giải thích ngắn rằng kết quả là hỗ trợ ra quyết định, không phải kết luận tuyệt đối.

### 8.4. Tìm kiếm `/search`

Bộ lọc:

- `customerID`.
- PaymentMethod.
- InternetService.
- Contract.
- Churn thực tế.
- Prediction.
- Risk level.
- Nguồn dữ liệu batch hoặc web.

Trang tìm kiếm lấy khách hàng từ `cleaned_customers` và ghép prediction của run được chọn nếu tồn tại. Khách hàng chưa được chấm điểm hiển thị “Chưa có dự đoán” thay vì bị loại khỏi kết quả.

### 8.5. Upload `/upload`

- Chỉ nhận file `.csv`.
- Hiển thị model version đang dùng.
- Không chạy lại Module A, Hadoop hoặc Module B training.
- Dự đoán hàng loạt bằng model hiện tại.
- Hiển thị total, success và rejected.
- Cho phép tải file CSV rejected để người dùng sửa.

## 9. HTTP API

Các API hiện có được giữ tương thích:

- `GET /api/runs`.
- `GET /api/runs/<run_id>/summary`.
- `GET /api/runs/<run_id>/customers`.
- `GET /api/runs/<run_id>/customers.csv`.

API mới:

- `GET /api/overview?runId=<id>`: KPI trang chủ.
- `GET /api/dashboard?runId=<id>`: payload biểu đồ và metric.
- `POST /api/predict`: dự đoán một khách hàng.
- `POST /api/upload`: upload và batch prediction.
- `GET /api/uploads/<upload_id>`: trạng thái và thống kê upload.
- `GET /api/uploads/<upload_id>/rejected.csv`: tải dòng lỗi.
- `GET /api/search`: tìm kiếm khách hàng trên các collection serving.

JSON lỗi có cấu trúc thống nhất:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Dữ liệu khách hàng chưa hợp lệ",
    "fields": {
      "tenure": "Phải là số không âm"
    }
  }
}
```

## 10. Validation và prediction

- Form và CSV đều dùng cùng một validation service.
- Numeric fields phải chuyển được thành số và không nhận giá trị vô hạn.
- `tenure`, `MonthlyCharges` và `TotalCharges` không âm.
- Categorical fields được kiểm tra theo contract của Telco dataset.
- Thứ tự model input luôn lấy từ `FEATURE_COLUMNS`, không dựa vào thứ tự field trong form hoặc CSV.
- `customerID` bắt buộc để lưu và tìm kiếm prediction.
- Chỉ ghi MongoDB sau khi validation và `predict_proba` thành công.

## 11. Xử lý lỗi

- Model thiếu hoặc hỏng: prediction API trả `503 MODEL_UNAVAILABLE`.
- MongoDB unavailable: repository chuyển lỗi thành `503 DATABASE_UNAVAILABLE`.
- Form không hợp lệ: trả `400 VALIDATION_ERROR` và lỗi theo từng field.
- File sai extension hoặc quá dung lượng: từ chối trước khi đọc nội dung.
- CSV thiếu cột bắt buộc: từ chối toàn file.
- CSV có dòng sai: dòng đúng vẫn được dự đoán, dòng sai đi vào rejected result.
- Không ghi đè batch report hoặc prediction của run cũ.
- Template có loading, empty và error state để không để vùng giao diện trống khó hiểu.

## 12. Giao diện

Phong cách đã chọn là phương án A, bám sát ảnh tham khảo:

- Thanh navigation xanh dương ở đầu trang.
- Nền sáng và container rộng ở giữa.
- KPI dùng bốn màu xanh dương, đỏ, xanh lá và vàng.
- Panel có tiêu đề màu xanh dương.
- Form dùng bố cục hai cột trên desktop.
- Dashboard dùng card biểu đồ hai cột.
- Search dùng bộ lọc phía trên và bảng phía dưới.
- Upload dùng hai panel: chọn file và thống kê hiện tại.

Ứng dụng vẫn phải responsive:

- Navigation thu gọn trên mobile.
- KPI chuyển từ bốn cột thành hai rồi một cột.
- Form và chart chuyển thành một cột.
- Bảng cho phép cuộn ngang.
- Focus state và contrast phải đủ rõ cho bàn phím và người thị lực kém.

## 13. Kiểm thử

### Unit test

- Chuyển form thành đúng 19 model features.
- Validation numeric và categorical fields.
- Model threshold và `CHURN/STAY`.
- Risk boundaries 0.40 và 0.70.
- MongoDB document mapping cho năm collections.
- Tổng hợp KPI và dashboard payload.

### Integration test

- Năm page route trả HTML thành công.
- Prediction API với fake model.
- Prediction thành công được lưu đúng một document.
- Prediction thất bại không ghi MongoDB.
- Upload CSV hợp lệ.
- Upload thiếu cột.
- Upload có cả dòng đúng và dòng lỗi.
- Search kết hợp cleaned customer và prediction.
- Các API hiện tại vẫn tương thích.

### Regression và browser verification

- Chạy toàn bộ test hiện tại của Module A, B, C, D và serving.
- Chạy `compileall` và `git diff --check`.
- Smoke test với MongoDB local.
- Kiểm tra desktop và mobile trong browser.
- Kiểm tra navigation, form submit, chart, search và upload flow.

## 14. Bảo vệ dữ liệu và giới hạn

- Tên file upload không được dùng trực tiếp làm đường dẫn lưu.
- Không thực thi nội dung file upload.
- Không cho người dùng truyền đường dẫn model qua HTTP.
- Giới hạn kích thước và số dòng upload để tránh làm treo Flask.
- Không bật Flask debug mode trong lệnh chạy chính.
- Không lưu password hoặc secret vào repository.

## 15. Tiêu chí hoàn thành

- Có đủ năm trang và navigation hoạt động.
- Giao diện bám sát ảnh mẫu đã được chọn.
- Tất cả số liệu trên web đến từ MongoDB hoặc model thật, không hard-code KPI giả.
- Dự đoán một khách hàng trả probability, prediction và risk level.
- Kết quả form và upload được lưu riêng trong `web_predictions`.
- Upload xử lý được partial success và cung cấp rejected CSV.
- Dashboard giữ đúng metric của tập TEST.
- Trang chủ hiển thị đủ thống kê dữ liệu sạch từ `cleaned_customers`.
- MongoDB Compass nhìn thấy đầy đủ các collection serving.
- Test mới và toàn bộ test cũ đều vượt qua.
