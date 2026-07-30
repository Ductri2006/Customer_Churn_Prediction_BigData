#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"

INITIALIZE=0
if [[ "${1:-}" == "--initialize-if-empty" ]]; then
  INITIALIZE=1
elif [[ $# -gt 0 ]]; then
  echo "Usage: configure_single_node.sh [--initialize-if-empty]" >&2
  exit 2
fi

NAME_DIR="$HADOOP_DATA_ROOT/dfs/name"
DATA_DIR="$HADOOP_DATA_ROOT/dfs/data"
YARN_LOCAL_DIR="$HADOOP_DATA_ROOT/yarn/local"
YARN_LOG_DIR="$HADOOP_DATA_ROOT/yarn/log"
mkdir -p "$NAME_DIR" "$DATA_DIR" "$YARN_LOCAL_DIR" "$YARN_LOG_DIR"

backup_once() {
  local path="$1"
  if [[ -f "$path" && ! -f "$path.concept1.bak" ]]; then
    cp "$path" "$path.concept1.bak"
  fi
}

for config_name in core-site.xml hdfs-site.xml mapred-site.xml yarn-site.xml; do
  backup_once "$HADOOP_CONF_DIR/$config_name"
done

cat > "$HADOOP_CONF_DIR/core-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property>
    <name>fs.defaultFS</name>
    <value>hdfs://localhost:9000</value>
  </property>
  <property>
    <name>hadoop.tmp.dir</name>
    <value>$HADOOP_DATA_ROOT/tmp</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_CONF_DIR/hdfs-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property>
    <name>dfs.replication</name>
    <value>1</value>
  </property>
  <property>
    <name>dfs.namenode.name.dir</name>
    <value>file://$NAME_DIR</value>
  </property>
  <property>
    <name>dfs.datanode.data.dir</name>
    <value>file://$DATA_DIR</value>
  </property>
  <property>
    <name>dfs.permissions.enabled</name>
    <value>false</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_CONF_DIR/mapred-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property>
    <name>mapreduce.framework.name</name>
    <value>yarn</value>
  </property>
  <property>
    <name>mapreduce.map.memory.mb</name>
    <value>512</value>
  </property>
  <property>
    <name>mapreduce.reduce.memory.mb</name>
    <value>768</value>
  </property>
  <property>
    <name>mapreduce.map.java.opts</name>
    <value>-Xmx384m</value>
  </property>
  <property>
    <name>mapreduce.reduce.java.opts</name>
    <value>-Xmx512m</value>
  </property>
  <property>
    <name>yarn.app.mapreduce.am.env</name>
    <value>HADOOP_MAPRED_HOME=$HADOOP_HOME</value>
  </property>
  <property>
    <name>mapreduce.map.env</name>
    <value>HADOOP_MAPRED_HOME=$HADOOP_HOME</value>
  </property>
  <property>
    <name>mapreduce.reduce.env</name>
    <value>HADOOP_MAPRED_HOME=$HADOOP_HOME</value>
  </property>
</configuration>
EOF

cat > "$HADOOP_CONF_DIR/yarn-site.xml" <<EOF
<?xml version="1.0"?>
<configuration>
  <property>
    <name>yarn.resourcemanager.hostname</name>
    <value>localhost</value>
  </property>
  <property>
    <name>yarn.nodemanager.aux-services</name>
    <value>mapreduce_shuffle</value>
  </property>
  <property>
    <name>yarn.nodemanager.resource.memory-mb</name>
    <value>4096</value>
  </property>
  <property>
    <name>yarn.scheduler.maximum-allocation-mb</name>
    <value>2048</value>
  </property>
  <property>
    <name>yarn.scheduler.minimum-allocation-mb</name>
    <value>128</value>
  </property>
  <property>
    <name>yarn.nodemanager.resource.cpu-vcores</name>
    <value>4</value>
  </property>
  <property>
    <name>yarn.nodemanager.vmem-check-enabled</name>
    <value>false</value>
  </property>
  <property>
    <name>yarn.nodemanager.pmem-check-enabled</name>
    <value>false</value>
  </property>
  <property>
    <name>yarn.nodemanager.local-dirs</name>
    <value>$YARN_LOCAL_DIR</value>
  </property>
  <property>
    <name>yarn.nodemanager.log-dirs</name>
    <value>$YARN_LOG_DIR</value>
  </property>
</configuration>
EOF

if [[ ! -f "$NAME_DIR/current/VERSION" ]]; then
  if (( INITIALIZE != 1 )); then
    echo "[Hadoop] NameNode chua duoc khoi tao tai $NAME_DIR." >&2
    echo "[Hadoop] Chay lai voi --initialize-if-empty." >&2
    exit 1
  fi
  if find "$NAME_DIR" -mindepth 1 -print -quit | grep -q .; then
    echo "[Hadoop] Tu choi format vi name directory khong rong: $NAME_DIR" >&2
    exit 1
  fi
  "$HADOOP_HOME/bin/hdfs" namenode -format -nonInteractive
fi

echo "[Hadoop] Single-node config san sang."
echo "[Hadoop] HADOOP_HOME=$HADOOP_HOME"
echo "[Hadoop] HADOOP_DATA_ROOT=$HADOOP_DATA_ROOT"
