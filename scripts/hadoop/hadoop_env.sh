#!/usr/bin/env bash

detect_hadoop_home() {
  if [[ -n "${HADOOP_HOME:-}" && -x "$HADOOP_HOME/bin/hadoop" ]]; then
    printf '%s\n' "$HADOOP_HOME"
    return 0
  fi
  local candidate
  for candidate in \
    "$HOME/hadoop-3.3.6" \
    "$HOME/hadoop" \
    "/opt/hadoop-3.3.6" \
    "/opt/hadoop"; do
    if [[ -x "$candidate/bin/hadoop" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  echo "[Hadoop] Khong tim thay Hadoop. Hay dat bien HADOOP_HOME." >&2
  return 1
}

detect_java_home() {
  if [[ -n "${JAVA_HOME:-}" && -x "$JAVA_HOME/bin/java" ]]; then
    printf '%s\n' "$JAVA_HOME"
    return 0
  fi
  local java_path
  java_path="$(readlink -f "$(command -v java)")"
  dirname "$(dirname "$java_path")"
}

export HADOOP_HOME="$(detect_hadoop_home)"
export JAVA_HOME="$(detect_java_home)"
export HADOOP_CONF_DIR="${HADOOP_CONF_DIR:-$HADOOP_HOME/etc/hadoop}"
export HADOOP_DATA_ROOT="${HADOOP_DATA_ROOT:-$HOME/hadoop-data}"
export HADOOP_PYTHON_VENV="${HADOOP_PYTHON_VENV:-$HOME/.venvs/customer-churn-hadoop}"
export HADOOP_PYTHON="${HADOOP_PYTHON:-$HADOOP_PYTHON_VENV/bin/python}"
export STREAMING_JAR="${STREAMING_JAR:-$HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.3.6.jar}"
export PDSH_RCMD_TYPE="${PDSH_RCMD_TYPE:-ssh}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

require_hadoop_python() {
  if [[ ! -x "$HADOOP_PYTHON" ]]; then
    echo "[Hadoop] Chua co Python environment: $HADOOP_PYTHON" >&2
    echo "[Hadoop] Chay scripts/hadoop/bootstrap_hadoop_python.sh truoc." >&2
    return 1
  fi
}

create_source_bundle() {
  local repository_root="$1"
  local destination="$2"
  require_hadoop_python
  "$HADOOP_PYTHON" - "$repository_root" "$destination" <<'PY'
from pathlib import Path
import sys
import zipfile

repository = Path(sys.argv[1])
destination = Path(sys.argv[2])
with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in sorted((repository / "src").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        archive.write(path, path.relative_to(repository).as_posix())
PY
}
