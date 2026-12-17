# SQL and PL/SQL Documentation

## 1. Execution Order of Database Scripts (`database/`)
1. `01_create_tables.sql` — DDL for `APP_USERS`, `CATEGORIES`, `TRANSACTIONS`, `MONTHLY_BUDGETS`, `CATEGORY_BUDGETS`, `BUDGET_ALERTS`.
2. `02_insert_sample_data.sql` — Idempotent seed data (user `1`, 13 categories, 4 sample records + 64 CSV records via `SOURCE_TXN_ID`, monthly & category budgets).
3. `03_create_views.sql` — Five refund-aware analytical views.
4. `05_budget_check.sql` — PL/SQL validation procedures and statement-level alert trigger.
5. `04_queries.sql` — Analytical SQL evaluation queries.
6. `06_test_cases.sql` — Automated SQL & PL/SQL constraint, refund, procedure, and trigger test script.

## 2. Analytical Views (`03_create_views.sql`)
- **`VW_MONTHLY_EXPENSE_SUMMARY`:** Combines all transaction months and budgeted months; returns `TOTAL_INCOME`, `GROSS_EXPENSES`, `TOTAL_REFUNDS`, `TOTAL_EXPENSES` (refund-adjusted net spend), `NET_BALANCE`, `TOTAL_BUDGET`, `BUDGET_USED_PERCENT`, and `BUDGET_STATUS`.
- **`VW_CATEGORY_EXPENSE_SUMMARY`:** Aggregates `GROSS_EXPENSE`, `REFUND_AMOUNT`, and `TOTAL_EXPENSE` (net) by `(USER_ID, CATEGORY_ID, YEAR_MONTH)`.
- **`VW_BUDGET_MONITORING`:** Monitors monthly budgets with refund-adjusted `TOTAL_EXPENSES`, `REMAINING_BUDGET`, `BUDGET_USED_PERCENT`, and `BUDGET_STATUS`.
- **`VW_CATEGORY_BUDGET_MONITORING`:** Monitors category caps against refund-adjusted category spend.
- **`VW_POWERBI_TRANSACTIONS`:** Denormalised transaction view joining `APP_USERS` and `CATEGORIES`, exposing `NET_EXPENSE_IMPACT`, `INCOME_AMOUNT`, `REFUND_AMOUNT`, `PAYMENT_METHOD`, and calendar fields.

## 3. PL/SQL Procedures & Trigger (`05_budget_check.sql`)
- **`SP_GET_MONTHLY_BUDGET_STATUS(p_user_id, p_budget_month, OUT ...)`:** Computes `GROSS_EXPENSES`, `TOTAL_REFUNDS`, `NET_EXPENSES`, `TOTAL_BUDGET`, `REMAINING_BUDGET`, `USED_PERCENT`, `STATUS` (`NO_BUDGET_SET`, `WITHIN_BUDGET`, `AT_BUDGET`, `EXCEEDED`), and `MESSAGE`. Callable directly via Python `oracledb`.
- **`SP_CHECK_MONTHLY_BUDGET(p_user_id, p_budget_month)`:** SQL*Plus / `DBMS_OUTPUT` wrapper around `SP_GET_MONTHLY_BUDGET_STATUS`.
- **`SP_CHECK_CATEGORY_BUDGETS(p_user_id, p_budget_month)`:** Loops through `CATEGORY_BUDGETS` for the specified month and prints refund-adjusted utilisation per category.
- **`TRG_BUDGET_ALERT`:** Statement-level `AFTER INSERT OR UPDATE ON TRANSACTIONS` trigger that evaluates refund-adjusted monthly and category spending and inserts non-duplicate `APPROACHING` (`85%–100%`) or `EXCEEDED` (`>100%`) records into `BUDGET_ALERTS`.
