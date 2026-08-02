# DFS storage của đồ án

All durable paths are represented by `StorageLocation(backend_name,
logical_path, uri)`. Workers use a `StagingArea` with a local materialization,
then publish only after `_SUCCESS` exists.

## LocalFilesystemStorage

Đây là implementation DFS duy nhất của đồ án và chạy trên một máy để giảm tài
nguyên. Tất cả path bị giới hạn dưới một root cấu hình; mỗi dataset/run là bất
biến; staging tách riêng theo job; chỉ directory có `_SUCCESS` mới được publish
bằng rename nguyên tử. Module B vẫn giữ cơ chế backup phục hồi khi thay model
theo hợp đồng legacy.

Không có backend cụm từ xa. Khái niệm DFS trong sơ đồ là ranh giới lưu trữ dùng
chung cho các module, không phải tên của một sản phẩm cụ thể.
