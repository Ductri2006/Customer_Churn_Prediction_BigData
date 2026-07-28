#!/usr/bin/env bash
set -euo pipefail

LOCAL_ROOT=""
HDFS_DESTINATION=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --local-root) LOCAL_ROOT="$2"; shift 2 ;;
    --hdfs-destination) HDFS_DESTINATION="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$LOCAL_ROOT" || -z "$HDFS_DESTINATION" || ! -d "$LOCAL_ROOT" ]]; then
  echo "Usage: publish_local_tree.sh --local-root DIR --hdfs-destination PATH" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-11-openjdk-amd64}"
export HADOOP_HOME="${HADOOP_HOME:-/home/ductr/hadoop-3.3.6}"
export HADOOP_CONF_DIR="${HADOOP_CONF_DIR:-$HADOOP_HOME/etc/hadoop}"
export PDSH_RCMD_TYPE="${PDSH_RCMD_TYPE:-ssh}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$PATH"
"$SCRIPT_DIR/ensure_hadoop.sh"

if hdfs dfs -test -e "$HDFS_DESTINATION"; then
  echo "HDFS destination da ton tai, khong ghi de: $HDFS_DESTINATION" >&2
  exit 1
fi
WORK="$(mktemp -d /tmp/publish-tree.XXXXXX)"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT
cp -R "$LOCAL_ROOT/." "$WORK/"
hdfs dfs -mkdir -p "$HDFS_DESTINATION"
shopt -s dotglob nullglob
FILES=("$WORK"/*)
if [[ ${#FILES[@]} -eq 0 ]]; then
  echo "Local directory rong: $LOCAL_ROOT" >&2
  exit 1
fi
hdfs dfs -put "${FILES[@]}" "$HDFS_DESTINATION"
echo "Da publish local tree len HDFS: $HDFS_DESTINATION"
