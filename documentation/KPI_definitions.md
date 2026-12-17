# KPI Definitions and Mathematical Formulas

All KPIs below are computed identically across Python (`python/monthly_analysis.py`), Oracle SQL views (`database/03_create_views.sql`), PL/SQL (`database/05_budget_check.sql`), and Power BI DAX (`powerbi/dax_measures.txt`).

| KPI Name | Definition | Formula |
|---|---|---|
| **Gross Expenses** | Sum of all `EXPENSE` transactions in the period | $\sum \text{amount}_{\text{type='EXPENSE'}}$ |
| **Total Refunds** | Sum of all `REFUND` transactions in the period | $\sum \text{amount}_{\text{type='REFUND'}}$ |
| **Total Monthly Expenses (Net)** | Actual spending after deducting refunds; excludes `INCOME` | $\text{Gross Expenses} - \text{Total Refunds}$ |
| **Total Income** | Sum of all `INCOME` credits in the period | $\sum \text{amount}_{\text{type='INCOME'}}$ |
| **Net Savings** | Surplus or deficit for the reporting month | $\text{Total Income} - \text{Total Monthly Expenses}$ |
| **Remaining Monthly Budget** | Unspent balance against allocated monthly target | $\text{Allocated Budget} - \text{Total Monthly Expenses}$ |
| **Budget Utilisation %** | Percentage of allocated monthly budget consumed | $\left(\frac{\text{Total Monthly Expenses}}{\text{Allocated Budget}}\right) \times 100$ |
| **Average Daily Spending** | Daily burn rate across exact calendar days in the month | $\frac{\text{Total Monthly Expenses}}{\text{Calendar Days in Month}}$ |
| **Highest Spending Category** | Category with maximum positive net expense in the month | $\arg\max_{c} \text{Net Expense}(c)$ |
| **Number of Transactions** | Count of all cleaned transactions (`EXPENSE`, `REFUND`, `INCOME`) | $\text{COUNT}(\text{transaction\_id})$ |

## Budget Status Classification Rules

- `NO_BUDGET_SET`: $\text{Allocated Budget} \le 0$
- `EXCEEDED`: $\text{Net Expenses} > \text{Allocated Budget}$
- `AT_BUDGET`: $|\text{Net Expenses} - \text{Allocated Budget}| < 0.01$ (exact 100% boundary)
- `WITHIN_BUDGET`: $\text{Net Expenses} < \text{Allocated Budget}$ (with caution alert displayed when Utilisation $\ge 85\%$)
