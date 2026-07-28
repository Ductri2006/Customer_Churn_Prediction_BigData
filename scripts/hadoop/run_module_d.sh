#!/usr/bin/env bash
set -euo pipefail

INPUT_HDFS=""
RUN_ID=""
MODEL_VERSION=""
HDFS_ROOT="/customer-churn"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --input-hdfs) INPUT_HDFS="$2"; shift 2 ;;
    --run-id) RUN_ID="$2"; shift 2 ;;
    --model-version) MODEL_VERSION="$2"; shift 2 ;;
    --hdfs-root) HDFS_ROOT="$2"; shift 2 ;;
    --repo-root) REPO_ROOT="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$INPUT_HDFS" || -z "$RUN_ID" || -z "$MODEL_VERSION" ]]; then
  echo "Usage: run_module_d.sh --input-hdfs PATH --run-id ID --model-version VERSION" >&2
  exit 2
fi
if [[ ! "$RUN_ID" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ || ! "$MODEL_VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
  echo "runId/modelVersion khong hop le" >&2
  exit 2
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

RUN_ROOT="$HDFS_ROOT/runs/$RUN_ID"
RUN_HDFS="$RUN_ROOT/module-d"
if ! hdfs dfs -test -e "$INPUT_HDFS"; then
  echo "Khong tim thay prediction detail tren HDFS: $INPUT_HDFS" >&2
  exit 1
fi
if hdfs dfs -test -e "$RUN_HDFS"; then
  echo "Module D da ton tai, khong ghi de: $RUN_HDFS" >&2
  exit 1
fi

WORK="$(mktemp -d "/tmp/module-d-$RUN_ID.XXXXXX")"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT
cp -R "$REPO_ROOT/src" "$WORK/src"

run_job() {
  local name="$1" mapper="$2" reducer="$3" input="$4" output="$5"
  hadoop jar "$STREAMING_JAR" \
    -D "mapreduce.job.name=$name" \
    -D "mapreduce.job.reduces=1" \
    -file "$WORK/src" \
    -cmdenv "PYTHONPATH=." \
    -input "$input" \
    -output "$output" \
    -mapper "python3 -m src.module_d.streaming $mapper" \
    -reducer "python3 -m src.module_d.streaming $reducer"
}

D1_STAGE="$RUN_ROOT/stage/d1"
D2_STAGE="$RUN_ROOT/stage/d2"
D3_STAGE="$RUN_ROOT/stage/d3"
run_job "JT-D1-$RUN_ID" "d1-mapper" "d1-reducer" "$INPUT_HDFS" "$D1_STAGE" &
P1=$!
run_job "JT-D2-$RUN_ID" "d2-mapper" "d2-reducer" "$INPUT_HDFS" "$D2_STAGE" &
P2=$!
run_job "JT-D3-$RUN_ID" "d3-mapper" "d3-reducer" "$INPUT_HDFS" "$D3_STAGE" &
P3=$!
wait "$P1"
wait "$P2"
wait "$P3"

hdfs dfs -getmerge "$D1_STAGE" "$WORK/d1.tagged"
hdfs dfs -getmerge "$D2_STAGE" "$WORK/d2.tagged"
hdfs dfs -getmerge "$D3_STAGE" "$WORK/d3.tagged"
python3 -m src.module_d.hadoop_publish \
  --tagged "$WORK/d1.tagged" \
  --output-dir "$WORK/d1" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --expected-tag EVALUATION \
  --filename evaluation.json \
  --job-id "JT-D1-$RUN_ID"
python3 -m src.module_d.hadoop_publish \
  --tagged "$WORK/d2.tagged" \
  --output-dir "$WORK/d2" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --expected-tag SERVICE \
  --filename service_statistics.json \
  --job-id "JT-D2-$RUN_ID"
python3 -m src.module_d.hadoop_publish \
  --tagged "$WORK/d3.tagged" \
  --output-dir "$WORK/d3" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --expected-tag SEGMENT \
  --filename segment_statistics.json \
  --job-id "JT-D3-$RUN_ID"

python3 - "$WORK/d1/evaluation.json" "$WORK/d2/service_statistics.json" "$WORK/d3/segment_statistics.json" > "$WORK/d4-input" <<'PY'
import json
import sys
from src.common.streaming_protocol import encode_record

for tag, path in (("D1", sys.argv[1]), ("D2", sys.argv[2]), ("D3", sys.argv[3])):
    with open(path, encoding="utf-8") as handle:
        print(encode_record(tag, json.load(handle)))
PY
hdfs dfs -mkdir -p "$RUN_ROOT/stage/d4-input"
hdfs dfs -put "$WORK/d4-input" "$RUN_ROOT/stage/d4-input/reports.jsonl"
D4_STAGE="$RUN_ROOT/stage/d4"
hadoop jar "$STREAMING_JAR" \
  -D "mapreduce.job.name=JT-D4-$RUN_ID" \
  -D "mapreduce.job.reduces=1" \
  -file "$WORK/src" \
  -cmdenv "PYTHONPATH=." \
  -input "$RUN_ROOT/stage/d4-input" \
  -output "$D4_STAGE" \
  -mapper "python3 -m src.module_d.streaming d4-mapper" \
  -reducer "python3 -m src.module_d.streaming d4-reducer --model-version $MODEL_VERSION"
hdfs dfs -getmerge "$D4_STAGE" "$WORK/d4.tagged"
python3 -m src.module_d.hadoop_publish \
  --tagged "$WORK/d4.tagged" \
  --output-dir "$WORK/d4" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --expected-tag FINAL \
  --filename final_report.json \
  --job-id "JT-D4-$RUN_ID"

hdfs dfs -mkdir -p "$RUN_HDFS/evaluation" "$RUN_HDFS/service" "$RUN_HDFS/segment" "$RUN_HDFS/reports"
hdfs dfs -put "$WORK/d1/evaluation.json" "$RUN_HDFS/evaluation/evaluation.json"
hdfs dfs -put "$WORK/d2/service_statistics.json" "$RUN_HDFS/service/service_statistics.json"
hdfs dfs -put "$WORK/d3/segment_statistics.json" "$RUN_HDFS/segment/segment_statistics.json"
hdfs dfs -put "$WORK/d4/final_report.json" "$RUN_HDFS/reports/final_report.json"
hdfs dfs -put "$WORK/d4/manifest.json" "$RUN_HDFS/reports/report_manifest.json"
python3 - "$WORK/d1/evaluation.json" "$WORK/d2/service_statistics.json" "$WORK/d3/segment_statistics.json" "$WORK/d4/final_report.json" > "$WORK/module_d_manifest.json" <<'PY'
import json
import sys

paths = {"D1": sys.argv[1], "D2": sys.argv[2], "D3": sys.argv[3], "D4": sys.argv[4]}
payload = {"status": "SUCCESS", "runId": "", "modelVersion": "", "sources": paths}
for key, path in paths.items():
    with open(path, encoding="utf-8") as handle:
        value = json.load(handle)
    payload[key] = value
    payload["runId"] = value.get("runId", payload["runId"])
    payload["modelVersion"] = value.get("modelVersion", payload["modelVersion"])
print(json.dumps(payload, ensure_ascii=False, indent=2))
PY
hdfs dfs -put "$WORK/module_d_manifest.json" "$RUN_HDFS/reports/report_manifest_full.json"
hdfs dfs -touchz "$RUN_HDFS/_SUCCESS"
echo "Module D Hadoop da hoan tat: $RUN_HDFS"
