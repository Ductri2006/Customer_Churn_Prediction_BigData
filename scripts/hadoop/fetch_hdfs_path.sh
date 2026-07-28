#!/usr/bin/env bash
set -euo pipefail

HDFS_PATH=""
LOCAL_PATH=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --hdfs-path) HDFS_PATH="$2"; shift 2 ;;
    --local-path) LOCAL_PATH="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$HDFS_PATH" || -z "$LOCAL_PATH" ]]; then
  echo "Usage: fetch_hdfs_path.sh --hdfs-path PATH --local-path PATH" >&2
  exit 2
fi
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-11-openjdk-amd64}"
export HADOOP_HOME="${HADOOP_HOME:-/home/ductr/hadoop-3.3.6}"
export HADOOP_CONF_DIR="${HADOOP_CONF_DIR:-$HADOOP_HOME/etc/hadoop}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$PATH"
"$SCRIPT_DIR/ensure_hadoop.sh"
if ! hdfs dfs -test -e "$HDFS_PATH"; then
  echo "Khong tim thay HDFS path: $HDFS_PATH" >&2
  exit 1
fi
WORK="$(mktemp -d /tmp/fetch-hdfs.XXXXXX)"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT
hdfs dfs -get "$HDFS_PATH" "$WORK/fetched"
if [[ -e "$LOCAL_PATH" ]]; then
  echo "Local destination da ton tai, khong ghi de: $LOCAL_PATH" >&2
  exit 1
fi
mkdir -p "$(dirname "$LOCAL_PATH")"
cp -R "$WORK/fetched" "$LOCAL_PATH"
echo "Da fetch HDFS path ve local: $LOCAL_PATH"
