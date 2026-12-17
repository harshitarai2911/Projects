# System Architecture & Technology Stack

## 1. End-to-End Architecture

```mermaid
flowchart TB
    subgraph DataLayer["1. Ingestion & Data Processing (Python)"]
        CSV["Raw CSV Uploads / sample_expenses.csv"] --> CLEAN["data_cleaning.py\n(Dates, Amounts, Dedup, Reconciliation)"]
        CLEAN --> CAT["expense_categorisation.py\n(Keyword Classifier + Manual Override)"]
    end

    subgraph OracleLayer["2. Database Governance (Oracle 26ai Free - FREEPDB1 / FINTRACK)"]
        TBL["Tables: APP_USERS, CATEGORIES, TRANSACTIONS,\nMONTHLY_BUDGETS, CATEGORY_BUDGETS, BUDGET_ALERTS"]
        VW["Views: VW_MONTHLY_EXPENSE_SUMMARY, VW_CATEGORY_EXPENSE_SUMMARY,\nVW_BUDGET_MONITORING, VW_CATEGORY_BUDGET_MONITORING, VW_POWERBI_TRANSACTIONS"]
        PLSQL["PL/SQL: SP_GET_MONTHLY_BUDGET_STATUS, SP_CHECK_MONTHLY_BUDGET,\nSP_CHECK_CATEGORY_BUDGETS, TRG_BUDGET_ALERT"]
        TBL --> VW
        TBL --> PLSQL
    end

    subgraph AppLayer["3. Application & Analytics Layer"]
        CONN["db_connector.py\n(oracledb + Local CSV/JSON Fallback)"]
        ST["Streamlit Dashboard (app.py)\nDashboard, CRUD, CSV Import, Budgets, Reports"]
        PBI["Power BI Assets (powerbi/)\ndashboard_data.csv, dax_measures.txt, dashboard_guide.md"]
        NB["Jupyter Notebook\nnotebooks/expense_analysis.ipynb"]
    end

    CAT --> CONN
    CONN <--> TBL
    CONN <--> VW
    CONN <--> PLSQL
    CONN <--> ST
    VW --> PBI
    CLEAN --> PBI
    CLEAN --> NB
```

## 2. Technology Stack

| Component | Technology / Version | Role in FINTRACK |
|---|---|---|
| **Database RDBMS** | Oracle Database 26ai Free (`oracle-free` Docker, `FREEPDB1`) | Relational storage, integrity constraints, views, PL/SQL validation, trigger alerts |
| **Database Driver** | `oracledb` (Python thin mode) | Secure SQL/PLSQL execution with context-managed connections |
| **Data Engineering** | Python `3.14.6`, `pandas`, `numpy` | CSV ingestion, date/amount standardisation, deduplication, reconciliation |
| **Web Frontend** | `streamlit`, `plotly`, custom CSS | Banking-style multi-page UI for KPIs, CRUD, CSV review, budgets, reports |
| **BI & Visualisation** | Microsoft Power BI, DAX | Multi-page executive reporting blueprint (`VW_POWERBI_TRANSACTIONS` / `dashboard_data.csv`) |
| **Exploratory Analysis** | Jupyter Notebook, `matplotlib`, `seaborn` | Executed EDA & visual verification notebook |
| **Quality Assurance** | `pytest`, Oracle SQL/PLSQL test scripts | Automated edge-case, constraint, refund, and reconciliation tests |
