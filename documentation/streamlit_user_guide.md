# Streamlit User Guide (`app.py`)

## 1. Launching the Application
```powershell
cd C:\Users\harsh\OneDrive\Documents\Desktop\Personal-Expense-Tracker
C:\Users\harsh\anaconda3\python.exe -m streamlit run app.py
```

## 2. Connecting to Live Oracle Database (Optional)
By default, FINTRACK starts in **Local CSV/JSON Persistence Mode** if `ORACLE_PASSWORD` is not set.
To connect live to Oracle 26ai Free (`oracle-free` / `FREEPDB1`):
- Set `ORACLE_USER=FINTRACK`, `ORACLE_DSN=localhost:1521/FREEPDB1`, and `ORACLE_PASSWORD` in your environment (or `.env`), **or**
- Expand **Oracle Database Connection** in the left sidebar, enter your credentials, and click **Connect to Oracle**.

## 3. Navigation Modules
1. **Dashboard:** Displays all 8 primary KPIs (`Total Income`, `Total Expenses (Gross)`, `Total Refunds`, `Net Expenses`, `Available Balance`, `Monthly Budget`, `Remaining Budget`, `Budget Utilisation %`), Income vs Net Expenses chart, Category Donut chart, Monthly Spending Trend chart, Budget Status Indicators, and Recent Transactions.
2. **Expense Management:**
   - **Add Transaction:** Record `EXPENSE`, `INCOME`, or `REFUND` with automatic or manual category selection.
   - **Edit / Delete Transaction:** Modify fields or delete a transaction after checking the explicit deletion confirmation box.
   - **View & Filter Ledger:** Search descriptions and filter by date range, category, and transaction type.
3. **CSV Upload & Categorisation:** Upload a raw CSV, preview rows, review the Validation & Reconciliation report (including excluded rows), correct `Uncategorised` items directly in the table editor, and confirm import to Oracle or Local store.
4. **Budget Management:** Set monthly and category budgets, run PL/SQL `SP_GET_MONTHLY_BUDGET_STATUS`, monitor approaching (`85%+`) / exceeded (`>100%`) indicators, and view Oracle `BUDGET_ALERTS`.
5. **Reports & Analytics:** View monthly performance, category & payment method breakdowns, highest/lowest individual expenses, dedicated refunds table, and download CSV reports.
6. **Oracle SQL & PL/SQL:** Inspect all 6 database scripts and verify active connection status.
