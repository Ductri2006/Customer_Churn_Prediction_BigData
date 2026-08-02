# Storage backends

The pipeline publishes completed outputs through a `StorageBackend` contract.
PR1 provides `LocalFilesystemStorage` for a single-machine demo. It simulates
the DFS-facing contract, but the local filesystem is not presented as a real
distributed filesystem. HDFS remains available through the existing Hadoop
launchers; a dedicated `HdfsStorage` adapter is intentionally outside PR1.

## Local backend contract

Persisted references use backend-neutral `StorageLocation` values containing a
backend name, logical path, and URI. Workers write through a `StagingArea`,
whose `local_path` is only the local materialization used while a job runs.
Future HDFS locations can therefore use `hdfs://...` URIs without being
converted to `pathlib.Path`.

`LocalFilesystemStorage` confines logical paths to one configured root and
provides fail-if-exists writes, staging directories, `_SUCCESS` markers,
cleanup, and no-overwrite publication. Publication uses an atomic directory
rename only when staging and destination are on the same local filesystem.
This local implementation detail is not a capability assumption for future
backends.

The local backend is a single-machine simulation. Its publish operation relies
on same-filesystem rename and has not been evaluated as concurrency-safe across
multiple processes. An `exists()` check followed by rename is not an exclusive
reservation. Path-length limits and the resulting exceptions depend on the
host operating system. PR1 intentionally does not add cross-process locking.

Module B retains its legacy replace behavior. A complete candidate directory
is staged first; the previous directory is moved aside, the candidate is moved
into place, and handled replacement failures attempt to restore the previous
directory. Existing recovery backup names are never overwritten. If restoration
also fails, the backup is retained and its recovery location is included in the
exception. If the candidate is published but backup cleanup fails, publication
still succeeds and a warning identifies the retained backup. This prevents mixed
artifacts for normal and handled failure paths, but it is not claimed to be
absolutely crash-atomic or concurrency-safe between rename operations. Immutable
model-version publication belongs to the later model registry work.

The default configuration is `config/storage.json`. Existing Python callers
do not need to pass a backend: Modules A, B, C, and D create a compatible local
backend at their current output boundary. Tests and future orchestrators can
inject a backend explicitly without changing CLI arguments or output layouts.

## Compatibility boundaries

- Existing Hadoop scripts, HDFS paths, CLI arguments, and environment variables
  remain unchanged.
- Model artifacts remain `artifactFormatVersion=1`.
- Existing manifests, run/model directory layouts, CSV schemas, no-overwrite
  behavior, and `_SUCCESS` semantics remain unchanged.
- The storage abstraction applies only to outer local publication in PR1; job
  internals continue to use local `Path` objects inside their staging area.
- A future HDFS backend will implement the URI-based location contract and its
  own publish semantics; it will not use `os.replace`.

## Decisions reserved for later PRs

- The Module A dataset manifest should own `trainPool`,
  `promotionEvaluation`, and `finalTest`.
- The Module B training manifest should own the split of `trainPool` into
  training and validation, unless a later decision materializes
  `validation.csv`.
- The PR4 deterministic stratified split must group records by `Churn`, compute
  a stable hash from `seed + customerID`, sort within each class, slice exact
  ratios, and verify that no `customerID` appears in more than one split.
