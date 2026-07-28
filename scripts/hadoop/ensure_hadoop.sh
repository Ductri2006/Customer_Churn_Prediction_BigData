#!/usr/bin/env bash
set -euo pipefail

# Script này không format NameNode vì format có thể làm mất toàn bộ metadata HDFS.
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-11-openjdk-amd64}"
export HADOOP_HOME="${HADOOP_HOME:-/home/ductr/hadoop-3.3.6}"
export HADOOP_CONF_DIR="${HADOOP_CONF_DIR:-$HADOOP_HOME/etc/hadoop}"
# Hadoop 3 dung pdsh neu co trong WSL; neu khong chi ro ssh, pdsh co the
# chon rsh va bi loi "socket: Permission denied" khi khoi dong daemon.
export PDSH_RCMD_TYPE="${PDSH_RCMD_TYPE:-ssh}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$PATH"

CHECK_ONLY=0
if [[ "${1:-}" == "--check-only" ]]; then
  CHECK_ONLY=1
fi

STREAMING_JAR="$HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.3.6.jar"

require_file() {
  local path="$1"
  local description="$2"
  if [[ ! -f "$path" ]]; then
    echo "[Hadoop] Thiếu $description: $path" >&2
    exit 1
  fi
}

require_command() {
  local command_name="$1"
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "[Hadoop] Không tìm thấy lệnh: $command_name" >&2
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
  echo "[Hadoop] $daemon_name không khởi động sau 30 giây" >&2
  return 1
}

require_file "$HADOOP_HOME/bin/hadoop" "Hadoop binary"
require_file "$HADOOP_HOME/bin/hdfs" "HDFS binary"
require_file "$HADOOP_HOME/sbin/start-dfs.sh" "script start-dfs.sh"
require_file "$HADOOP_HOME/sbin/start-yarn.sh" "script start-yarn.sh"
require_file "$STREAMING_JAR" "Hadoop Streaming JAR"
require_command java
require_command jps
require_command ssh

if ! ssh -o BatchMode=yes -o ConnectTimeout=5 localhost true >/dev/null 2>&1; then
  echo "[Hadoop] SSH localhost chưa đăng nhập không mật khẩu được." >&2
  echo "[Hadoop] Hãy kiểm tra sshd và ~/.ssh/authorized_keys." >&2
  exit 1
fi

if (( CHECK_ONLY == 1 )); then
  echo "[Hadoop] Cấu hình hợp lệ. Streaming JAR: $STREAMING_JAR"
  jps
  exit 0
fi

if ! daemon_running NameNode || ! daemon_running DataNode; then
  echo "[Hadoop] Đang khởi động HDFS..."
  "$HADOOP_HOME/sbin/start-dfs.sh"
fi
wait_for_daemon NameNode
wait_for_daemon DataNode

if ! daemon_running ResourceManager || ! daemon_running NodeManager; then
  echo "[Hadoop] Đang khởi động YARN..."
  if ! daemon_running ResourceManager; then
    "$HADOOP_HOME/sbin/yarn-daemon.sh" start resourcemanager
  fi
  if ! daemon_running NodeManager; then
    "$HADOOP_HOME/sbin/yarn-daemon.sh" start nodemanager
  fi
fi
wait_for_daemon ResourceManager
wait_for_daemon NodeManager

echo "[Hadoop] Chờ HDFS thoát safe mode..."
if ! timeout 30 hdfs dfsadmin -safemode wait >/dev/null; then
  # Single-node lab co the bi giu safe mode do replica cu bi corrupt, du
  # DataNode dang song va khong co missing block. Chi leave khi hai dieu
  # kien an toan nay deu duoc xac nhan; tuyet doi khong format NameNode.
  REPORT="$(hdfs dfsadmin -report)"
  LIVE_NODES="$(printf '%s\n' "$REPORT" | awk '/Live datanodes \(/ {gsub(/[^0-9]/, "", $3); print $3; exit}')"
  MISSING_BLOCKS="$(printf '%s\n' "$REPORT" | awk '/^[[:space:]]*Missing blocks:/ {print $3; exit}')"
  if [[ "${LIVE_NODES:-0}" -lt 1 || "${MISSING_BLOCKS:-1}" -ne 0 ]]; then
    echo "[Hadoop] Safe mode khong tu thoat va trang thai block khong an toan." >&2
    echo "[Hadoop] LiveDataNodes=${LIVE_NODES:-unknown}, MissingBlocks=${MISSING_BLOCKS:-unknown}" >&2
    exit 1
  fi
  echo "[Hadoop] Safe mode bi treo nhung DataNode song va khong mat block; dang leave safe mode."
  hdfs dfsadmin -safemode leave >/dev/null
fi
hdfs dfs -ls / >/dev/null

echo "[Hadoop] HDFS/YARN đã sẵn sàng."
jps
