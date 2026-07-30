#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"

CHECK_ONLY=0
if [[ "${1:-}" == "--check-only" ]]; then
  CHECK_ONLY=1
fi

require_file() {
  local path="$1"
  local description="$2"
  if [[ ! -f "$path" ]]; then
    echo "[Hadoop] Thieu $description: $path" >&2
    exit 1
  fi
}

require_command() {
  local command_name="$1"
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "[Hadoop] Khong tim thay lenh: $command_name" >&2
    exit 1
  fi
}

daemon_running() {
  local daemon_name="$1"
  jps | awk '{print $2}' | grep -Fxq "$daemon_name"
}

wait_for_daemon() {
  local daemon_name="$1"
  local attempts=30
  while (( attempts > 0 )); do
    if daemon_running "$daemon_name"; then
      return 0
    fi
    sleep 1
    attempts=$((attempts - 1))
  done
  echo "[Hadoop] $daemon_name khong khoi dong sau 30 giay" >&2
  return 1
}

require_file "$HADOOP_HOME/bin/hadoop" "Hadoop binary"
require_file "$HADOOP_HOME/bin/hdfs" "HDFS binary"
require_file "$HADOOP_HOME/sbin/start-dfs.sh" "start-dfs.sh"
require_file "$HADOOP_HOME/sbin/start-yarn.sh" "start-yarn.sh"
require_file "$STREAMING_JAR" "Hadoop Streaming JAR"
require_command java
require_command jps
require_command ssh

DEFAULT_FS="$(hdfs getconf -confKey fs.defaultFS)"
FRAMEWORK="$(hdfs getconf -confKey mapreduce.framework.name)"
if [[ "$DEFAULT_FS" != hdfs://* && "$DEFAULT_FS" != viewfs://* ]]; then
  echo "[Hadoop] fs.defaultFS phai la hdfs:// hoac viewfs://, hien tai: $DEFAULT_FS" >&2
  exit 1
fi
if [[ "$FRAMEWORK" != "yarn" ]]; then
  echo "[Hadoop] mapreduce.framework.name phai la yarn, hien tai: $FRAMEWORK" >&2
  exit 1
fi

if ! ssh -o BatchMode=yes -o ConnectTimeout=5 localhost true >/dev/null 2>&1; then
  echo "[Hadoop] SSH localhost chua dang nhap khong mat khau duoc." >&2
  exit 1
fi

if (( CHECK_ONLY == 1 )); then
  echo "[Hadoop] Cau hinh hop le. Streaming JAR: $STREAMING_JAR"
  jps
  exit 0
fi

if ! daemon_running NameNode || ! daemon_running DataNode; then
  echo "[Hadoop] Dang khoi dong HDFS..."
  "$HADOOP_HOME/sbin/start-dfs.sh"
fi
wait_for_daemon NameNode
wait_for_daemon DataNode

if ! daemon_running ResourceManager || ! daemon_running NodeManager; then
  echo "[Hadoop] Dang khoi dong YARN..."
  if ! daemon_running ResourceManager; then
    "$HADOOP_HOME/sbin/yarn-daemon.sh" start resourcemanager
  fi
  if ! daemon_running NodeManager; then
    "$HADOOP_HOME/sbin/yarn-daemon.sh" start nodemanager
  fi
fi
wait_for_daemon ResourceManager
wait_for_daemon NodeManager

echo "[Hadoop] Cho HDFS thoat safe mode..."
if ! timeout 30 hdfs dfsadmin -safemode wait >/dev/null; then
  REPORT="$(hdfs dfsadmin -report)"
  LIVE_NODES="$(printf '%s\n' "$REPORT" | awk '/Live datanodes \(/ {gsub(/[^0-9]/, "", $3); print $3; exit}')"
  MISSING_BLOCKS="$(printf '%s\n' "$REPORT" | awk '/^[[:space:]]*Missing blocks:/ {print $3; exit}')"
  if [[ "${LIVE_NODES:-0}" -lt 1 || "${MISSING_BLOCKS:-1}" -ne 0 ]]; then
    echo "[Hadoop] Safe mode khong tu thoat va trang thai block khong an toan." >&2
    echo "[Hadoop] LiveDataNodes=${LIVE_NODES:-unknown}, MissingBlocks=${MISSING_BLOCKS:-unknown}" >&2
    exit 1
  fi
  hdfs dfsadmin -safemode leave >/dev/null
fi
hdfs dfs -ls / >/dev/null

echo "[Hadoop] HDFS/YARN da san sang."
jps
