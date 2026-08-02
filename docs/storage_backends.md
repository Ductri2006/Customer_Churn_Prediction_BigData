# Storage backends

All durable paths are represented by `StorageLocation(backend_name,
logical_path, uri)`. Workers use a `StagingArea` with a local materialization,
then publish only after `_SUCCESS` exists.

## LocalFilesystemStorage

This is a single-machine backend that simulates the DFS-facing contract for
the demo. It is not a real distributed filesystem. Paths are contained under
one configured root, new runs/datasets are immutable, staging is isolated and
publication uses same-filesystem rename. Legacy Module B replacement retains
its recovery backup behavior.

## HdfsStorage

This optional real DFS backend uses `hdfs dfs` for `-test`, `-cat`, `-put`,
`-touchz`, `-mv` and cleanup. `hdfs://` locations are never converted to
`pathlib.Path`. Staging is uploaded first, `_SUCCESS` is created in HDFS, then
an in-namespace rename publishes the directory. The default policy refuses to
overwrite immutable destinations.

Existing Hadoop scripts, HDFS directory layout, CLI arguments, Streaming
protocol and `_SUCCESS` semantics remain compatible.
