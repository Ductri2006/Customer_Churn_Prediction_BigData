#!/usr/bin/env bash
set -euo pipefail

RUN_ID=""
TRAINING_RUN_ID=""
MODEL_VERSION=""
HDFS_ROOT="/customer-churn"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --run-id) RUN_ID="$2"; shift 2 ;;
    --training-run-id) TRAINING_RUN_ID="$2"; shift 2 ;;
    --model-version) MODEL_VERSION="$2"; shift 2 ;;
    --hdfs-root) HDFS_ROOT="$2"; shift 2 ;;
    --repo-root) REPO_ROOT="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ -z "$RUN_ID" || -z "$TRAINING_RUN_ID" || -z "$MODEL_VERSION" ]]; then
  echo "Usage: run_module_bc.sh --run-id ID --training-run-id ID --model-version ID" >&2
  exit 2
fi
for identifier in "$RUN_ID" "$TRAINING_RUN_ID" "$MODEL_VERSION"; do
  if [[ ! "$identifier" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
    echo "Identifier khong hop le: $identifier" >&2
    exit 2
  fi
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"
"$SCRIPT_DIR/ensure_hadoop.sh"
require_hadoop_python
export PYTHONPATH="$REPO_ROOT"

RUN_ROOT="$HDFS_ROOT/runs/$RUN_ID"
MODULE_A="$RUN_ROOT/module-a"
TRAIN_HDFS="$MODULE_A/train/train.csv"
BATCH_HDFS="$MODULE_A/test/test.csv"
MODULE_C_FINAL="$RUN_ROOT/module-c"
MODEL_FINAL="$HDFS_ROOT/models/$MODEL_VERSION"
MODEL_STAGING="$HDFS_ROOT/models/$MODEL_VERSION.__staging__$RUN_ID-$$"
WORKING_ROOT="$RUN_ROOT/.module-c-staging-$$"
WORKING_MODULE_C="$WORKING_ROOT/module-c"

for required_path in "$MODULE_A/_SUCCESS" "$TRAIN_HDFS" "$BATCH_HDFS"; do
  if ! hdfs dfs -test -e "$required_path"; then
    echo "Thieu committed Module A input: $required_path" >&2
    exit 1
  fi
done
for final_path in "$MODEL_FINAL" "$MODULE_C_FINAL"; do
  if hdfs dfs -test -e "$final_path"; then
    echo "Tu choi ghi de HDFS output: $final_path" >&2
    exit 1
  fi
done

WORK="$(mktemp -d "/tmp/module-bc-$RUN_ID.XXXXXX")"
cleanup() {
  local status=$?
  rm -rf "$WORK"
  if (( status != 0 )); then
    hdfs dfs -rm -r -skipTrash "$MODEL_STAGING" >/dev/null 2>&1 || true
    hdfs dfs -rm -r -skipTrash "$WORKING_ROOT" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

create_source_bundle "$REPO_ROOT" "$WORK/huy_hadoop_bundle.zip"

PARTITIONER_CLASSES="$WORK/partitioner-classes"
PARTITIONER_JAR="$WORK/churn-partitioner.jar"
STREAMING_PARTITIONER_JAR="$WORK/hadoop-streaming-with-partitioner.jar"
mkdir -p "$PARTITIONER_CLASSES"
javac \
  -encoding UTF-8 \
  -cp "$(hadoop classpath)" \
  -d "$PARTITIONER_CLASSES" \
  "$REPO_ROOT/hadoop/src/com/customerchurn/hadoop/ChurnPartitioner.java"
jar --create --file "$PARTITIONER_JAR" -C "$PARTITIONER_CLASSES" .
cp "$STREAMING_JAR" "$STREAMING_PARTITIONER_JAR"
jar --update --file "$STREAMING_PARTITIONER_JAR" -C "$PARTITIONER_CLASSES" .

TRAIN_HEADER="customerID,gender,SeniorCitizen,Partner,Dependents,tenure,PhoneService,MultipleLines,InternetService,OnlineSecurity,OnlineBackup,DeviceProtection,TechSupport,StreamingTV,StreamingMovies,Contract,PaperlessBilling,PaymentMethod,MonthlyCharges,TotalCharges,Churn"
BATCH_HEADER="$TRAIN_HEADER"
DETAIL_HEADER="runId,modelVersion,processedAt,sourceFile,customerID,probability,prediction,riskLevel,actual,Contract,InternetService,PaymentMethod,tenure,jobId,inputPath,featureSnapshot"
PROCESSED_AT="$("$HADOOP_PYTHON" -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat())')"

echo "[Module B] Training tren Hadoop MapReduce..."
B_TAGGED="$WORKING_ROOT/streaming/module-b"
hadoop jar "$STREAMING_JAR" \
  -D "mapreduce.job.name=JT-B-$TRAINING_RUN_ID" \
  -D "mapreduce.job.reduces=1" \
  -D "mapreduce.map.speculative=false" \
  -D "mapreduce.reduce.speculative=false" \
  -file "$WORK/huy_hadoop_bundle.zip" \
  -cmdenv "PYTHONPATH=huy_hadoop_bundle.zip" \
  -cmdenv "TRAIN_HEADER=$TRAIN_HEADER" \
  -cmdenv "TRAINING_RUN_ID=$TRAINING_RUN_ID" \
  -cmdenv "MODEL_VERSION=$MODEL_VERSION" \
  -cmdenv "EXECUTION_MODE=HADOOP_STREAMING" \
  -cmdenv "OPENBLAS_NUM_THREADS=1" \
  -cmdenv "OMP_NUM_THREADS=1" \
  -cmdenv "MKL_NUM_THREADS=1" \
  -input "$TRAIN_HDFS" \
  -output "$B_TAGGED" \
  -mapper "$HADOOP_PYTHON -m src.module_b.hadoop.train_mapper" \
  -reducer "$HADOOP_PYTHON -m src.module_b.hadoop.train_reducer"

hdfs dfs -getmerge "$B_TAGGED" "$WORK/module-b.tagged"
"$HADOOP_PYTHON" -m src.module_b.hadoop.postprocess \
  --tagged "$WORK/module-b.tagged" \
  --output-dir "$WORK/model" \
  --model-version "$MODEL_VERSION"
hdfs dfs -mkdir -p "$MODEL_STAGING"
hdfs dfs -put "$WORK/model/"* "$MODEL_STAGING/"
hdfs dfs -mkdir -p "$HDFS_ROOT/models"
hdfs dfs -mv "$MODEL_STAGING" "$MODEL_FINAL"
MODEL_ARTIFACT="$MODEL_FINAL/churn_pipeline.joblib"
THRESHOLD="$("$HADOOP_PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["threshold"])' "$WORK/model/model_manifest.json")"

echo "[Module C] JT-C1 Batch Scoring tren Hadoop..."
C1_TAGGED="$WORKING_ROOT/streaming/c1"
hadoop jar "$STREAMING_PARTITIONER_JAR" \
  -D "mapreduce.job.name=JT-C1-$RUN_ID" \
  -D "mapreduce.job.reduces=3" \
  -D "mapreduce.map.speculative=false" \
  -D "mapreduce.reduce.speculative=false" \
  -file "$WORK/huy_hadoop_bundle.zip" \
  -file "$WORK/model/churn_pipeline.joblib" \
  -partitioner com.customerchurn.hadoop.ChurnPartitioner \
  -cmdenv "PYTHONPATH=huy_hadoop_bundle.zip" \
  -cmdenv "MODEL_ARTIFACT=churn_pipeline.joblib" \
  -cmdenv "MODEL_VERSION=$MODEL_VERSION" \
  -cmdenv "RUN_ID=$RUN_ID" \
  -cmdenv "PROCESSED_AT=$PROCESSED_AT" \
  -cmdenv "BATCH_HEADER=$BATCH_HEADER" \
  -cmdenv "INPUT_PATH=$BATCH_HDFS" \
  -cmdenv "SOURCE_FILE=test.csv" \
  -cmdenv "OPENBLAS_NUM_THREADS=1" \
  -cmdenv "OMP_NUM_THREADS=1" \
  -cmdenv "MKL_NUM_THREADS=1" \
  -input "$BATCH_HDFS" \
  -output "$C1_TAGGED" \
  -mapper "$HADOOP_PYTHON -m src.module_c.hadoop.c1_mapper" \
  -reducer "$HADOOP_PYTHON -m src.module_c.hadoop.c1_reducer"

hdfs dfs -getmerge "$C1_TAGGED" "$WORK/c1.tagged"
"$HADOOP_PYTHON" -m src.module_c.hadoop.postprocess c1 \
  --tagged "$WORK/c1.tagged" \
  --output-dir "$WORK/c1" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --threshold "$THRESHOLD" \
  --input-path "$BATCH_HDFS" \
  --model-path "$MODEL_ARTIFACT"
C1_OUTPUT="$WORKING_MODULE_C/stage/scored"
hdfs dfs -mkdir -p "$C1_OUTPUT"
hdfs dfs -put "$WORK/c1/"* "$C1_OUTPUT/"

echo "[Module C] JT-C2 Classify and Risk tren Hadoop..."
C2_TAGGED="$WORKING_ROOT/streaming/c2"
hadoop jar "$STREAMING_PARTITIONER_JAR" \
  -D "mapreduce.job.name=JT-C2-$RUN_ID" \
  -D "mapreduce.job.reduces=3" \
  -D "mapreduce.map.speculative=false" \
  -D "mapreduce.reduce.speculative=false" \
  -file "$WORK/huy_hadoop_bundle.zip" \
  -file "$WORK/model/churn_pipeline.joblib" \
  -partitioner com.customerchurn.hadoop.ChurnPartitioner \
  -cmdenv "PYTHONPATH=huy_hadoop_bundle.zip" \
  -cmdenv "MODEL_ARTIFACT=churn_pipeline.joblib" \
  -cmdenv "MODEL_VERSION=$MODEL_VERSION" \
  -cmdenv "RUN_ID=$RUN_ID" \
  -cmdenv "DETAIL_HEADER=$DETAIL_HEADER" \
  -cmdenv "OPENBLAS_NUM_THREADS=1" \
  -cmdenv "OMP_NUM_THREADS=1" \
  -cmdenv "MKL_NUM_THREADS=1" \
  -input "$C1_OUTPUT/scored_detail.csv" \
  -output "$C2_TAGGED" \
  -mapper "$HADOOP_PYTHON -m src.module_c.hadoop.c2_mapper" \
  -combiner "$HADOOP_PYTHON -m src.module_c.hadoop.c2_combiner" \
  -reducer "$HADOOP_PYTHON -m src.module_c.hadoop.c2_reducer"

hdfs dfs -getmerge "$C2_TAGGED" "$WORK/c2.tagged"
"$HADOOP_PYTHON" -m src.module_c.hadoop.postprocess c2 \
  --tagged "$WORK/c2.tagged" \
  --output-dir "$WORK/c2" \
  --run-id "$RUN_ID" \
  --model-version "$MODEL_VERSION" \
  --threshold "$THRESHOLD"
C2_OUTPUT="$WORKING_MODULE_C/details"
hdfs dfs -mkdir -p "$C2_OUTPUT"
hdfs dfs -put "$WORK/c2/"* "$C2_OUTPUT/"

echo "[Module C] JT-C3 Reconciliation tren Hadoop..."
C3_TAGGED="$WORKING_ROOT/streaming/c3"
hadoop jar "$STREAMING_JAR" \
  -D "mapreduce.job.name=JT-C3-$RUN_ID" \
  -D "mapreduce.job.reduces=1" \
  -file "$WORK/huy_hadoop_bundle.zip" \
  -cmdenv "PYTHONPATH=huy_hadoop_bundle.zip" \
  -input "$C1_OUTPUT/manifest.ndjson" \
  -input "$C2_OUTPUT/manifest.ndjson" \
  -output "$C3_TAGGED" \
  -mapper "$HADOOP_PYTHON -m src.module_c.hadoop.c3_mapper" \
  -reducer "$HADOOP_PYTHON -m src.module_c.hadoop.c3_reducer"

hdfs dfs -getmerge "$C3_TAGGED" "$WORK/c3.tagged"
"$HADOOP_PYTHON" -m src.module_c.hadoop.postprocess c3 \
  --tagged "$WORK/c3.tagged" \
  --output-dir "$WORK/c3" \
  --run-id "$RUN_ID"
SUMMARY_OUTPUT="$WORKING_MODULE_C/summary"
REJECTED_OUTPUT="$WORKING_MODULE_C/rejected"
hdfs dfs -mkdir -p "$SUMMARY_OUTPUT" "$REJECTED_OUTPUT"
hdfs dfs -put "$WORK/c3/"* "$SUMMARY_OUTPUT/"
hdfs dfs -cp "$C2_OUTPUT/classification_counts.json" "$SUMMARY_OUTPUT/"
hdfs dfs -cp "$C2_OUTPUT/risk_summary.json" "$SUMMARY_OUTPUT/"
hdfs dfs -cp "$C1_OUTPUT/prediction_rejected.csv" "$REJECTED_OUTPUT/"
hdfs dfs -touchz "$WORKING_MODULE_C/_SUCCESS"

for required_path in \
  "$WORKING_MODULE_C/stage/scored/_SUCCESS" \
  "$WORKING_MODULE_C/details/_SUCCESS" \
  "$WORKING_MODULE_C/summary/_SUCCESS" \
  "$WORKING_MODULE_C/summary/prediction_summary.json" \
  "$WORKING_MODULE_C/rejected/prediction_rejected.csv" \
  "$WORKING_MODULE_C/_SUCCESS"; do
  hdfs dfs -test -e "$required_path"
done

hdfs dfs -mv "$WORKING_MODULE_C" "$MODULE_C_FINAL"
hdfs dfs -rm -r -skipTrash "$WORKING_ROOT"
echo "Module B/C Hadoop da hoan tat."
echo "MODEL=$MODEL_FINAL"
echo "MODULE_C=$MODULE_C_FINAL"
