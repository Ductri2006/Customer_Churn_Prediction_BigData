# Module D - Thống kê và báo cáo

Module D đọc `prediction_detail.csv` của Module C. Mỗi dòng có `prediction`, `actual`, `riskLevel`, `Contract`, `InternetService`, `PaymentMethod` và `tenure`.

## Bốn job

- **JT-D1 Evaluation:** tạo TP/FP/TN/FN, accuracy, precision, recall và F1. Nếu toàn bộ `actual` rỗng, report có `status = N/A` thay vì chia cho 0.
- **JT-D2 Service Statistics:** tính `total`, `churn`, `churnRate` theo Contract, InternetService và PaymentMethod.
- **JT-D3 Segment Statistics:** chia tenure thành `0-12`, `13-24`, `25-48`, `49+`; đồng thời thống kê theo riskLevel.
- **JT-D4 Final Report:** chỉ chạy sau khi D1, D2, D3 hoàn tất; kiểm tra cùng `runId` và `modelVersion` rồi ghép final report.

## Chạy trên DFS local

```powershell
python -m src.module_d.run `
  --input .runtime/runs/demo/module-c/details/prediction_detail.csv `
  --output-root .runtime/runs `
  --run-id demo `
  --model-version model-v1
```

D1-D3 chạy song song trên máy local. Dữ liệu trung gian dùng bounded RAM/spill
tạm; D4 chỉ publish các report đã hợp nhất và `_SUCCESS` vào DFS local.
