# Python Module Documentation

## 1. `python/expense_categorisation.py`
- `categorise_transaction(description, transaction_type, existing_category, custom_rules, force_auto)`: Classifies expenses using ordered keyword rules (`Food`, `Groceries`, `Travel`, `Shopping`, `Education`, `Healthcare`, `Entertainment`, `Bills`, `Rent`, `Others`), isolates `INCOME` as `Income`, returns `Uncategorised` when no match exists, and respects manual overrides.
- `categorise_dataframe(df, ...)`: Vectorized helper applying `categorise_transaction` across a DataFrame.

## 2. `python/data_cleaning.py`
- `parse_standard_date(value)` / `parse_valid_amount(value)`: Strict parsing and domain validation.
- `clean_transactions_dataframe(raw_df, ...)`: Returns `(cleaned_df, excluded_df, ReconciliationReport)` while guaranteeing row-count and monetary reconciliation.
- `clean_csv_file(input_path, output_path, powerbi_output_path)`: File-level runner handling empty CSVs safely and exporting `cleaned_expenses.csv` and `dashboard_data.csv`.

## 3. `python/monthly_analysis.py`
- `evaluate_budget_status(net_expenses, allocated_budget)`: Exact Python parity with Oracle `SP_GET_MONTHLY_BUDGET_STATUS`.
- `compute_monthly_kpis(df, year_month, allocated_budget)`: Returns `MonthlyKPIs` dataclass (`total_income`, `gross_expenses`, `total_refunds`, `total_monthly_expenses`, `net_savings`, `remaining_monthly_budget`, `budget_utilisation_pct`, `average_daily_spending`, `highest_spending_category`, `highest_expense_tx`, `lowest_expense_tx`, `transaction_count`).
- `compute_monthly_summary`, `compute_category_breakdown`, `compute_payment_method_breakdown`: Multi-month and categorical aggregation functions.

## 4. `python/db_connector.py`
- **Oracle Mode (`oracledb`):** `get_oracle_connection`, `check_oracle_connection`, `fetch_transactions_oracle`, `insert_transaction_oracle`, `update_transaction_oracle`, `delete_transaction_oracle`, `import_dataframe_to_oracle`, `fetch_budgets_oracle`, `upsert_monthly_budget_oracle`, `upsert_category_budgets_oracle`, `fetch_budget_alerts_oracle`, `call_budget_check_procedure`.
- **Local Mode Fallback:** `load_transactions`, `save_transactions`, `load_budgets`, `save_budgets`, `build_transaction_row`, `next_transaction_id`.
- Credentials are read strictly from environment variables (`ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_DSN`) or runtime session state — never hardcoded.
