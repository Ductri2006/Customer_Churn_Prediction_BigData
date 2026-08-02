# Concept 1 architecture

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

`StorageBackend` has two implementations:

- `LocalFilesystemStorage`: single-machine backend simulating the DFS contract
  for a lightweight demo. It is not a real DFS.
- `HdfsStorage`: optional real HDFS backend using `hdfs dfs`.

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
output, not the final storage layer. Hadoop mode keeps Hadoop's native sort,
spill and shuffle.

## Automated learning contract

This is batch retraining, not online learning. Real labeled rows are split
deterministically and stratified into 56% training, 14% validation, 10%
promotion evaluation and 20% final test. Validation selects the model
threshold; only promotion evaluation controls promotion; final test is report
only. A run pins one `modelVersion` before prediction begins.

Detailed module diagrams are in `docs/diagrams/`.
