# FINTRACK Power BI Dashboard Implementation Guide

> **Environment Note:** Power BI Desktop is not installed on this evaluation host; therefore, no `.pbix` binary file has been generated. All datasets, Oracle reporting views, and DAX measures are verified and ready to load into Power BI Desktop.

---

## 1. Data Source Connections

### Option A: Live Oracle Database Connection (Recommended)
Connect directly to the `oracle-free` container (`localhost:1521/FREEPDB1`, schema `FINTRACK`):
1. In Power BI Desktop, select **Get Data → Oracle database**.
2. Server: `localhost:1521/FREEPDB1` (Import or DirectQuery mode).
3. Load these verified views:
   - `FINTRACK.VW_POWERBI_TRANSACTIONS`
   - `FINTRACK.VW_BUDGET_MONITORING`
   - `FINTRACK.VW_CATEGORY_BUDGET_MONITORING`

### Option B: Cleaned CSV Connection (Offline / Portable)
1. Select **Get Data → Text/CSV** → choose `powerbi/dashboard_data.csv` (exported by Streamlit / Python).
2. Confirm column types:
   - `transaction_date`: **Date**
   - `amount`, `net_expense_impact`, `income_amount`, `refund_amount`: **Fixed Decimal Number**
   - `year`, `month`, `day`, `week_of_year`: **Whole Number**

---

## 2. Data Model Relationships & Hierarchies
- Link `VW_POWERBI_TRANSACTIONS[TRANSACTION_MONTH]` (or `dashboard_data[year_month]`) to `VW_BUDGET_MONITORING[YEAR_MONTH]` (Many-to-One, Single filter direction).
- Link `CATEGORY_NAME` / `category` and `YEAR_MONTH` via a dedicated Calendar/Period bridge table (`YEAR_MONTH`) and Category dimension (`CATEGORIES`) when combining monthly and category budgets.
- Create a **Date Hierarchy**: `YEAR` → `MONTH_NAME` → `WEEK_OF_YEAR` → `TRANSACTION_DATE`.
- Create a **Category Hierarchy**: `CATEGORY_NAME` → `DESCRIPTION`.

---

## 3. Financial & Refund Calculation Rules
All visuals and DAX measures in [`dax_measures.txt`](dax_measures.txt) follow the exact Oracle & Python definitions:
- `Total Income` = sum of `INCOME` rows
- `Total Gross Expenses` = sum of `EXPENSE` rows
- `Total Refunds` = sum of `REFUND` rows
- `Net Expenses` = `SUM(net_expense_impact)` = `Gross Expenses − Total Refunds`
- `Available Balance` = `Total Income − Net Expenses`

---

## 4. Dashboard Pages, KPIs & Visualisations

### Page 1: Financial Overview
- **KPI Cards:** `Total Income`, `Total Gross Expenses`, `Total Refunds`, `Net Expenses`, `Available Balance`, `Total Transactions`, `Budget Utilisation %`.
- **Visuals:**
  - **Clustered Column Chart:** Monthly Income vs Net Expenses (`MONTH_NAME` axis).
  - **Donut Chart:** Category-wise Net Expenses (`CATEGORY_NAME`, excluding `Income`/`Salary`).
  - **Line Chart:** Monthly Spending Trend vs `Allocated Monthly Budget`.
  - **Table:** Recent transactions with `TRANSACTION_TYPE`, `PAYMENT_METHOD`, and `NET_EXPENSE_IMPACT`.

### Page 2: Expense & Refund Analysis
- **Clustered Bar Chart:** Category-wise Net Expenses with drill-down to merchant `DESCRIPTION`.
- **Donut / Treemap:** Spending by `PAYMENT_METHOD` (`UPI`, `Net Banking`, `Credit Card`, `Debit Card`, `Cash`, `Wallet`).
- **Refund Analysis Panel:** KPI cards for `Total Refunds` and `Refund Deduction Ratio %`, plus a breakdown table of `REFUND` transactions by category and month.
- **Top/Bottom Cards:** `Highest Individual Expense` and `Lowest Individual Expense`.

### Page 3: Budget Monitoring
- **Gauge Visual:** `Net Expenses` vs `Allocated Monthly Budget`.
- **Status Card:** `[Budget Breach Status]` formatted dynamically with `[Budget Status Color]` (`EXCEEDED` Red, `AT BUDGET` Blue, `APPROACHING` Amber, `WITHIN BUDGET` Teal).
- **Clustered Bar Chart:** `Category Allocated Budget` vs `Net Expenses`.
- **Matrix Table:** Category-level `Category Remaining Budget`, `Category Budget Utilisation %`, and `Category Breach Flag`.

---

## 5. Filters, Slicers & Refresh Instructions
- Add synced slicers across all 3 pages: **Date Range**, **Reporting Month (`YEAR_MONTH`)**, **Category**, **Transaction Type**, and **Payment Method**.
- **Refreshing Data:** Click **Home → Refresh** in Power BI Desktop whenever new transactions are added in Streamlit or imported into Oracle `FINTRACK.TRANSACTIONS`, or after downloading an updated `dashboard_data.csv` from Streamlit's **Reports & Analytics** page.
