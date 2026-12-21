# Arborescence du projet (au 2026-12-21)

```text
.
├── docs
│   ├── 00_DevelopLine.md
│   ├── 01_Definitions.md
│   ├── 02_Architecture.md
│   ├── 03_Models.md
│   ├── 04_tree.md
│   ├── interfaces
│   │   ├── cli
│   │   │   └── 10_cli.md
│   │   └── gui
│   │       └── 20_gui.md
│   ├── logo.png
│   └── logo.svg
├── generated
│   ├── model.yml
│   └── reconciliation
│       ├── accounting_entries.csv
│       └── bank_transactions.csv
├── src
│   ├── cli
│   │   ├── LICENSE
│   │   ├── pyproject.toml
│   │   ├── README.md
│   │   └── src
│   │       └── concordia
│   │           ├── cli.py
│   │           ├── commands
│   │           │   ├── _common.py
│   │           │   ├── config
│   │           │   │   ├── cli
│   │           │   │   │   ├── address.py
│   │           │   │   │   ├── erase.py
│   │           │   │   │   ├── __init__.py
│   │           │   │   │   ├── ports.py
│   │           │   │   │   ├── show.py
│   │           │   │   │   └── token.py
│   │           │   │   ├── default.json
│   │           │   │   ├── elevation.py
│   │           │   │   ├── __init__.py
│   │           │   │   ├── keyring_helper.py
│   │           │   │   ├── storage_helper.py
│   │           │   │   └── storage.py
│   │           │   ├── health.py
│   │           │   ├── __init__.py
│   │           │   ├── model.py
│   │           │   ├── ports.py
│   │           │   └── run.py
│   │           ├── __init__.py
│   │           ├── output.py
│   │           └── templates
│   │               ├── model.json
│   │               ├── model.yml
│   │               └── README.md
│   ├── core
│   │   ├── api_ai
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-ai.sh
│   │   ├── api_conf
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   └── start-conf.sh
│   │   ├── api_core
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   ├── model.py
│   │   │   ├── run.py
│   │   │   └── start-core.sh
│   │   ├── api_input
│   │   │   ├── __init__.py
│   │   │   ├── input.py
│   │   │   ├── main.py
│   │   │   └── start-input.sh
│   │   ├── api_output
│   │   │   ├── __init__.py
│   │   │   ├── main.py
│   │   │   ├── output.py
│   │   │   └── start-output.sh
│   │   ├── conf
│   │   │   ├── api.py
│   │   │   ├── app.py
│   │   │   ├── database.py
│   │   │   └── __init__.py
│   │   ├── config.yml
│   │   ├── containerfile.core
│   │   ├── entrypoint.sh
│   │   ├── exc
│   │   │   ├── api.py
│   │   │   ├── data.py
│   │   │   └── __init__.py
│   │   ├── functions
│   │   │   ├── export.py
│   │   │   ├── __init__.py
│   │   │   ├── normalize.py
│   │   │   ├── reconciliation.py
│   │   │   ├── rules
│   │   │   │   ├── booleal.py
│   │   │   │   ├── datal.py
│   │   │   │   ├── general.py
│   │   │   │   ├── __init__.py
│   │   │   │   ├── numerical.py
│   │   │   │   └── stringal.py
│   │   │   ├── transformation
│   │   │   │   ├── booleal.py
│   │   │   │   ├── datal.py
│   │   │   │   ├── dataset.py
│   │   │   │   ├── general.py
│   │   │   │   ├── __init__.py
│   │   │   │   ├── numerical.py
│   │   │   │   └── stringal.py
│   │   │   └── validate_model.py
│   │   ├── models
│   │   │   ├── contracts
│   │   │   │   ├── __init__.py
│   │   │   │   ├── input.py
│   │   │   │   ├── model.py
│   │   │   │   └── run.py
│   │   │   ├── database
│   │   │   │   ├── bronze.py
│   │   │   │   ├── __init__.py
│   │   │   │   ├── model.py
│   │   │   │   ├── run.py
│   │   │   │   └── silver.py
│   │   │   └── __init__.py
│   │   ├── personalized
│   │   │   └── __init__.py
│   │   ├── pyproject.toml
│   │   ├── repositories
│   │   │   ├── __init__.py
│   │   │   ├── input.py
│   │   │   ├── model.py
│   │   │   └── run.py
│   │   ├── requirements.txt
│   │   ├── security
│   │   │   ├── __init__.py
│   │   │   └── main.py
│   │   ├── supervisor
│   │   │   └── supervisord.conf
│   │   └── workers
│   │       ├── __init__.py
│   │       └── run.py
│   └── ui
│       ├── api_ui
│       │   └── __init__.py
│       └── containerfile.ui
├── tests
│   ├── cli
│   │   ├── README.md
│   │   ├── run_instance_tests.ps1
│   │   ├── run_instance_tests.sh
│   │   ├── test_config
│   │   │   ├── test_cli.py
│   │   │   └── test_instance.py
│   │   ├── test_health.py
│   │   ├── test_model.py
│   │   ├── test_output.py
│   │   ├── test_ports.py
│   │   └── test_run.py
│   ├── core
│   │   ├── conftest.py
│   │   ├── run_core_tests.ps1
│   │   ├── run_core_tests.sh
│   │   ├── test_conf.py
│   │   ├── test_dataset_run.py
│   │   ├── test_health_routes.py
│   │   ├── test_input_normalize.py
│   │   ├── test_input_repository.py
│   │   ├── test_input_routes.py
│   │   ├── test_model_contract.py
│   │   ├── test_output_export.py
│   │   ├── test_reconciliation.py
│   │   ├── test_rules
│   │   │   ├── __init__.py
│   │   │   ├── test_booleal.py
│   │   │   ├── test_datal.py
│   │   │   ├── test_general.py
│   │   │   ├── test_numerical.py
│   │   │   └── test_stringal.py
│   │   ├── test_run_execution.py
│   │   ├── test_transformations
│   │   │   ├── __init__.py
│   │   │   ├── test_booleal.py
│   │   │   ├── test_datal.py
│   │   │   ├── test_general.py
│   │   │   ├── test_numerical.py
│   │   │   └── test_stringal.py
│   │   └── test_uncovered_paths.py
│   └── fixtures
│       ├── input.csv
│       ├── input.json
│       ├── input.xlsx
│       └── reconciliation
│           └── cases.json
├── tools
│   └── generate_reconciliation_data.py
├── TODO
├── LICENSE
├── pyrightconfig.json
├── pytest.ini
├── README.md
├── requirements.test.txt
├── requirements.txt
└── result.sql
```
