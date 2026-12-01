# Usage:  source airflow_env.sh
# Sets up Airflow to use this project folder (DAG file = ./airflow_dag.py).
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
export AIRFLOW_HOME="$PROJECT_DIR/airflow_home"
export AIRFLOW__CORE__DAGS_FOLDER="$PROJECT_DIR"
export AIRFLOW__CORE__LOAD_EXAMPLES=False
export AIRFLOW__API__PORT=8080
# macOS: avoid crashes of forked task processes
export OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES
export NO_PROXY='*'
source "$PROJECT_DIR/.venv/bin/activate"
