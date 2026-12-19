PYTHON ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)
DBT ?= $(shell if [ -x .venv/bin/dbt ]; then echo .venv/bin/dbt; else echo dbt; fi)
DBT_DIR := dbt_project

.PHONY: demo test fetch clean

demo:
	$(PYTHON) scripts/load_duckdb.py --data-dir data/sample --db data/permian.duckdb
	$(DBT) build --project-dir $(DBT_DIR) --profiles-dir $(DBT_DIR) --exclude fct_decline_forecasts fct_parent_child_pairs
	PYTHONPATH=src $(PYTHON) scripts/run_pipeline.py --db data/permian.duckdb --out docs/data/dashboard.json
	$(DBT) build --project-dir $(DBT_DIR) --profiles-dir $(DBT_DIR)

test:
	PYTHONPATH=src $(PYTHON) -m pytest -v
	$(DBT) test --project-dir $(DBT_DIR) --profiles-dir $(DBT_DIR)

fetch:
	$(PYTHON) scripts/fetch_data.py --counties 329,317,389 --max-wells-per-county 50 --out-dir data/raw

clean:
	rm -rf data/permian.duckdb data/permian.duckdb.wal dbt_project/target dbt_project/logs
