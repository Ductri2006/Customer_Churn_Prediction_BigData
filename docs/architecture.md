# Concept 1 architecture

The complete project flow is available as an editable vector diagram:
[`concept1_full_project_detailed.svg`](diagrams/concept1_full_project_detailed.svg).

## Storage-neutral system

```mermaid
flowchart LR
  CSV[New CSV] --> Inspect[Schema inspection]
  Inspect -->|Unlabeled| Predict[Prediction only]
  Inspect -->|Real Churn labels| A[Module A: validate, clean, 80/20 split]
  A --> Candidate[Module B: 56/14/10 from A TRAIN]
  Candidate --> Gate{Quality gate}
  Gate -->|Pass| Promote[Append PROMOTED event]
  Gate -->|Fail| Reject[Append REJECTED event]
  Promote --> Predict
  Reject --> Active[Keep previous active model]
  Active --> Predict
  Predict --> Report[Module D reporting]
  DFS[(StorageBackend)] --- CSV
  DFS --- Report
```

`StorageBackend` dùng `LocalFilesystemStorage` làm DFS của đồ án. Backend này
chạy trên một máy, nhưng vẫn giữ đúng hợp đồng staging, `_SUCCESS`, publish
bất biến và đường dẫn logic của Concept 1.

## Local Concept 1 execution

```mermaid
flowchart LR
  S[(Storage)] --> IF[InputFormat / iterator]
  IF --> M1[M1 concurrent mapper task]
  IF --> M2[M2 concurrent mapper task]
  IF --> M3[M3 concurrent mapper task]
  M1 --> R1[Own bounded RAM]
  M2 --> R2[Own bounded RAM]
  M3 --> R3[Own bounded RAM]
  R1 --> PC[Partition + optional Combiner]
  R2 --> PC
  R3 --> PC
  PC --> SP[(Sorted spill regions)]
  SP --> MG[Stable merge / grouped iterator]
  MG --> RD[Streaming Reducer]
  RD --> O[(Storage + _SUCCESS)]
```

The RAM buffer is capped by both record and byte count. It is temporary map
output, not the final storage layer. Khi đầy, buffer được sort và spill xuống
vùng tạm của riêng job trước khi reducer đọc bằng iterator.

## Automated learning contract

This is batch retraining, not online learning. Module A first creates the stable
80% TRAIN / 20% final TEST boundary using `SHA256(customerID) % 100`. Module B
stratifies only A's TRAIN side into 70% training, 17.5% validation and 12.5%
promotion evaluation. The project-wide target therefore remains
56%/14%/10%/20%, without leaking the final test set into fitting or promotion.
Validation selects the threshold; only promotion evaluation controls promotion;
final test is report only. A run pins one `modelVersion` before prediction.

Detailed module diagrams are in `docs/diagrams/`.
