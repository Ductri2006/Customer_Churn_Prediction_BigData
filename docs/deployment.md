# Deployment modes

## Lightweight local demo

Install Python dependencies, set `INGEST_OUTPUT_ROOT=.runtime` and
`MODELS_ROOT=.runtime/models`, then run `python -m src.serving.app`. No HDFS,
NameNode, DataNode, YARN, Java or WSL is required. Storage is single-machine.

## Optional Hadoop/HDFS

Install Hadoop and ensure `hdfs dfs -ls /` works. Use the existing
`scripts/run_concept1.ps1` / `scripts/hadoop/*` compatibility wrappers or the
`HdfsStorage` config example. Tune Hadoop spill settings according to
`docs/hadoop_memory.md`.

The current development machine has the Hadoop CLI, but `fs.defaultFS` is
`file:///`; there is no distributed NameNode/DataNode cluster. Real distributed
HDFS integration is therefore `NOT RUN - cluster unavailable`. Mocked HDFS
contract tests cover command construction, staging, `_SUCCESS`, no-overwrite
and rename.
