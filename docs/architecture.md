# Concept 1 architecture

The complete project flow is available as an editable vector diagram:
[`concept1_full_project_detailed.svg`](diagrams/concept1_full_project_detailed.svg).

## Storage-neutral system

```mermaid
flowchart LR
  CSV[New CSV] --> Inspect[Schema inspection]
  Inspect -->|Unlabeled| Predict[Prediction only]
  Inspect -->|Real Churn labels| Candidate[Batch candidate training]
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
  IF --> M1[Mapper 1]
  IF --> M2[Mapper 2]
  M1 --> R1[Bounded RAM]
  M2 --> R2[Bounded RAM]
  R1 --> PC[Partition + optional Combiner]
  R2 --> PC
  PC --> SP[(Sorted spill regions)]
  SP --> MG[Stable merge / grouped iterator]
  MG --> RD[Streaming Reducer]
  RD --> O[(Storage + _SUCCESS)]
```

The RAM buffer is capped by both record and byte count. It is temporary map
output, not the final storage layer. Khi đầy, buffer được sort và spill xuống
vùng tạm của riêng job trước khi reducer đọc bằng iterator.

## Automated learning contract

This is batch retraining, not online learning. Real labeled rows are split
deterministically and stratified into 56% training, 14% validation, 10%
promotion evaluation and 20% final test. Validation selects the model
threshold; only promotion evaluation controls promotion; final test is report
only. A run pins one `modelVersion` before prediction begins.

Detailed module diagrams are in `docs/diagrams/`.
