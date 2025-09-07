# DWH Practice Lab

Мини-лаборатория для практики DWH/OLTP/SCD2 + (опционально) Airflow.

## Состав
- 2× PostgreSQL: `pg_oltp` (OLTP), `pg_dwh` (DWH со схемами stage/ods/dm).
- SQL-схемы: `sql/oltp_schema.sql`, `sql/dwh_schema.sql`.
- ETL-скрипты: `etl/*.py`.
- Генератор «боевых» событий для OLTP: `scripts/gen_oltp_data.py`.
- Пример DAG Airflow: `airflow/dags/dwh_practice_orders.py`.

## Запуск
```bash
docker compose up -d
make init
python3 -m pip install -r requirements.txt

# сгенерировать события и прогнать пайплайн
make demo

# посмотреть результат
make explain
```

Adminer: http://localhost:8080
- pg_oltp: System=PostgreSQL, Server=pg_oltp, Username=app, Password=app, Database=app
- pg_dwh : System=PostgreSQL, Server=pg_dwh,  Username=dwh, Password=dwh, Database=dwh

## Что тренируем
- Инкрементальная выгрузка по `updated_at` → stage.
- Идемпотентный upsert в ODS.
- **SCD2** (закрытие версии + вставка новой) для клиентов.
- Построение фактовой таблицы с текущими измерениями.
- Базовая оркестрация DAG (через BashOperator) — при желании запустить в Airflow.
