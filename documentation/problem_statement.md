# Problem Statement

Students and young professionals frequently track personal finances across fragmented spreadsheets, UPI payment histories, and bank statements. This manual approach creates four recurring problems:

1. **Unstructured and Dirty Transaction Data:** Raw bank or wallet exports contain inconsistent date formats (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`), duplicate rows, missing merchant descriptions, and malformed amounts.
2. **Time-Consuming Manual Categorisation:** Without automated keyword classification, users leave expenses uncategorised or skip tracking altogether, obscuring high-spend categories such as Food, Travel, Shopping, or Bills.
3. **Inaccurate Refund and Income Accounting:** Refunds and cashback reversals are often either omitted or miscounted as expenses or income, distorting net monthly expenditure. Similarly, mixing income credits with expenses invalidates budget utilisation metrics.
4. **Lack of Proactive Budget Enforcement:** Static spreadsheets provide no database-level integrity checks or automated PL/SQL validation to alert users when monthly or category budgets are reached (`100%`) or breached (`>100%`).

Therefore, an integrated system is required that combines **Python (Pandas/NumPy)** for automated cleaning, categorisation, and reconciliation; **Oracle SQL and PL/SQL** for relational integrity, views, and procedural budget validation; **Streamlit** for interactive day-to-day expense management; and **Power BI** for multi-page executive visual analytics.
