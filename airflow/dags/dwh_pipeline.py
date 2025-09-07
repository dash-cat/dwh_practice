from datetime import datetime
from airflow import DAG
from airflow.operators.bash import BashOperator

default_args = {"owner": "you", "depends_on_past": False}

with DAG(
    dag_id="dwh_pipeline",
    start_date=datetime(2025, 1, 1),
    schedule_interval=None,      # ручной запуск; поменяй на "0 * * * *" при желании
    catchup=False,
    default_args=default_args,
    tags=["dwh", "star", "snowflake"],
) as dag:

    # все команды выполняем в корне проекта, чтобы видеть твои модули
    env_prefix = "cd /opt/dwh_practice && export PYTHONPATH=. && "

    extract_products = BashOperator(
        task_id="extract_products",
        bash_command=env_prefix + "python -m etl.extract_products",
    )

    extract_order_items = BashOperator(
        task_id="extract_order_items",
        bash_command=env_prefix + "python -m etl.extract_order_items",
    )

    load_ods_products = BashOperator(
        task_id="load_ods_products",
        bash_command=env_prefix + "python -m etl.load_ods_products",
    )

    load_ods_items = BashOperator(
        task_id="load_ods_items",
        bash_command=env_prefix + "python -m etl.load_ods_items",
    )

    build_star = BashOperator(
        task_id="build_star",
        bash_command=env_prefix + "python -m etl.build_star",
    )

    build_snowflake = BashOperator(
        task_id="build_snowflake",
        bash_command=env_prefix + "python -m etl.build_snowflake",
    )

    # зависимости
    [extract_products, extract_order_items] >> [load_ods_products, load_ods_items]
    [load_ods_products, load_ods_items] >> build_star >> build_snowflake
