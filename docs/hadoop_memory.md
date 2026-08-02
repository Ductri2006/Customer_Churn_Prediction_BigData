# Hadoop Streaming memory and spill settings

The Python bounded buffer is for the local runner only. Hadoop jobs continue
to use Hadoop's native map-side buffer, sort, spill, merge and shuffle.

Relevant cluster settings:

- `mapreduce.task.io.sort.mb`: map output sort-buffer size.
- `mapreduce.map.sort.spill.percent`: fraction that triggers a spill.
- `mapreduce.task.io.sort.factor`: number of spill streams merged at once.
- reducer count: controls shuffle parallelism; Module B intentionally uses one
  reducer because scikit-learn LogisticRegression fits one complete train set.
- combiner: enabled only for associative counters/aggregates, never detail
  records.

Collect the standard counters `MAP_OUTPUT_RECORDS`, `MAP_OUTPUT_BYTES`,
`SPILLED_RECORDS`, `COMBINE_INPUT_RECORDS` and `COMBINE_OUTPUT_RECORDS`.
Internal spill-event count is best-effort and Hadoop-version dependent.
