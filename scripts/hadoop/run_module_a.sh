#!/usr/bin/env bash
set -euo pipefail

INPUT_CSV=""
RUN_ID=""
HDFS_ROOT="/customer-churn"
TEST_PERCENTAGE=20
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --input) INPUT_CSV="$2"; shift 2 ;;
    --run-id) RUN_ID="$2"; shift 2 ;;
    --hdfs-root) HDFS_ROOT="$2"; shift 2 ;;
    --test-percentage) TEST_PERCENTAGE="$2"; shift 2 ;;
    --repo-root) REPO_ROOT="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$INPUT_CSV" || -z "$RUN_ID" ]]; then
  echo "Usage: run_module_a.sh --input CSV --run-id ID [--hdfs-root ROOT]" >&2
  exit 2
fi
if [[ ! "$RUN_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
  echo "runId khong hop le: $RUN_ID" >&2
  exit 2
fi
if [[ ! -f "$INPUT_CSV" ]]; then
  echo "Khong tim thay input CSV: $INPUT_CSV" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-11-openjdk-amd64}"
export HADOOP_HOME="${HADOOP_HOME:-/home/ductr/hadoop-3.3.6}"
export HADOOP_CONF_DIR="${HADOOP_CONF_DIR:-$HADOOP_HOME/etc/hadoop}"
export PDSH_RCMD_TYPE="${PDSH_RCMD_TYPE:-ssh}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$PATH"
"$SCRIPT_DIR/ensure_hadoop.sh"
export PYTHONPATH="$REPO_ROOT"
export STREAMING_JAR="${STREAMING_JAR:-$HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.3.6.jar}"

RUN_HDFS="$HDFS_ROOT/runs/$RUN_ID/module-a"
RAW_HDFS="$HDFS_ROOT/input/raw/$RUN_ID"
if hdfs dfs -test -e "$HDFS_ROOT/runs/$RUN_ID"; then
  echo "Run da ton tai tren HDFS, khong ghi de: $HDFS_ROOT/runs/$RUN_ID" >&2
  exit 1
fi

WORK="$(mktemp -d "/tmp/module-a-$RUN_ID.XXXXXX")"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT
cp "$INPUT_CSV" "$WORK/raw.csv"
cp -R "$REPO_ROOT/src" "$WORK/src"

hdfs dfs -mkdir -p "$RAW_HDFS"
hdfs dfs -put "$WORK/raw.csv" "$RAW_HDFS/raw.csv"

submit_streaming() {
  local name="$1" input="$2" output="$3" mapper="$4" reducer="$5" combiner="$6" reducers="$7"
  local args=(
    -D "mapreduce.job.name=$name"
    -D "mapreduce.job.reduces=$reducers"
    -D "mapreduce.map.output.key.field.separator=|"
    -D "mapreduce.partition.keypartitioner.options=-k1,1"
    -partitioner org.apache.hadoop.mapred.lib.KeyFieldBasedPartitioner
    -file "$WORK/src"
    -cmdenv "PYTHONPATH=."
    -input "$input"
    -output "$output"
    -mapper "python3 -m src.module_a.streaming $mapper"
  )
  if [[ -n "$combiner" ]]; then
    args+=(-combiner "python3 -m src.module_a.streaming $combiner")
  fi
  args+=(-reducer "python3 -m src.module_a.streaming $reducer")
  hadoop jar "$STREAMING_JAR" "${args[@]}"
}

A1_STAGE="$HDFS_ROOT/runs/$RUN_ID/stage/a1"
submit_streaming "JT-A1-$RUN_ID" "$RAW_HDFS" "$A1_STAGE" "a1-mapper" "a1-reducer" "a1-combiner" 3
hdfs dfs -getmerge "$A1_STAGE" "$WORK/a1.tagged"
python3 -m src.module_a.hadoop_publish a1 \
  --tagged "$WORK/a1.tagged" \
  --input-csv "$WORK/raw.csv" \
  --output-dir "$WORK/a1" \
  --run-id "$RUN_ID"

hdfs dfs -mkdir -p "$RUN_HDFS/valid" "$RUN_HDFS/rejected" "$HDFS_ROOT/runs/$RUN_ID/manifests"
hdfs dfs -put "$WORK/a1/valid.csv" "$RUN_HDFS/valid/valid.csv"
hdfs dfs -put "$WORK/a1/rejected.csv" "$RUN_HDFS/rejected/rejected.csv"
hdfs dfs -put "$WORK/a1/manifest.json" "$HDFS_ROOT/runs/$RUN_ID/manifests/a1_manifest.json"
hdfs dfs -put "$WORK/a1/a1_counters.json" "$HDFS_ROOT/runs/$RUN_ID/manifests/a1_counters.json"

A2_STAGE="$HDFS_ROOT/runs/$RUN_ID/stage/a2"
submit_streaming "JT-A2-$RUN_ID" "$RUN_HDFS/valid/valid.csv" "$A2_STAGE" "a2-mapper --test-percentage $TEST_PERCENTAGE" "a2-reducer" "" 2
hdfs dfs -getmerge "$A2_STAGE" "$WORK/a2.tagged"
INPUT_ROWS="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["validRows"])' "$WORK/a1/manifest.json")"
python3 -m src.module_a.hadoop_publish a2 \
  --tagged "$WORK/a2.tagged" \
  --output-dir "$WORK/a2" \
  --run-id "$RUN_ID" \
  --input-rows "$INPUT_ROWS" \
  --test-percentage "$TEST_PERCENTAGE"

hdfs dfs -mkdir -p "$RUN_HDFS/train" "$RUN_HDFS/test"
hdfs dfs -put "$WORK/a2/train.csv" "$RUN_HDFS/train/train.csv"
hdfs dfs -put "$WORK/a2/test.csv" "$RUN_HDFS/test/test.csv"
hdfs dfs -put "$WORK/a2/split_manifest.json" "$HDFS_ROOT/runs/$RUN_ID/manifests/split_manifest.json"
hdfs dfs -put "$WORK/a2/manifest.json" "$HDFS_ROOT/runs/$RUN_ID/manifests/a2_manifest.json"

python3 - "$WORK/a1/manifest.json" "$WORK/a2/manifest.json" > "$WORK/a3-input" <<'PY'
import json
import sys
from src.common.streaming_protocol import encode_record

for tag, path in (("A1", sys.argv[1]), ("A2", sys.argv[2])):
    with open(path, encoding="utf-8") as handle:
        print(encode_record(tag, json.load(handle)))
PY
hdfs dfs -mkdir -p "$HDFS_ROOT/runs/$RUN_ID/stage/a3-input"
hdfs dfs -put "$WORK/a3-input" "$HDFS_ROOT/runs/$RUN_ID/stage/a3-input/manifests.jsonl"
A3_STAGE="$HDFS_ROOT/runs/$RUN_ID/stage/a3"
submit_streaming "JT-A3-$RUN_ID" "$HDFS_ROOT/runs/$RUN_ID/stage/a3-input" "$A3_STAGE" "a3-mapper" "a3-reducer" "" 1
hdfs dfs -getmerge "$A3_STAGE" "$WORK/a3.tagged"
python3 -m src.module_a.hadoop_publish a3 \
  --tagged "$WORK/a3.tagged" \
  --output-dir "$WORK/a3" \
  --run-id "$RUN_ID"

hdfs dfs -mkdir -p "$RUN_HDFS/quality"
hdfs dfs -put "$WORK/a3/cleaning_report.json" "$RUN_HDFS/quality/cleaning_report.json"
hdfs dfs -put "$WORK/a3/manifest.json" "$HDFS_ROOT/runs/$RUN_ID/manifests/a3_manifest.json"
hdfs dfs -put "$WORK/a1/manifest.json" "$RUN_HDFS/a1_manifest.json"
hdfs dfs -put "$WORK/a2/manifest.json" "$RUN_HDFS/a2_manifest.json"
hdfs dfs -touchz "$RUN_HDFS/_SUCCESS"
echo "Module A Hadoop da hoan tat: $HDFS_ROOT/runs/$RUN_ID/module-a"
