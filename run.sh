#!/usr/bin/env bash
# Run a pipeline script inside the project conda env with Java 17, from the repo root.
# Usage: ./run.sh spark/bronze.py [args...]
# Override the env location with UWI_ENV=/path/to/env.
set -euo pipefail
cd "$(dirname "$0")"
ENV="${UWI_ENV:-$(conda info --base)/envs/uwi}"
export JAVA_HOME="$ENV/lib/jvm"
export PYSPARK_PYTHON="$ENV/bin/python"
export PYTHONPATH="$PWD/spark${PYTHONPATH:+:$PYTHONPATH}"
exec "$ENV/bin/python" "$@"
