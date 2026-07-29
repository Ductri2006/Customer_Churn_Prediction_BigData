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
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"
"$SCRIPT_DIR/ensure_hadoop.sh"
require_hadoop_python
export PYTHONPATH="$REPO_ROOT"

FINAL_RUN_ROOT="$HDFS_ROOT/runs/$RUN_ID"
WORKING_RUN_ROOT="$HDFS_ROOT/runs/$RUN_ID.__module_a_staging__$$"
RUN_HDFS="$WORKING_RUN_ROOT/module-a"
RAW_HDFS="$HDFS_ROOT/input/raw/$RUN_ID"
if hdfs dfs -test -e "$FINAL_RUN_ROOT"; then
  echo "Run da ton tai tren HDFS, khong ghi de: $FINAL_RUN_ROOT" >&2
  exit 1
fi

WORK="$(mktemp -d "/tmp/module-a-$RUN_ID.XXXXXX")"
cleanup() {
  local status=$?
  rm -rf "$WORK"
  if (( status != 0 )); then
    hdfs dfs -rm -r -skipTrash "$WORKING_RUN_ROOT" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT
cp "$INPUT_CSV" "$WORK/raw.csv"
create_source_bundle "$REPO_ROOT" "$WORK/source.zip"

hdfs dfs -mkdir -p "$RAW_HDFS"
hdfs dfs -put "$WORK/raw.csv" "$RAW_HDFS/raw.csv"

submit_streaming() {
  local name="$1"
  local input="$2"
  local output="$3"
  local mapper="$4"
  local reducer="$5"
  local combiner="$6"
  local reducers="$7"
  local args=(
    -D "mapreduce.job.name=$name"
    -D "mapreduce.job.reduces=$reducers"
    -D "mapreduce.map.output.key.field.separator=|"
    -D "mapreduce.partition.keypartitioner.options=-k1,1"
    -D "mapreduce.map.speculative=false"
    -D "mapreduce.reduce.speculative=false"
    -partitioner org.apache.hadoop.mapred.lib.KeyFieldBasedPartitioner
    -file "$WORK/source.zip"
    -cmdenv "PYTHONPATH=source.zip"
    -input "$input"
    -output "$output"
    -mapper "$HADOOP_PYTHON -m src.module_a.streaming $mapper"
  )
  if [[ -n "$combiner" ]]; then
    args+=(-combiner "$HADOOP_PYTHON -m src.module_a.streaming $combiner")
  fi
  args+=(-reducer "$HADOOP_PYTHON -m src.module_a.streaming $reducer")
  hadoop jar "$STREAMING_JAR" "${args[@]}"
}

A1_STAGE="$WORKING_RUN_ROOT/stage/a1"
submit_streaming \
  "JT-A1-$RUN_ID" "$RAW_HDFS" "$A1_STAGE" \
  "a1-mapper" "a1-reducer" "a1-combiner" 3
hdfs dfs -getmerge "$A1_STAGE" "$WORK/a1.tagged"
"$HADOOP_PYTHON" -m src.module_a.hadoop_publish a1 \
  --tagged "$WORK/a1.tagged" \
  --input-csv "$WORK/raw.csv" \
  --output-dir "$WORK/a1" \
  --run-id "$RUN_ID"

hdfs dfs -mkdir -p \
  "$RUN_HDFS/valid" \
  "$RUN_HDFS/rejected" \
  "$WORKING_RUN_ROOT/manifests"
hdfs dfs -put "$WORK/a1/valid.csv" "$RUN_HDFS/valid/valid.csv"
hdfs dfs -put "$WORK/a1/rejected.csv" "$RUN_HDFS/rejected/rejected.csv"
hdfs dfs -put "$WORK/a1/manifest.json" "$WORKING_RUN_ROOT/manifests/a1_manifest.json"
hdfs dfs -put "$WORK/a1/a1_counters.json" "$WORKING_RUN_ROOT/manifests/a1_counters.json"

A2_STAGE="$WORKING_RUN_ROOT/stage/a2"
submit_streaming \
  "JT-A2-$RUN_ID" "$RUN_HDFS/valid/valid.csv" "$A2_STAGE" \
  "a2-mapper --test-percentage $TEST_PERCENTAGE" "a2-reducer" "" 2
hdfs dfs -getmerge "$A2_STAGE" "$WORK/a2.tagged"
INPUT_ROWS="$("$HADOOP_PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["validRows"])' "$WORK/a1/manifest.json")"
"$HADOOP_PYTHON" -m src.module_a.hadoop_publish a2 \
  --tagged "$WORK/a2.tagged" \
  --output-dir "$WORK/a2" \
  --run-id "$RUN_ID" \
  --input-rows "$INPUT_ROWS" \
  --test-percentage "$TEST_PERCENTAGE"

hdfs dfs -mkdir -p "$RUN_HDFS/train" "$RUN_HDFS/test"
hdfs dfs -put "$WORK/a2/train.csv" "$RUN_HDFS/train/train.csv"
hdfs dfs -put "$WORK/a2/test.csv" "$RUN_HDFS/test/test.csv"
hdfs dfs -put "$WORK/a2/split_manifest.json" "$WORKING_RUN_ROOT/manifests/split_manifest.json"
hdfs dfs -put "$WORK/a2/manifest.json" "$WORKING_RUN_ROOT/manifests/a2_manifest.json"

"$HADOOP_PYTHON" - "$WORK/a1/manifest.json" "$WORK/a2/manifest.json" > "$WORK/a3-input" <<'PY'
import json
import sys
from src.common.streaming_protocol import encode_record

for tag, path in (("A1", sys.argv[1]), ("A2", sys.argv[2])):
    with open(path, encoding="utf-8") as handle:
        print(encode_record(tag, json.load(handle)))
PY
hdfs dfs -mkdir -p "$WORKING_RUN_ROOT/stage/a3-input"
hdfs dfs -put "$WORK/a3-input" "$WORKING_RUN_ROOT/stage/a3-input/manifests.jsonl"
A3_STAGE="$WORKING_RUN_ROOT/stage/a3"
submit_streaming \
  "JT-A3-$RUN_ID" "$WORKING_RUN_ROOT/stage/a3-input" "$A3_STAGE" \
  "a3-mapper" "a3-reducer" "" 1
hdfs dfs -getmerge "$A3_STAGE" "$WORK/a3.tagged"
"$HADOOP_PYTHON" -m src.module_a.hadoop_publish a3 \
  --tagged "$WORK/a3.tagged" \
  --output-dir "$WORK/a3" \
  --run-id "$RUN_ID"

hdfs dfs -mkdir -p "$RUN_HDFS/quality"
hdfs dfs -put "$WORK/a3/cleaning_report.json" "$RUN_HDFS/quality/cleaning_report.json"
hdfs dfs -put "$WORK/a3/manifest.json" "$WORKING_RUN_ROOT/manifests/a3_manifest.json"
hdfs dfs -put "$WORK/a1/manifest.json" "$RUN_HDFS/a1_manifest.json"
hdfs dfs -put "$WORK/a2/manifest.json" "$RUN_HDFS/a2_manifest.json"
hdfs dfs -touchz "$RUN_HDFS/_SUCCESS"
hdfs dfs -mkdir -p "$HDFS_ROOT/runs"
hdfs dfs -mv "$WORKING_RUN_ROOT" "$FINAL_RUN_ROOT"
echo "Module A Hadoop da hoan tat: $FINAL_RUN_ROOT/module-a"
