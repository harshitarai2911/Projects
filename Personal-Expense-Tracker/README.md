# FINTRACK — Personal Expense Tracker and Budget Dashboard

A full-stack personal finance management system integrating **Oracle Database 26ai Free** (`FINTRACK` schema in `FREEPDB1`), **Python** (`pandas`, `numpy`, `oracledb`), **Streamlit**, **Jupyter Notebook**, and **Power BI** analytics.

---

## Project Folder Structure

```text
Personal-Expense-Tracker/
│
├── app.py                              # Banking-style Streamlit web app (Oracle + Local dual mode)
├── requirements.txt                    # Python dependencies (incl. oracledb, python-dotenv)
├── README.md                           # Setup, Oracle connection & demonstration guide
├── .env.example                        # Environment variable template (no credentials committed)
├── .gitignore
│
├── data/
│   ├── sample_expenses.csv             # Raw sample dataset (69 rows incl. edge-case anomalies)
│   ├── cleaned_expenses.csv            # Cleaned & active local ledger
│   └── budgets.json                    # Monthly & category budget targets for Local Mode
│
├── python/
│   ├── __init__.py
│   ├── data_cleaning.py                # Pandas/NumPy cleaning, validation & reconciliation pipeline
│   ├── expense_categorisation.py       # Rule-based keyword classifier with manual override
│   ├── monthly_analysis.py             # KPIs, refund-adjusted totals & PL/SQL parity logic
│   └── db_connector.py                 # Live Oracle CRUD/PLSQL connector + Local fallback
│
├── database/
│   ├── 01_create_tables.sql            # Oracle DDL (APP_USERS, CATEGORIES, TRANSACTIONS, etc.)
│   ├── 02_insert_sample_data.sql       # Idempotent seed script (4 sample + 64 CSV transactions)
│   ├── 03_create_views.sql             # 5 refund-adjusted Oracle reporting views
│   ├── 04_queries.sql                  # Analytical SQL queries (income, refunds, budgets, trends)
│   ├── 05_budget_check.sql             # PL/SQL procedures & TRG_BUDGET_ALERT trigger
│   └── 06_test_cases.sql               # Automated Oracle SQL & PL/SQL verification suite
│
├── powerbi/
│   ├── dax_measures.txt                # DAX measures synced with FINTRACK Oracle views & CSV
│   ├── dashboard_guide.md              # Step-by-step 3-page Power BI Desktop guide
│   └── dashboard_data.csv              # Dashboard-ready cleaned dataset
│
├── notebooks/
│   └── expense_analysis.ipynb          # Executed EDA, cleaning & visualisation notebook
│
├── tests/
│   └── test_edge_cases.py              # Automated pytest suite (17 passing test cases)
│
└── documentation/
    ├── problem_statement.md
    ├── objectives.md
    ├── system_architecture.md
    ├── database_schema.md
    ├── ER_diagram.md
    ├── data_dictionary.md
    ├── data_cleaning_report.md
    ├── KPI_definitions.md
    ├── sql_plsql_documentation.md
    ├── python_modules.md
    ├── streamlit_user_guide.md
    ├── testing_report.md
    └── project_report.md
```

---

## Quick Start

### 1. Install Dependencies
```powershell
cd C:\Users\harsh\OneDrive\Documents\Desktop\Personal-Expense-Tracker
pip install -r requirements.txt
```

### 2. Configure Oracle Connection (Optional Live Database Mode)
Copy `.env.example` to `.env` (never commit `.env`) or set environment variables before launching:
```powershell
$env:ORACLE_USER = "FINTRACK"
$env:ORACLE_PASSWORD = "<your_fintrack_password>"
$env:ORACLE_DSN = "localhost:1521/FREEPDB1"
```
You can also enter credentials at runtime in the Streamlit sidebar (**Oracle Database Connection**). If omitted, FINTRACK runs in **Local CSV/JSON Persistence Mode**.

### 3. Run Automated Tests
```powershell
$env:PYTHONPATH = "."
pytest tests/test_edge_cases.py -v
```

### 4. Launch Streamlit Application
```powershell
streamlit run app.py
```

---

## Oracle Database Verification (`oracle-free` / `FREEPDB1`)
To re-run the SQL/PLSQL verification suite against the running Docker container:
```powershell
Get-Content -Raw database\06_test_cases.sql | docker exec -i oracle-free bash -c "cat > /tmp/06_test_cases.sql && sqlplus -S / as sysdba << 'EOF'
ALTER SESSION SET CONTAINER = FREEPDB1;
@/tmp/06_test_cases.sql
EXIT;
EOF"
```

---

## Power BI Desktop Setup
Power BI Desktop is not installed on the development host, so no `.pbix` binary file was generated. Follow [`powerbi/dashboard_guide.md`](powerbi/dashboard_guide.md) to connect Power BI Desktop to `FINTRACK.VW_POWERBI_TRANSACTIONS` (or [`powerbi/dashboard_data.csv`](powerbi/dashboard_data.csv)) and load the measures from [`powerbi/dax_measures.txt`](powerbi/dax_measures.txt).
