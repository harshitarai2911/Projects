"""FINTRACK — Personal Expense Tracker & Budget Dashboard (Streamlit App).

Integrates Python data cleaning & automatic categorisation, live Oracle 26ai Free
(`FINTRACK` schema) CRUD & PL/SQL budget validation (with Local CSV/JSON fallback),
and Power BI-compatible reporting exports.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from python.data_cleaning import clean_csv_file, clean_transactions_dataframe
from python.db_connector import (
    CLEANED_CSV_PATH,
    POWERBI_CSV_PATH,
    SAMPLE_CSV_PATH,
    build_transaction_row,
    call_budget_check_procedure,
    check_oracle_connection,
    delete_transaction_oracle,
    ensure_initial_data,
    fetch_budget_alerts_oracle,
    fetch_budgets_oracle,
    fetch_transactions_oracle,
    import_dataframe_to_oracle,
    insert_transaction_oracle,
    is_oracle_configured,
    load_budgets,
    load_transactions,
    next_transaction_id,
    resolve_oracle_config,
    save_budgets,
    save_transactions,
    update_transaction_oracle,
    upsert_category_budgets_oracle,
    upsert_monthly_budget_oracle,
)
from python.expense_categorisation import (
    DEFAULT_KEYWORD_RULES,
    EXPENSE_CATEGORIES,
    PAYMENT_METHODS,
    TRANSACTION_TYPES,
    VALID_CATEGORIES,
    categorise_transaction,
)
from python.monthly_analysis import (
    compute_category_breakdown,
    compute_monthly_kpis,
    compute_monthly_summary,
    compute_payment_method_breakdown,
)

# ---------------------------------------------------------------------------
# Page Configuration & Clean Banking-Style Theme CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FINTRACK | Personal Finance & Budget Dashboard",
    page_icon="F",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .stApp {
        background-color: #F4F7FA;
        color: #0F2942;
        font-family: 'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif;
    }

    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0B1F33 0%, #0F2942 100%);
        color: #FFFFFF;
    }
    section[data-testid="stSidebar"] * {
        color: #E2E8F0;
    }
    section[data-testid="stSidebar"] div[data-baseweb="select"] *,
    section[data-testid="stSidebar"] input {
        color: #0F2942 !important;
    }

    .hero-banner {
        background: linear-gradient(135deg, #0F2942 0%, #164E63 65%, #0D9488 100%);
        padding: 1.35rem 1.75rem;
        border-radius: 12px;
        color: #FFFFFF;
        margin-bottom: 1.2rem;
        box-shadow: 0 6px 18px rgba(15, 41, 66, 0.12);
    }
    .hero-title {
        font-size: 1.5rem;
        font-weight: 700;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .hero-subtitle {
        font-size: 0.9rem;
        color: #CCFBF1;
        margin-top: 0.25rem;
    }

    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #0D9488;
        border-radius: 10px;
        padding: 0.95rem 1.1rem;
        box-shadow: 0 2px 8px rgba(15, 41, 66, 0.05);
        height: 100%;
    }
    .kpi-card.navy { border-top-color: #0F2942; }
    .kpi-card.teal { border-top-color: #0D9488; }
    .kpi-card.amber { border-top-color: #D97706; }
    .kpi-card.danger { border-top-color: #DC2626; }
    .kpi-label {
        font-size: 0.74rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748B;
        margin-bottom: 0.3rem;
    }
    .kpi-value {
        font-size: 1.35rem;
        font-weight: 700;
        color: #0F2942;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 0.76rem;
        color: #475569;
        margin-top: 0.28rem;
    }

    .status-pill {
        display: inline-block;
        padding: 0.25rem 0.7rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 700;
        letter-spacing: 0.03em;
    }
    .status-ok { background: #CCFBF1; color: #0F766E; }
    .status-warn { background: #FEF3C7; color: #B45309; }
    .status-at { background: #E0F2FE; color: #0369A1; }
    .status-breach { background: #FEE2E2; color: #B91C1C; }

    .section-header {
        font-size: 1.02rem;
        font-weight: 700;
        color: #0F2942;
        margin: 0.8rem 0 0.5rem 0;
        padding-bottom: 0.3rem;
        border-bottom: 2px solid #E2E8F0;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

NAVY = "#0F2942"
TEAL = "#0D9488"
CRIMSON = "#DC2626"
PLOT_PALETTE = [
    "#0F2942",
    "#0D9488",
    "#2563EB",
    "#0891B2",
    "#10B981",
    "#F59E0B",
    "#6366F1",
    "#EC4899",
    "#64748B",
    "#84CC16",
    "#EF4444",
]


def fmt_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}₹{abs(value):,.2f}"


def render_kpi_card(label: str, value: str, sub: str, accent: str = "teal") -> None:
    st.markdown(
        f"""
        <div class="kpi-card {accent}">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(status: str, util_pct: float) -> str:
    if status == "EXCEEDED":
        return '<span class="status-pill status-breach">EXCEEDED (&gt;100%)</span>'
    if status == "AT_BUDGET":
        return '<span class="status-pill status-at">AT BUDGET (100%)</span>'
    if status == "NO_BUDGET_SET":
        return '<span class="status-pill status-warn">NO BUDGET SET</span>'
    if util_pct >= 85.0:
        return '<span class="status-pill status-warn">APPROACHING LIMIT (85%+)</span>'
    return '<span class="status-pill status-ok">WITHIN BUDGET</span>'


# ---------------------------------------------------------------------------
# Sidebar Navigation & Oracle / Local Data Source Selection
# ---------------------------------------------------------------------------
ensure_initial_data()

if "oracle_session_cfg" not in st.session_state:
    st.session_state["oracle_session_cfg"] = None

with st.sidebar:
    st.markdown("## FINTRACK")
    st.caption("Personal Finance Management System")
    st.divider()

    page = st.radio(
        "Navigation",
        options=[
            "Dashboard",
            "Expense Management",
            "CSV Upload & Categorisation",
            "Budget Management",
            "Reports & Analytics",
            "Oracle SQL & PL/SQL",
        ],
        index=0,
    )

    st.divider()
    with st.expander("Oracle Database Connection"):
        default_cfg = resolve_oracle_config(st.session_state.get("oracle_session_cfg"))
        ora_user = st.text_input("Oracle User", value=default_cfg["user"], key="ora_user_in")
        ora_pass = st.text_input("Oracle Password", type="password", value=default_cfg["password"], key="ora_pass_in")
        ora_dsn = st.text_input("Oracle DSN", value=default_cfg["dsn"], key="ora_dsn_in")
        if st.button("Connect to Oracle", width="stretch"):
            ok, msg = check_oracle_connection(ora_user, ora_pass, ora_dsn)
            if ok:
                st.session_state["oracle_session_cfg"] = {"user": ora_user, "password": ora_pass, "dsn": ora_dsn}
                st.success(msg)
            else:
                st.session_state["oracle_session_cfg"] = None
                st.error(msg)
        if st.session_state.get("oracle_session_cfg") and st.button("Disconnect Oracle", width="stretch"):
            st.session_state["oracle_session_cfg"] = None
            st.info("Switched to Local CSV/JSON Mode.")

    active_oracle_cfg = st.session_state.get("oracle_session_cfg") or (
        resolve_oracle_config() if is_oracle_configured() else None
    )
    oracle_connected = False
    oracle_status_msg = "Local CSV/JSON Mirror"
    if active_oracle_cfg:
        oracle_connected, oracle_status_msg = check_oracle_connection(
            active_oracle_cfg["user"], active_oracle_cfg["password"], active_oracle_cfg["dsn"]
        )

# Load active dataset from Oracle when connected, else Local CSV/JSON
with st.spinner("Loading financial records..."):
    if oracle_connected and active_oracle_cfg:
        try:
            transactions_df = fetch_transactions_oracle(user_id=1, oracle_config=active_oracle_cfg)
            budgets_data = fetch_budgets_oracle(user_id=1, oracle_config=active_oracle_cfg)
            data_source_label = f"Oracle 26ai Free ({active_oracle_cfg['dsn']})"
        except Exception as exc:
            st.warning(f"Oracle read failed, falling back to Local Mode: {exc}")
            oracle_connected = False
            transactions_df = load_transactions()
            budgets_data = load_budgets()
            data_source_label = "Local CSV/JSON Store"
    else:
        transactions_df = load_transactions()
        budgets_data = load_budgets()
        data_source_label = "Local CSV/JSON Store"

with st.sidebar:
    available_months = sorted(
        set(transactions_df["year_month"].dropna().astype(str).tolist())
        | set(budgets_data.get("monthly_budgets", {}).keys()),
        reverse=True,
    )
    if not available_months:
        available_months = [datetime.today().strftime("%Y-%m")]

    selected_month = st.selectbox(
        "Active Reporting Month",
        options=available_months,
        index=0,
    )

    st.divider()
    if oracle_connected:
        st.success(f"Connected: {oracle_status_msg}")
    else:
        st.info("Mode: Local CSV/JSON Persistence")
        if st.button("Reset Local Sample Dataset", width="stretch"):
            clean_csv_file(SAMPLE_CSV_PATH, output_path=CLEANED_CSV_PATH, powerbi_output_path=POWERBI_CSV_PATH)
            st.success("Sample dataset restored.")
            st.rerun()


# ---------------------------------------------------------------------------
# Header Banner
# ---------------------------------------------------------------------------
st.markdown(
    f"""
    <div class="hero-banner">
        <div class="hero-title">FINTRACK: Personal Expense Tracker &amp; Budget Dashboard</div>
        <div class="hero-subtitle">
            Data Source: <b>{data_source_label}</b> &bull; Reporting Month: <b>{selected_month}</b>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ===========================================================================
# 5.1 DASHBOARD
# ===========================================================================
if page == "Dashboard":
    monthly_budgets = budgets_data.get("monthly_budgets", {})
    cat_budgets = budgets_data.get("category_budgets", {}).get(selected_month, {})
    alloc_budget = float(monthly_budgets.get(selected_month, 0.0))

    kpis = compute_monthly_kpis(transactions_df, selected_month, alloc_budget)
    cat_df = compute_category_breakdown(transactions_df, selected_month, cat_budgets)
    summary_df = compute_monthly_summary(transactions_df, monthly_budgets)

    if kpis.budget_status == "EXCEEDED":
        st.error(f"**Budget Breach Alert ({selected_month}):** {kpis.alert_message}")
    elif kpis.budget_status == "AT_BUDGET":
        st.warning(f"**Budget Limit Reached ({selected_month}):** {kpis.alert_message}")
    elif kpis.budget_status == "WITHIN_BUDGET" and kpis.budget_utilisation_pct >= 85.0:
        st.warning(f"**Approaching Budget Limit ({selected_month}):** {kpis.alert_message}")
    elif kpis.budget_status == "NO_BUDGET_SET":
        st.info(f"**No Budget Configured ({selected_month}):** Configure a budget in Budget Management.")
    else:
        st.success(f"**Budget Status ({selected_month}):** {kpis.alert_message}")

    # Row 1 KPIs: Total Income, Total Expenses (Gross), Total Refunds, Net Expenses
    r1c1, r1c2, r1c3, r1c4 = st.columns(4)
    with r1c1:
        render_kpi_card("Total Income", fmt_inr(kpis.total_income), f"{kpis.income_tx_count} income entries", "teal")
    with r1c2:
        render_kpi_card("Total Expenses (Gross)", fmt_inr(kpis.gross_expenses), f"{kpis.expense_tx_count} expense entries", "navy")
    with r1c3:
        render_kpi_card("Total Refunds", fmt_inr(kpis.total_refunds), f"{kpis.refund_tx_count} refund deductions", "teal")
    with r1c4:
        render_kpi_card("Net Expenses", fmt_inr(kpis.total_monthly_expenses), "Gross Expenses - Refunds", "navy")

    st.markdown("<div style='height: 0.65rem;'></div>", unsafe_allow_html=True)

    # Row 2 KPIs: Available Balance, Monthly Budget, Remaining Budget, Budget Utilisation %
    r2c1, r2c2, r2c3, r2c4 = st.columns(4)
    with r2c1:
        render_kpi_card(
            "Available Balance",
            fmt_inr(kpis.net_savings),
            "Total Income - Net Expenses",
            "teal" if kpis.net_savings >= 0 else "danger",
        )
    with r2c2:
        render_kpi_card(
            "Monthly Budget",
            fmt_inr(kpis.allocated_budget),
            f"Avg Daily Spend: {fmt_inr(kpis.average_daily_spending)}",
            "navy",
        )
    with r2c3:
        rem_accent = "danger" if kpis.remaining_monthly_budget < 0 else ("amber" if kpis.remaining_monthly_budget == 0 else "teal")
        render_kpi_card(
            "Remaining Budget",
            fmt_inr(kpis.remaining_monthly_budget),
            f"Top Category: {kpis.highest_spending_category}",
            rem_accent,
        )
    with r2c4:
        render_kpi_card(
            "Budget Utilisation",
            f"{kpis.budget_utilisation_pct:.2f}%",
            f"{kpis.transaction_count} transactions | {kpis.budget_status.replace('_', ' ')}",
            "danger" if kpis.budget_status == "EXCEEDED" else "navy",
        )

    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)

    # Charts Row 1: Income vs Expense + Category-Wise Expense
    col_l, col_r = st.columns([1.2, 1.0])
    with col_l:
        st.markdown('<div class="section-header">Monthly Income vs Net Expenses</div>', unsafe_allow_html=True)
        if not summary_df.empty:
            fig_bar = go.Figure()
            fig_bar.add_trace(go.Bar(x=summary_df["month_name"], y=summary_df["total_income"], name="Total Income", marker_color=TEAL))
            fig_bar.add_trace(go.Bar(x=summary_df["month_name"], y=summary_df["net_expenses"], name="Net Expenses", marker_color=NAVY))
            fig_bar.update_layout(
                barmode="group",
                height=330,
                margin=dict(l=20, r=20, t=25, b=20),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis_title="Amount (₹)",
            )
            st.plotly_chart(fig_bar, width="stretch")
        else:
            st.info("No monthly transactions available yet.")

    with col_r:
        st.markdown(f'<div class="section-header">Category-Wise Net Expenses ({selected_month})</div>', unsafe_allow_html=True)
        pos_cats = cat_df[cat_df["net_expense"] > 0] if not cat_df.empty else cat_df
        if not pos_cats.empty:
            fig_pie = px.pie(pos_cats, names="category", values="net_expense", hole=0.46, color_discrete_sequence=PLOT_PALETTE)
            fig_pie.update_traces(textposition="inside", textinfo="percent+label")
            fig_pie.update_layout(height=330, margin=dict(l=15, r=15, t=25, b=15), paper_bgcolor="#FFFFFF", showlegend=False)
            st.plotly_chart(fig_pie, width="stretch")
        else:
            st.info("No net expenses recorded for this month.")

    # Charts Row 2: Spending Trend + Budget Status Indicators
    col_t1, col_t2 = st.columns([1.25, 1.0])
    with col_t1:
        st.markdown('<div class="section-header">Monthly Spending Trend vs Budget</div>', unsafe_allow_html=True)
        if not summary_df.empty:
            fig_trend = go.Figure()
            fig_trend.add_trace(
                go.Scatter(
                    x=summary_df["month_name"],
                    y=summary_df["net_expenses"],
                    mode="lines+markers+text",
                    name="Net Expenses",
                    text=[f"₹{v:,.0f}" for v in summary_df["net_expenses"]],
                    textposition="top center",
                    line=dict(color=NAVY, width=3),
                    marker=dict(size=9, color=TEAL),
                )
            )
            fig_trend.add_trace(
                go.Scatter(
                    x=summary_df["month_name"],
                    y=summary_df["allocated_budget"],
                    mode="lines+markers",
                    name="Allocated Budget",
                    line=dict(color=CRIMSON, width=2, dash="dash"),
                )
            )
            fig_trend.update_layout(
                height=320,
                margin=dict(l=20, r=20, t=25, b=20),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                yaxis_title="Amount (₹)",
            )
            st.plotly_chart(fig_trend, width="stretch")
        else:
            st.info("No trend data available.")

    with col_t2:
        st.markdown(f'<div class="section-header">Budget Status Indicators ({selected_month})</div>', unsafe_allow_html=True)
        st.markdown(f"**Monthly Status:** {status_badge_html(kpis.budget_status, kpis.budget_utilisation_pct)}", unsafe_allow_html=True)
        if kpis.allocated_budget > 0:
            st.progress(min(max(kpis.budget_utilisation_pct / 100.0, 0.0), 1.0))
            st.caption(f"{fmt_inr(kpis.total_monthly_expenses)} spent of {fmt_inr(kpis.allocated_budget)}")
        if not cat_df.empty:
            for _, row in cat_df[cat_df["allocated_budget"] > 0].head(5).iterrows():
                pct = float(row["utilisation_pct"])
                st.markdown(f"**{row['category']}**: {fmt_inr(row['net_expense'])} / {fmt_inr(row['allocated_budget'])} (`{pct:.1f}%`)")
                st.progress(min(max(pct / 100.0, 0.0), 1.0))

    st.markdown(f'<div class="section-header">Recent Transactions ({selected_month})</div>', unsafe_allow_html=True)
    month_tx = transactions_df[transactions_df["year_month"] == selected_month].sort_values(
        by=["transaction_date", "transaction_id"], ascending=[False, False]
    )
    if not month_tx.empty:
        cols_show = ["transaction_id", "transaction_date", "description", "category", "transaction_type", "payment_method", "amount", "net_expense_impact"]
        st.dataframe(month_tx[cols_show].head(12), width="stretch", hide_index=True)
    else:
        st.info("No transactions found for the selected reporting month.")


# ===========================================================================
# 5.2 EXPENSE MANAGEMENT (CRUD + Confirmation + Date/Cat/Type Filters)
# ===========================================================================
elif page == "Expense Management":
    tab_add, tab_edit, tab_view = st.tabs(["Add Transaction", "Edit / Delete Transaction", "View & Filter Ledger"])

    with tab_add:
        st.markdown('<div class="section-header">Record New Income, Expense, or Refund</div>', unsafe_allow_html=True)
        with st.form("add_tx_form", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            with c1:
                tx_date = st.date_input("Transaction Date", value=date(2026, 3, 25))
                tx_type = st.selectbox("Transaction Type", options=list(TRANSACTION_TYPES))
            with c2:
                amount = st.number_input("Amount (₹)", min_value=0.01, step=50.0, value=250.0, format="%.2f")
                payment_method = st.selectbox("Payment Method", options=list(PAYMENT_METHODS))
            with c3:
                cat_choice = st.selectbox("Category", options=["Auto"] + list(VALID_CATEGORIES) + ["Income", "Salary"])
                description = st.text_input("Description", placeholder="e.g., Swiggy Dinner, Uber Metro, Amazon...")

            if st.form_submit_button("Save Transaction", type="primary"):
                try:
                    date_str = tx_date.strftime("%Y-%m-%d")
                    if oracle_connected and active_oracle_cfg:
                        new_ora_id = insert_transaction_oracle(
                            transaction_date=date_str,
                            description=description,
                            amount=amount,
                            transaction_type=tx_type,
                            payment_method=payment_method,
                            category=cat_choice,
                            user_id=1,
                            oracle_config=active_oracle_cfg,
                        )
                        st.success(f"Saved transaction ID {new_ora_id} to Oracle Database.")
                    else:
                        new_id = next_transaction_id(transactions_df)
                        new_row = build_transaction_row(
                            transaction_id=new_id,
                            transaction_date=date_str,
                            description=description,
                            amount=amount,
                            transaction_type=tx_type,
                            payment_method=payment_method,
                            category=cat_choice,
                        )
                        updated = pd.concat([transactions_df, pd.DataFrame([new_row])], ignore_index=True)
                        save_transactions(updated)
                        st.success(f"Saved {new_id} ({new_row['category']}, {fmt_inr(new_row['amount'])}).")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Failed to save transaction: {exc}")

    with tab_edit:
        st.markdown('<div class="section-header">Edit or Delete Existing Transaction</div>', unsafe_allow_html=True)
        if transactions_df.empty:
            st.info("No transactions available.")
        else:
            sorted_df = transactions_df.sort_values(by=["transaction_date", "transaction_id"], ascending=[False, False]).reset_index(drop=True)
            labels = [
                f"{idx} | {r['transaction_id']} | {r['transaction_date']} | {r['description']} ({fmt_inr(r['amount'])}, {r['category']})"
                for idx, r in sorted_df.iterrows()
            ]
            chosen = st.selectbox("Select Transaction", options=labels)
            sel_pos = int(chosen.split(" | ")[0])
            current = sorted_df.iloc[sel_pos]

            with st.form("edit_tx_form"):
                e1, e2, e3 = st.columns(3)
                with e1:
                    new_date = st.date_input("Date", value=datetime.strptime(str(current["transaction_date"]), "%Y-%m-%d").date())
                    new_type = st.selectbox("Type", options=list(TRANSACTION_TYPES), index=list(TRANSACTION_TYPES).index(str(current["transaction_type"])))
                with e2:
                    new_amt = st.number_input("Amount (₹)", min_value=0.01, value=float(current["amount"]), format="%.2f")
                    pm_opts = list(PAYMENT_METHODS) + (["Unknown"] if str(current["payment_method"]) not in PAYMENT_METHODS else [])
                    new_pm = st.selectbox("Payment Method", options=pm_opts, index=pm_opts.index(str(current["payment_method"])))
                with e3:
                    all_cats = list(dict.fromkeys(list(VALID_CATEGORIES) + ["Income", "Salary", str(current["category"])]))
                    new_cat = st.selectbox("Category", options=all_cats, index=all_cats.index(str(current["category"])))
                    new_desc = st.text_input("Description", value=str(current["description"]))

                confirm_delete = st.checkbox(f"Confirm permanent deletion of {current['transaction_id']}")
                b_upd, b_del = st.columns(2)
                do_update = b_upd.form_submit_button("Update Transaction", type="primary", width="stretch")
                do_delete = b_del.form_submit_button("Delete Transaction", width="stretch")

                if do_update:
                    try:
                        if oracle_connected and active_oracle_cfg and "oracle_transaction_id" in current:
                            update_transaction_oracle(
                                oracle_transaction_id=int(current["oracle_transaction_id"]),
                                transaction_date=new_date.strftime("%Y-%m-%d"),
                                description=new_desc,
                                amount=new_amt,
                                transaction_type=new_type,
                                payment_method=new_pm,
                                category=new_cat,
                                user_id=1,
                                oracle_config=active_oracle_cfg,
                            )
                        else:
                            rebuilt = build_transaction_row(
                                transaction_id=str(current["transaction_id"]),
                                transaction_date=new_date.strftime("%Y-%m-%d"),
                                description=new_desc,
                                amount=new_amt,
                                transaction_type=new_type,
                                payment_method=new_pm,
                                category=new_cat,
                            )
                            idx_match = transactions_df.index[transactions_df["transaction_id"] == current["transaction_id"]][0]
                            for k, v in rebuilt.items():
                                transactions_df.at[idx_match, k] = v
                            save_transactions(transactions_df)
                        st.success(f"Updated {current['transaction_id']}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Update failed: {exc}")

                if do_delete:
                    if not confirm_delete:
                        st.warning("Please check the deletion confirmation box before deleting.")
                    else:
                        try:
                            if oracle_connected and active_oracle_cfg and "oracle_transaction_id" in current:
                                delete_transaction_oracle(
                                    oracle_transaction_id=int(current["oracle_transaction_id"]),
                                    user_id=1,
                                    oracle_config=active_oracle_cfg,
                                )
                            else:
                                remaining = transactions_df[transactions_df["transaction_id"] != current["transaction_id"]].reset_index(drop=True)
                                save_transactions(remaining)
                            st.success(f"Deleted {current['transaction_id']}.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Delete failed: {exc}")

    with tab_view:
        st.markdown('<div class="section-header">Search & Filter Transactions</div>', unsafe_allow_html=True)
        if transactions_df.empty:
            st.info("No transactions recorded yet.")
        else:
            min_dt = datetime.strptime(str(transactions_df["transaction_date"].min()), "%Y-%m-%d").date()
            max_dt = datetime.strptime(str(transactions_df["transaction_date"].max()), "%Y-%m-%d").date()
            f1, f2, f3, f4 = st.columns(4)
            with f1:
                start_dt = st.date_input("Start Date", value=min_dt, min_value=min_dt, max_value=max_dt)
                end_dt = st.date_input("End Date", value=max_dt, min_value=min_dt, max_value=max_dt)
            with f2:
                f_cats = st.multiselect("Categories", options=sorted(transactions_df["category"].unique().tolist()))
            with f3:
                f_types = st.multiselect("Transaction Types", options=list(TRANSACTION_TYPES))
            with f4:
                q = st.text_input("Search Description", placeholder="Keyword...")

            filtered = transactions_df.copy()
            filtered = filtered[
                (filtered["transaction_date"] >= start_dt.strftime("%Y-%m-%d"))
                & (filtered["transaction_date"] <= end_dt.strftime("%Y-%m-%d"))
            ]
            if f_cats:
                filtered = filtered[filtered["category"].isin(f_cats)]
            if f_types:
                filtered = filtered[filtered["transaction_type"].isin(f_types)]
            if q.strip():
                filtered = filtered[filtered["description"].str.contains(q.strip(), case=False, na=False)]

            st.caption(f"Showing {len(filtered)} of {len(transactions_df)} transactions")
            st.dataframe(
                filtered.sort_values(by=["transaction_date", "transaction_id"], ascending=[False, False]),
                width="stretch",
                hide_index=True,
            )


# ===========================================================================
# 5.3 CSV UPLOAD & CATEGORISATION
# ===========================================================================
elif page == "CSV Upload & Categorisation":
    st.markdown('<div class="section-header">CSV Upload, Validation, Categorisation & Import</div>', unsafe_allow_html=True)

    uploaded = st.file_uploader("Upload Raw Expense CSV", type=["csv"])
    use_sample = st.button("Preview Pipeline on `sample_expenses.csv`")

    raw_df = None
    if uploaded is not None:
        if uploaded.size == 0:
            st.warning("Uploaded CSV is empty (0 bytes).")
        else:
            try:
                raw_df = pd.read_csv(uploaded)
                st.session_state["csv_raw_df"] = raw_df
            except pd.errors.EmptyDataError:
                st.warning("Uploaded CSV contains no valid header or data.")
    elif use_sample:
        raw_df = pd.read_csv(SAMPLE_CSV_PATH)
        st.session_state["csv_raw_df"] = raw_df
    elif "csv_raw_df" in st.session_state:
        raw_df = st.session_state["csv_raw_df"]

    if raw_df is not None:
        with st.expander("Raw CSV Preview (First 10 Rows)"):
            st.dataframe(raw_df.head(10), width="stretch", hide_index=True)

        cleaned_df, excluded_df, report = clean_transactions_dataframe(raw_df)
        st.markdown("#### Validation & Reconciliation Report")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Raw Rows", report.raw_row_count)
        m2.metric("Valid Cleaned Rows", report.cleaned_row_count)
        m3.metric("Excluded Invalid / Dup", report.excluded_invalid_dates + report.excluded_invalid_amounts + report.excluded_duplicates)
        m4.metric("Uncategorised Rows", report.uncategorised_count)

        if not excluded_df.empty:
            with st.expander(f"Excluded Records Audit ({len(excluded_df)} rows)"):
                st.dataframe(excluded_df, width="stretch", hide_index=True)

        # Allow manual correction of Uncategorised rows before confirming import
        st.markdown("#### Review & Correct Categories Before Import")
        editable = st.data_editor(
            cleaned_df,
            column_config={
                "category": st.column_config.SelectboxColumn(
                    "Category",
                    options=list(VALID_CATEGORIES) + ["Income"],
                    required=True,
                )
            },
            disabled=[c for c in cleaned_df.columns if c != "category"],
            width="stretch",
            hide_index=True,
            key="csv_review_editor",
        )
        editable["is_uncategorised"] = editable["category"] == "Uncategorised"

        if st.button("Confirm & Import Validated Rows", type="primary"):
            try:
                if oracle_connected and active_oracle_cfg:
                    summary = import_dataframe_to_oracle(editable, user_id=1, oracle_config=active_oracle_cfg)
                    st.success(
                        f"Oracle Import Complete: {summary['inserted']} inserted, "
                        f"{summary['skipped_duplicates']} duplicate(s) skipped, "
                        f"{summary['total_after']} total Oracle transactions."
                    )
                else:
                    # Merge with existing local transactions avoiding duplicates
                    combined = pd.concat([transactions_df, editable], ignore_index=True)
                    dedup_key = (
                        combined["transaction_date"].astype(str)
                        + "|"
                        + combined["description"].astype(str).str.lower().str.strip()
                        + "|"
                        + combined["amount"].map(lambda x: f"{float(x):.2f}")
                        + "|"
                        + combined["transaction_type"].astype(str)
                    )
                    deduped = combined[~dedup_key.duplicated(keep="first")].reset_index(drop=True)
                    save_transactions(deduped)
                    added = len(deduped) - len(transactions_df)
                    st.success(f"Local Import Complete: {added} new unique row(s) added. Total rows: {len(deduped)}.")
                st.rerun()
            except Exception as exc:
                st.error(f"Import rolled back due to error: {exc}")

    st.divider()
    with st.expander("Automatic Categorisation Keyword Rules & Quick Tester"):
        t_desc = st.text_input("Test Description", value="Zomato Dinner Order")
        t_type = st.selectbox("Test Type", options=list(TRANSACTION_TYPES), key="cat_tester_type")
        st.info(f"Predicted Category: **{categorise_transaction(t_desc, t_type)}**")
        st.dataframe(
            pd.DataFrame([{"Category": k, "Keywords": ", ".join(v)} for k, v in DEFAULT_KEYWORD_RULES.items()]),
            width="stretch",
            hide_index=True,
        )


# ===========================================================================
# 5.4 BUDGET MANAGEMENT
# ===========================================================================
elif page == "Budget Management":
    st.markdown('<div class="section-header">Monthly & Category Budget Governance</div>', unsafe_allow_html=True)

    current_monthly = float(budgets_data.get("monthly_budgets", {}).get(selected_month, 0.0))
    current_cat_map = budgets_data.get("category_budgets", {}).get(selected_month, {})

    b1, b2 = st.columns([1.0, 1.3])
    with b1:
        st.markdown(f"#### Monthly Budget ({selected_month})")
        with st.form("monthly_budget_form"):
            new_m_budget = st.number_input("Allocated Budget (₹)", min_value=1.0, step=500.0, value=max(current_monthly, 1000.0), format="%.2f")
            if st.form_submit_button("Save Monthly Budget", type="primary"):
                try:
                    if oracle_connected and active_oracle_cfg:
                        upsert_monthly_budget_oracle(selected_month, new_m_budget, user_id=1, oracle_config=active_oracle_cfg)
                    else:
                        budgets_data.setdefault("monthly_budgets", {})[selected_month] = round(float(new_m_budget), 2)
                        save_budgets(budgets_data)
                    st.success(f"Saved monthly budget {fmt_inr(new_m_budget)} for {selected_month}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Failed to save monthly budget: {exc}")

        st.markdown("#### PL/SQL Budget Validation Result")
        check_res = call_budget_check_procedure(
            transactions_df,
            selected_month,
            current_monthly,
            user_id=1,
            oracle_config=active_oracle_cfg if oracle_connected else None,
        )
        if check_res["status"] == "EXCEEDED":
            st.error(f"**{check_res['status']}** — {check_res['message']}")
        elif check_res["status"] == "AT_BUDGET" or check_res.get("utilisation_pct", 0) >= 85:
            st.warning(f"**{check_res['status']}** — {check_res['message']}")
        else:
            st.success(f"**{check_res['status']}** — {check_res['message']}")
        st.json(check_res)

    with b2:
        st.markdown(f"#### Category Budgets ({selected_month})")
        with st.form("cat_budget_form"):
            updated_cats = {}
            cols = st.columns(2)
            editable_cats = [c for c in EXPENSE_CATEGORIES if c != "Uncategorised"]
            for i, cat in enumerate(editable_cats):
                with cols[i % 2]:
                    updated_cats[cat] = st.number_input(
                        f"{cat} (₹)",
                        min_value=0.0,
                        step=250.0,
                        value=float(current_cat_map.get(cat, 0.0)),
                        format="%.2f",
                        key=f"cb_{selected_month}_{cat}",
                    )
            if st.form_submit_button("Save Category Budgets", type="primary"):
                try:
                    if oracle_connected and active_oracle_cfg:
                        upsert_category_budgets_oracle(selected_month, updated_cats, user_id=1, oracle_config=active_oracle_cfg)
                    else:
                        budgets_data.setdefault("category_budgets", {})[selected_month] = updated_cats
                        save_budgets(budgets_data)
                    st.success(f"Saved category budgets for {selected_month}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Failed to save category budgets: {exc}")

    cat_comp = compute_category_breakdown(transactions_df, selected_month, current_cat_map)
    if not cat_comp.empty:
        fig_comp = go.Figure()
        fig_comp.add_trace(go.Bar(x=cat_comp["category"], y=cat_comp["allocated_budget"], name="Allocated Budget", marker_color="#94A3B8"))
        fig_comp.add_trace(go.Bar(x=cat_comp["category"], y=cat_comp["net_expense"], name="Actual Net Spend", marker_color=NAVY))
        fig_comp.update_layout(barmode="group", height=340, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF", margin=dict(l=20, r=20, t=25, b=20))
        st.plotly_chart(fig_comp, width="stretch")
        st.dataframe(cat_comp, width="stretch", hide_index=True)

    if oracle_connected and active_oracle_cfg:
        st.markdown('<div class="section-header">Oracle Trigger Alerts (`BUDGET_ALERTS`)</div>', unsafe_allow_html=True)
        alerts_df = fetch_budget_alerts_oracle(user_id=1, oracle_config=active_oracle_cfg)
        if not alerts_df.empty:
            st.dataframe(alerts_df, width="stretch", hide_index=True)
        else:
            st.info("No budget alerts logged yet.")


# ===========================================================================
# 5.5 REPORTS & ANALYTICS
# ===========================================================================
elif page == "Reports & Analytics":
    st.markdown('<div class="section-header">Financial Reports, Refund Analytics & CSV Exports</div>', unsafe_allow_html=True)

    monthly_budgets = budgets_data.get("monthly_budgets", {})
    cat_budgets = budgets_data.get("category_budgets", {}).get(selected_month, {})
    summary_df = compute_monthly_summary(transactions_df, monthly_budgets)
    cat_df = compute_category_breakdown(transactions_df, selected_month, cat_budgets)
    pm_df = compute_payment_method_breakdown(transactions_df, selected_month)
    refunds_df = transactions_df[transactions_df["transaction_type"] == "REFUND"].sort_values("transaction_date", ascending=False)
    kpis = compute_monthly_kpis(transactions_df, selected_month, float(monthly_budgets.get(selected_month, 0.0)))

    a1, a2, a3, a4 = st.columns(4)
    a1.metric("Highest Individual Expense", fmt_inr(kpis.highest_expense_tx))
    a2.metric("Lowest Individual Expense", fmt_inr(kpis.lowest_expense_tx))
    a3.metric("Monthly Total Refunds", fmt_inr(kpis.total_refunds))
    a4.metric("Net Monthly Savings", fmt_inr(kpis.net_savings))

    r_tab1, r_tab2, r_tab3, r_tab4 = st.tabs(
        ["Monthly Performance Report", "Category & Payment Report", "Refunds Report", "Power BI Export"]
    )

    with r_tab1:
        st.dataframe(summary_df, width="stretch", hide_index=True)
        st.download_button(
            "Download Monthly Summary CSV",
            data=summary_df.to_csv(index=False).encode("utf-8"),
            file_name="fintrack_monthly_summary.csv",
            mime="text/csv",
        )

    with r_tab2:
        st.markdown(f"#### Category Breakdown ({selected_month})")
        st.dataframe(cat_df, width="stretch", hide_index=True)
        st.markdown(f"#### Payment Method Distribution ({selected_month})")
        st.dataframe(pm_df, width="stretch", hide_index=True)
        st.download_button(
            f"Download Category Report ({selected_month}) CSV",
            data=cat_df.to_csv(index=False).encode("utf-8"),
            file_name=f"fintrack_category_report_{selected_month}.csv",
            mime="text/csv",
        )

    with r_tab3:
        if refunds_df.empty:
            st.info("No refund transactions recorded.")
        else:
            st.dataframe(
                refunds_df[["transaction_id", "transaction_date", "description", "category", "payment_method", "amount"]],
                width="stretch",
                hide_index=True,
            )
            st.download_button(
                "Download Refunds Report CSV",
                data=refunds_df.to_csv(index=False).encode("utf-8"),
                file_name="fintrack_refunds_report.csv",
                mime="text/csv",
            )

    with r_tab4:
        st.dataframe(transactions_df, width="stretch", hide_index=True)
        st.download_button(
            "Download Power BI Ready Dataset (`dashboard_data.csv`)",
            data=transactions_df.to_csv(index=False).encode("utf-8"),
            file_name="dashboard_data.csv",
            mime="text/csv",
        )


# ===========================================================================
# ORACLE SQL & PL/SQL INSPECTOR
# ===========================================================================
elif page == "Oracle SQL & PL/SQL":
    st.markdown('<div class="section-header">Oracle Database Implementation & SQL/PLSQL Reference</div>', unsafe_allow_html=True)
    if oracle_connected:
        st.success(oracle_status_msg)
    else:
        st.info(oracle_status_msg)

    db_dir = Path(__file__).resolve().parent / "database"
    sql_files = sorted(db_dir.glob("*.sql"))
    if sql_files:
        chosen_sql = st.selectbox("Inspect SQL Script", options=[f.name for f in sql_files])
        sql_content = (db_dir / chosen_sql).read_text(encoding="utf-8")
        st.code(sql_content[:12000], language="sql")
        if len(sql_content) > 12000:
            st.caption(f"Showing first 12,000 of {len(sql_content):,} characters.")
