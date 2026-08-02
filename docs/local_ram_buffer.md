# Local MapReduce RAM buffer

The local demo follows the Concept 1 execution chain without requiring a
Hadoop cluster:

`Storage -> InputFormat -> Mapper -> bounded RAM buffer -> Partition -> optional Combiner -> Spill/Merge -> streaming Reducer -> Storage`

RAM is temporary working memory, not the durable output store. Mapper output
is held only until either `maxRecords` or `maxBytes` is reached. The buffer is
then sorted per partition and spilled as JSON Lines. A record larger than
`maxBytes` is spilled immediately. Reducers receive grouped iterators from a
stable k-way merge; the engine does not materialize the complete map output or
reducer output as a list.

The defaults are in `config/local_execution.json`. Each job uses a unique
spill subdirectory and removes only that directory on success or failure.
Changing buffer size does not change the logical output.

The job manifests expose these counters:

- `inputRecords`, `mapOutputRecords`
- peak `bufferedRecords`, peak `bufferedBytes`
- `flushCount`, `spillCount`, `partitionRecords`
- `combineInputRecords`, `combineOutputRecords`
- `reducerInputGroups`, `reducerOutputRecords`

Hadoop execution is unchanged. Hadoop Streaming continues to use Hadoop's
native sort, spill and shuffle rather than this Python local engine.
