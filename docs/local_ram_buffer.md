# Local MapReduce RAM buffer

The local demo follows the Concept 1 execution chain:

`DFS -> InputFormat -> M1/M2/M3 -> bounded RAM per mapper -> Partition -> optional Combiner -> Region/Merge -> streaming Reducer -> DFS`

M1, M2 and M3 are three real concurrent mapper tasks, not decorative boxes in
the diagram. Input records are assigned round-robin; outputs are collected in a
stable input sequence so concurrency does not change results. RAM is temporary
working memory, not the durable output store. Each mapper's output is held only
until either `maxRecords` or `maxBytes` is reached. The buffer is
then sorted per partition and spilled as JSON Lines. A record larger than
`maxBytes` is spilled immediately. Reducers receive grouped iterators from a
stable k-way merge; the engine does not materialize the complete map output or
reducer output as a list.

The code defaults are mirrored in `config/local_execution.json` for reporting
and deployment configuration. Each job uses a unique spill subdirectory and
removes only that directory on success or failure. Changing buffer size does
not change the logical output.

The job manifests expose these counters:

- `inputRecords`, `mapOutputRecords`, `mapperTasks`, `mapperTaskRecords`
- peak `bufferedRecords`, peak `bufferedBytes`
- `flushCount`, `spillCount`, `partitionRecords`
- `combineInputRecords`, `combineOutputRecords`
- `reducerInputGroups`, `reducerOutputRecords`

Đây là execution engine duy nhất của đồ án. Không có runtime phân tán thứ hai;
vì vậy cấu hình `maxRecords` và `maxBytes` luôn là giới hạn bộ nhớ chính thức.
