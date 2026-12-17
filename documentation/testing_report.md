# Testing, Edge-Case Verification, and Reconciliation Report

## 1. Python Automated Test Suite (`tests/test_edge_cases.py`)
- **Runner:** `pytest 9.0.3` on Python `3.14.6`
- **Result:** **17 passed, 0 failed, 0 skipped**

| # | Test Function | Coverage Area | Result |
|---|---|---|---|
| 1 | `test_uncategorised_expenses_and_manual_override` | Keyword rules + `Uncategorised` + manual override | PASS |
| 2 | `test_refund_reduces_net_expenses` | Refund reduces net expenses (`500 - 150 = 350`) | PASS |
| 3 | `test_duplicate_transactions_removed` | Mixed-date duplicate detection & audit exclusion | PASS |
| 4 | `test_missing_descriptions_handled_safely` | Null/blank descriptions preserved as `Missing Description` (`Uncategorised`) | PASS |
| 5 | `test_invalid_amounts_excluded` | Rejects `-250`, `0`, `"ABC"` with audit logging | PASS |
| 6 | `test_month_end_boundary_dates` | `31/01/2026`, `28-02-2026`, `2024-02-29` (leap year), `2026-03-31` | PASS |
| 7 | `test_expenses_exceeding_budget` | Breach detection (`29,649 > 25,000` → `EXCEEDED`, `118.6%`) | PASS |
| 8 | `test_expenses_equal_to_budget` | Exact boundary (`22,000 == 22,000` → `AT_BUDGET`, `100.0%`) | PASS |
| 9 | `test_multi_month_isolation_and_reconciliation` | 69 raw → 64 cleaned, row & net expense reconciliation, income separation | PASS |
| 10 | `test_empty_csv_files` | 0-byte and header-only CSV handling | PASS |
| 11 | `test_category_breakdown_and_powerbi_parity` | Live CSV vs `dashboard_data.csv` parity + 64-row baseline check | PASS |
| 12 | `test_highest_lowest_expense_and_balance` | `highest_expense_tx`, `lowest_expense_tx`, refunds, net balance | PASS |
| 13 | `test_transaction_builder_and_budget_parity` | Row builder, `next_transaction_id`, `call_budget_check_procedure` | PASS |
| 14 | `test_oracle_connection_failure_and_validation` | Unreachable Oracle error handling + `ValueError` on invalid amount/type | PASS |
| 15 | `test_streamlit_app_renders_all_pages` | Streamlit `AppTest` navigation across all 6 UI pages (0 exceptions) | PASS |
| 16 | `test_oracle_crud_and_import_mocked` | Mocked `oracledb` insert, update, delete & batch CSV import dedup | PASS |
| 17 | `test_streamlit_add_edit_delete_and_budget_forms` | Streamlit `AppTest` form-submit checks for Add, Edit, Delete confirmation & Budgets | PASS |

---

## 2. Oracle Database SQL & PL/SQL Verification (`database/06_test_cases.sql`)
Executed against `oracle-free` (`FREEPDB1`, schema `FINTRACK`):

1. **PL/SQL `SP_GET_MONTHLY_BUDGET_STATUS` Boundary Tests:**
   - `2026-01`: Net `23,200` vs Budget `30,000` → `WITHIN_BUDGET` (**PASS**)
   - `2026-02`: Net `22,000` vs Budget `22,000` → `AT_BUDGET` (**PASS**)
   - `2026-03`: Net `29,649` vs Budget `25,000` → `EXCEEDED` (**PASS**)
   - `2026-12`: Net `3,500` vs Budget `15,000` → `WITHIN_BUDGET` (**PASS**)
   - `2026-04`: Net `0` vs Budget `0` → `NO_BUDGET_SET` (**PASS**)
2. **Constraint & Referential Integrity Tests (Savepoint Rolled Back):**
   - Negative amount (`-100`): blocked `SQLCODE -2290` (**PASS**)
   - Zero amount (`0`): blocked `SQLCODE -2290` (**PASS**)
   - Invalid transaction type (`'TRANSFER'`): blocked `SQLCODE -2290` (**PASS**)
   - Invalid FK `USER_ID = 9999`: blocked `SQLCODE -2291` (**PASS**)
   - Invalid FK `CATEGORY_ID = 9999`: blocked `SQLCODE -2291` (**PASS**)
   - Duplicate `SOURCE_TXN_ID = 'TXN-0001'`: blocked `SQLCODE -1` (**PASS**)
3. **Trigger Alert Test (`TRG_BUDGET_ALERT`):**
   - Verified `BUDGET_ALERTS` increments on breach (`Alerts before=1, after=8 -> PASS`) and rolls back cleanly to savepoint.
4. **View Reconciliation (`VW_MONTHLY_EXPENSE_SUMMARY`):**
   - `2026-01`, `2026-02`, `2026-03`, `2026-12` all satisfy `TOTAL_EXPENSES = GROSS_EXPENSES - TOTAL_REFUNDS` (**PASS**).
   - Zero `INVALID` objects in `FINTRACK` schema (`all_objects WHERE status <> 'VALID'` returned `0` rows).

---

## 3. Application & Notebook Verification
- **Streamlit Headless Health Check:** `app.py` served on port `8521` returned HTTP `200 ok` on `/_stcore/health`.
- **Jupyter Notebook:** `notebooks/expense_analysis.ipynb` executed end-to-end via `nbconvert --execute` with exit code `0`.
- **Cross-Layer Consistency Check (Oracle vs Python):**
  - `2026-01`: Income `₹35,000`, Gross `₹23,350`, Refunds `₹150`, Net `₹23,200`
  - `2026-02`: Income `₹23,500`, Gross `₹22,999`, Refunds `₹999`, Net `₹22,000`
  - `2026-03`: Income `₹27,000`, Gross `₹29,999`, Refunds `₹350`, Net `₹29,649`
  - `2026-12` (Oracle preserved sample rows `1`–`4`): Income `₹30,000`, Gross `₹3,500`, Refunds `₹0`, Net `₹3,500`
