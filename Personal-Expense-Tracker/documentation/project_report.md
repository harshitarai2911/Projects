# Final Project Report: FINTRACK — Personal Finance Management System

**Academic Program:** B.Tech in Computer Science and Engineering  
**Project Name:** FINTRACK (Personal Expense Tracker and Budget Dashboard)  
**Technology Stack:** Oracle Database 26ai Free (`FREEPDB1`), Python `3.14.6`, Pandas, NumPy, `oracledb`, Streamlit, Plotly, Jupyter Notebook, Power BI (DAX)

---

## 1. Project Overview & Problem Definition
FINTRACK addresses the fragmentation, data quality issues, inaccurate refund accounting, and lack of proactive budget enforcement common in manual expense spreadsheets. Detailed problem analysis and objectives are documented in [`problem_statement.md`](problem_statement.md) and [`objectives.md`](objectives.md).

## 2. Proposed Solution & System Architecture
FINTRACK implements an integrated three-layer architecture (detailed in [`system_architecture.md`](system_architecture.md)):
1. **Python Data Engineering & Categorisation (`python/`):** Cleans raw CSV files, standardises mixed dates, rejects non-positive/invalid amounts, removes duplicates, preserves missing-description rows as `Uncategorised`, separates `INCOME`, `EXPENSE`, and `REFUND`, and validates mathematical reconciliation ([`data_cleaning_report.md`](data_cleaning_report.md)).
2. **Oracle 26ai Free Database Layer (`FINTRACK` schema in `FREEPDB1`):** Stores `APP_USERS`, `CATEGORIES`, `TRANSACTIONS`, `MONTHLY_BUDGETS`, `CATEGORY_BUDGETS`, and `BUDGET_ALERTS` ([`database_schema.md`](database_schema.md), [`ER_diagram.md`](ER_diagram.md)) with refund-adjusted views and PL/SQL budget procedures/trigger ([`sql_plsql_documentation.md`](sql_plsql_documentation.md)).
3. **Interactive UI & BI Analytics (`app.py`, `powerbi/`, `notebooks/`):** A banking-style Streamlit web application ([`streamlit_user_guide.md`](streamlit_user_guide.md)) supporting both live Oracle DB mode and Local CSV/JSON mode, alongside an executed Jupyter notebook and Power BI DAX specification ([`../powerbi/dashboard_guide.md`](../powerbi/dashboard_guide.md)).

## 3. Implementation Highlights
- **Preserved Existing Data & Non-Destructive Migration:** All 4 original Oracle sample rows (`Monthly Salary ₹30,000`, `Lunch and Dinner ₹500`, `Clothing Purchase ₹2,000`, `Cab Fare ₹1,000`) and existing `2026-12` budgets were backed up and preserved untouched.
- **Safe 64-Row CSV Import & Tracking:** Added `SOURCE_TXN_ID` (with unique index `UQ_TX_USER_SOURCE`) and `PAYMENT_METHOD` to `FINTRACK.TRANSACTIONS`, imported `TXN-0001`–`TXN-0064` cleanly (total `68` Oracle rows), and excluded the 3 appended local rows (`TXN-0065`–`TXN-0067`) containing a duplicate pair.
- **Refund-Adjusted Financial Math:** Updated `CHK_TRANSACTION_TYPE` to allow `'REFUND'`, added `9` missing categories (`13` total), and updated all 5 Oracle views, `SP_GET_MONTHLY_BUDGET_STATUS`, `SP_CHECK_MONTHLY_BUDGET`, `SP_CHECK_CATEGORY_BUDGETS`, `TRG_BUDGET_ALERT`, Python analytics, Streamlit KPIs, and Power BI DAX measures so refunds deduct cleanly from gross expenses ([`KPI_definitions.md`](KPI_definitions.md)).
- **Complete Streamlit Application:** Added **Reports & Analytics** (Monthly, Category, Payment Method, Refunds, Highest/Lowest expenses, downloadable CSV reports), explicit delete confirmation, date-range filtering, editable CSV review before import, and live Oracle Database connectivity in the sidebar.

## 4. Testing & Verification Results
- **Automated Python Tests:** `17 passed, 0 failed, 0 skipped` (`pytest tests/test_edge_cases.py -v`).
- **Oracle SQL & PL/SQL Suite:** All boundary checks (`WITHIN_BUDGET`, `AT_BUDGET`, `EXCEEDED`, `NO_BUDGET_SET`), `CHECK`/`FK`/`UNIQUE` constraints, `TRG_BUDGET_ALERT`, and `VW_MONTHLY_EXPENSE_SUMMARY` refund reconciliation tests passed in `FREEPDB1`.
- **Streamlit Health Check:** Verified `200 ok` on `/_stcore/health`.
- **Full Details:** See [`testing_report.md`](testing_report.md).

## 5. Limitations & Future Scope
- Power BI Desktop is not installed on the host machine, so a binary `.pbix` file was not generated; instead, all SQL views, cleaned CSVs, DAX measures, and assembly steps are provided.
- Live Streamlit-to-Oracle interactive writes require supplying the `FINTRACK` database password at runtime via `.env` / environment variables or the sidebar connection panel.
- Future enhancements include ML-based merchant classification trained on corrected `Uncategorised` history, PDF/SMS bank statement parsing, and multi-user authentication in Streamlit.

## 6. Conclusion
FINTRACK operates as a cohesive, verified Personal Finance Management System where Python cleaning, Oracle relational integrity and PL/SQL budget validation, Streamlit workflows, and Power BI DAX calculations reconcile strictly across all layers.
