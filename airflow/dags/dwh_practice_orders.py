from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime

# Set Airflow Variable REPO_DIR with absolute path to this repo.
with DAG(
    dag_id="dwh_practice_orders",
    start_date=datetime(2025, 1, 1),
    schedule="*/10 * * * *",
    catchup=False,
    tags=["dwh-practice"],
) as dag:

    extract_orders = BashOperator(
        task_id="extract_orders",
        bash_command="cd $AIRFLOW_VAR_REPO_DIR && python3 etl/extract_orders.py",
    )

    extract_customers = BashOperator(
        task_id="extract_customers",
        bash_command="cd $AIRFLOW_VAR_REPO_DIR && python3 etl/extract_customers.py",
    )

    load_ods = BashOperator(
        task_id="load_ods",
        bash_command="cd $AIRFLOW_VAR_REPO_DIR && python3 etl/load_ods.py",
    )

    build_dm = BashOperator(
        task_id="build_dm",
        bash_command="cd $AIRFLOW_VAR_REPO_DIR && python3 etl/build_dm.py",
    )

    [extract_orders, extract_customers] >> load_ods >> build_dm
