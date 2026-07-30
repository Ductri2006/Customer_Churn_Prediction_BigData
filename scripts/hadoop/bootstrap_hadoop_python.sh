#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=hadoop_env.sh
source "$SCRIPT_DIR/hadoop_env.sh"

if [[ ! -x "$HADOOP_PYTHON" ]]; then
  mkdir -p "$(dirname "$HADOOP_PYTHON_VENV")"
  python3 -m venv "$HADOOP_PYTHON_VENV"
fi

if ! "$HADOOP_PYTHON" -c "import joblib,numpy,pandas,sklearn" >/dev/null 2>&1; then
  "$HADOOP_PYTHON" -m pip install --upgrade pip
  "$HADOOP_PYTHON" -m pip install \
    "joblib>=1.4,<2.0" \
    "numpy>=2.0,<3.0" \
    "pandas>=2.2,<4.0" \
    "scikit-learn>=1.4,<2.0"
fi

"$HADOOP_PYTHON" - <<'PY'
import joblib
import numpy
import pandas
import sklearn

print(
    "[Hadoop] Python san sang:",
    f"numpy={numpy.__version__}",
    f"pandas={pandas.__version__}",
    f"scikit-learn={sklearn.__version__}",
    f"joblib={joblib.__version__}",
)
PY
