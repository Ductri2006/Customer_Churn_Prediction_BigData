#!/usr/bin/env bash
set -euo pipefail

RUN_ID=""
MODEL_VERSION=""
HDFS_ROOT="/customer-churn"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run-id) RUN_ID="$2"; shift 2 ;;
    --model-version) MODEL_VERSION="$2"; shift 2 ;;
    --hdfs-root) HDFS_ROOT="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$RUN_ID" || -z "$MODEL_VERSION" ]]; then
  echo "Usage: verify_concept1.sh --run-id ID --model-version ID" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"
require_hadoop_python

RUN_ROOT="$HDFS_ROOT/runs/$RUN_ID"
for required_path in \
  "$RUN_ROOT/module-a/_SUCCESS" \
  "$HDFS_ROOT/models/$MODEL_VERSION/_SUCCESS" \
  "$RUN_ROOT/module-c/_SUCCESS" \
  "$RUN_ROOT/module-d/_SUCCESS" \
  "$RUN_ROOT/module-c/summary/prediction_summary.json" \
  "$RUN_ROOT/module-d/reports/final_report.json"; do
  if ! hdfs dfs -test -e "$required_path"; then
    echo "[Verify] Thieu HDFS output: $required_path" >&2
    exit 1
  fi
done

hdfs dfs -cat \
  "$RUN_ROOT/module-c/summary/prediction_summary.json" |
  "$HADOOP_PYTHON" -c '
import json
import sys

summary = json.load(sys.stdin)
assert summary["status"] == "SUCCESS"
assert summary["reconciliation"]["inputEqualsScoredPlusRejected"] is True
assert summary["reconciliation"]["scoredEqualsClassificationTotal"] is True
assert summary["reconciliation"]["scoredEqualsRiskTotal"] is True
print("[Verify] Module C reconciliation:", json.dumps(summary["totals"], sort_keys=True))
'

FRAMEWORK="$(hdfs getconf -confKey mapreduce.framework.name)"
DEFAULT_FS="$(hdfs getconf -confKey fs.defaultFS)"
if [[ "$FRAMEWORK" != "yarn" ]]; then
  echo "[Verify] MapReduce khong chay tren YARN: $FRAMEWORK" >&2
  exit 1
fi
if [[ "$DEFAULT_FS" != hdfs://* && "$DEFAULT_FS" != viewfs://* ]]; then
  echo "[Verify] Output khong nam tren HDFS: $DEFAULT_FS" >&2
  exit 1
fi

echo "[Verify] CONCEPT1_HADOOP_SUCCESS"
echo "[Verify] fs.defaultFS=$DEFAULT_FS"
echo "[Verify] mapreduce.framework.name=$FRAMEWORK"
