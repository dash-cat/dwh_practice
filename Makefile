SHELL := /bin/bash

OLTP_PG ?= postgresql://app:app@localhost:5433/app
DWH_PG  ?= postgresql://dwh:dwh@localhost:5434/dwh

.PHONY: up down logs init demo psql-oltp psql-dwh gen etl dm explain

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

init:  # apply schemas & seed
	PGPASSWORD=app psql -h localhost -p 5433 -U app -d app -f sql/oltp_schema.sql
	PGPASSWORD=dwh psql -h localhost -p 5434 -U dwh -d dwh -f sql/dwh_schema.sql

psql-oltp:
	PGPASSWORD=app psql -h localhost -p 5433 -U app -d app

psql-dwh:
	PGPASSWORD=dwh psql -h localhost -p 5434 -U dwh -d dwh

gen:
	python3 scripts/gen_oltp_data.py

etl:
	python3 etl/extract_orders.py
	python3 etl/extract_customers.py
	python3 etl/load_ods.py

dm:
	python3 etl/build_dm.py

demo: gen etl dm explain

explain:
	@echo '--- DWH current rows ---'; 	PGPASSWORD=dwh psql -h localhost -p 5434 -U dwh -d dwh -c "select count(*) as ods_orders from ods.orders; select count(*) as dim_customers from dm.dim_customer where is_current=TRUE; select count(*) as fact_orders from dm.fact_orders;" ; 	echo '--- Sample fact rows ---'; 	PGPASSWORD=dwh psql -h localhost -p 5434 -U dwh -d dwh -c "select order_id, customer_sk, total_cents from dm.fact_orders order by order_id desc limit 10;"
