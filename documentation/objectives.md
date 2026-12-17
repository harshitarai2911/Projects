# Project Objectives

The **Personal Expense Tracker and Budget Dashboard** aims to achieve the following technical and functional objectives:

1. **Automated Data Cleaning & Reconciliation:** Load raw CSV transaction exports, standardise date formats, validate strictly positive transaction amounts, handle missing descriptions, eliminate duplicate records, and produce a verifiable reconciliation report proving cleaned totals match source records minus documented exclusions.
2. **Rule-Based Automatic Categorisation:** Classify transaction descriptions into `Food`, `Travel`, `Shopping`, `Education`, `Healthcare`, `Entertainment`, `Bills`, `Rent`, `Groceries`, and `Others` using keyword rules, assigning `Uncategorised` when no match exists and allowing manual correction.
3. **Accurate Transaction Type Separation:** Distinguish `EXPENSE`, `INCOME`, and `REFUND` transactions so that refunds reduce net expenses (`net_expense_impact = -amount`) and income is tracked separately (`net_expense_impact = 0`).
4. **Relational Oracle Database & PL/SQL Validation:** Design a normalised 5-table Oracle schema (`USERS`, `CATEGORIES`, `TRANSACTIONS`, `MONTHLY_BUDGETS`, `CATEGORY_BUDGETS`) plus `BUDGET_ALERTS`, analytical SQL views, and PL/SQL stored procedures (`SP_CHECK_MONTHLY_BUDGET`, `SP_CHECK_CATEGORY_BUDGETS`) with a compound trigger (`TRG_TRANSACTIONS_BUDGET_ALERT`).
5. **Interactive Banking-Style Web Application:** Build a responsive Streamlit interface for dashboard KPIs, adding/editing/deleting transactions, uploading raw CSVs, configuring monthly/category budgets, and inspecting SQL/PLSQL logic.
6. **Executive Power BI Reporting:** Prepare a Power BI-ready dataset (`dashboard_data.csv`), SQL views (`VW_POWERBI_TRANSACTIONS`), DAX measures, and a 3-page dashboard blueprint covering Financial Overview, Expense Analysis, and Budget Monitoring.
7. **Comprehensive Edge-Case Verification:** Validate all 10 critical edge cases through automated `pytest` tests and Oracle PL/SQL verification scripts.
