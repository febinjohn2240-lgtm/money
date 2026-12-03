"""Money Manager: debts, yearly plan, income, expenses and Gemini advice (Streamlit)."""
from __future__ import annotations

import hmac
import json
import os
from datetime import date, datetime, timedelta, timezone

import altair as alt
import pandas as pd
import streamlit as st

import money_core as core

st.set_page_config(page_title="Money Manager", page_icon="💰")
st.title("💰 Money Manager")


def setting(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    return str(value) if value else os.getenv(name, default)


password = setting("APP_PASSWORD")
if password and not st.session_state.get("authed"):
    entered = st.text_input("Password", type="password")
    if entered and hmac.compare_digest(entered.encode(), password.encode()):
        st.session_state.authed = True
        st.rerun()
    elif entered:
        st.error("Wrong password.")
    st.stop()

if "data" not in st.session_state:
    st.session_state.data = core.empty_data()
data = st.session_state.data
today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()  # India time

with st.sidebar:
    cur = st.selectbox("Currency", ["₹", "$", "€", "£", "AED ", "SAR "])
    secret_key = setting("GEMINI_API_KEY")
    typed = st.text_input("Gemini API key", type="password",
                          placeholder="Using key from secrets" if secret_key else "Paste your key")
    model = st.text_input("Model", setting("GEMINI_MODEL", core.DEFAULT_MODEL))
    backup_model = st.text_input("Backup model", setting("GEMINI_FALLBACK_MODEL", core.DEFAULT_FALLBACK_MODEL))

st.warning("Data is cleared if the page refreshes or closes. Download a backup in the Backup tab after changes.")


def money(v: float) -> str:
    return f"{cur}{v:,.0f}"


def item_list(key: str, describe):
    for i, item in enumerate(data[key]):
        a, b = st.columns([5, 1])
        a.text(describe(item))
        if b.button("✕", key=f"del_{key}_{i}"):
            data[key].pop(i)
            st.rerun()


tabs = st.tabs(["Debts", "Income", "Expenses", "Daily", "Yearly plan", "AI help", "Backup"])

with tabs[0]:
    st.caption("Add debts one by one. For debts without EMI choose 'Yearly', 'One time' or 'No EMI, no fixed date'.")
    with st.form("debt", clear_on_submit=True):
        name = st.text_input("Name (bank, person, card)")
        balance = st.number_input(f"Amount still owed ({cur})", min_value=0.0, step=500.0)
        rate = st.number_input("Interest % per year (0 if none)", min_value=0.0, max_value=500.0)
        kind = st.selectbox("How do you repay?", core.DEBT_PLANS)
        payment = st.number_input("Payment each time (not needed for one time or no date)", min_value=0.0, step=500.0)
        due = st.date_input("Next payment date (ignored if no fixed date)", today)
        if st.form_submit_button("+ Add debt"):
            if not name.strip() or balance <= 0:
                st.error("Enter a name and an amount.")
            elif kind in core.EVERY and payment <= 0:
                st.error("Enter the payment amount for this plan.")
            else:
                data["debts"].append({"name": name.strip(), "balance": balance, "rate": rate, "plan": kind,
                                      "payment": payment if kind in core.EVERY else 0.0, "date": due.isoformat()})
    item_list("debts", lambda d: f"{d['name']}: {money(d['balance'])} | {d['rate']:g}% | {d['plan']}"
              + (f" {money(d['payment'])}" if d["payment"] else "")
              + ("" if d["plan"] == core.FLEX else f" | next {d['date']}"))
    if data["debts"]:
        st.metric("Total debt", money(sum(d["balance"] for d in data["debts"])))
        with st.form("paid", clear_on_submit=True):
            which = st.selectbox("Record a payment for", range(len(data["debts"])),
                                 format_func=lambda i: data["debts"][i]["name"])
            amount = st.number_input("Amount paid off the balance", min_value=0.0, step=500.0)
            new_date = st.date_input("New next payment date", today)
            if st.form_submit_button("Save payment") and amount > 0:
                d = data["debts"][which]
                d["balance"] = max(d["balance"] - amount, 0.0)
                d["date"] = new_date.isoformat()
                if d["balance"] == 0:
                    data["debts"].pop(which)
                st.rerun()
        if st.button("Finish & calculate ✔", type="primary"):
            st.success("Done. Add income and expenses, then open the 'Yearly plan' tab.")


def money_tab(key: str, title: str, categories: list[str]):
    with st.form(key, clear_on_submit=True):
        name = st.text_input("Name")
        category = st.selectbox("Type", categories)
        amount = st.number_input(f"Amount ({cur})", min_value=0.0, step=500.0)
        repeat = st.selectbox("How often?", core.REPEATS)
        when = st.date_input("Next date", today)
        if st.form_submit_button(f"+ Add {title}"):
            if name.strip() and amount > 0:
                data[key].append({"name": name.strip(), "category": category, "amount": amount,
                                  "repeat": repeat, "date": when.isoformat()})
            else:
                st.error("Enter a name and an amount.")
    item_list(key, lambda x: f"{x['name']} ({x['category']}): {money(x['amount'])} | {x['repeat']} | {x['date']}")


with tabs[1]:
    st.caption("Every way money comes in.")
    money_tab("incomes", "income", core.INCOME_TYPES)
    with st.expander("Ideas to earn more"):
        st.markdown("- Teach or tutor a subject or skill you know\n- Freelance: typing, design, coding, translation\n"
                    "- Sell home-made food, crafts or tailoring (check local licence rules)\n"
                    "- Weekend or part-time work\n- Sell things you no longer use\n"
                    "- Learn a certificate skill that raises your salary\n\n"
                    "Never pay a fee to get a job or a loan, and avoid 'double your money' offers.")

with tabs[2]:
    st.caption("Regular and planned costs: rent, bills, school fees, insurance, festivals. "
               "Do not add loan payments here.")
    money_tab("expenses", "expense", core.EXPENSE_TYPES)

with tabs[3]:
    with st.form("spend", clear_on_submit=True):
        when = st.date_input("Date", today)
        category = st.selectbox("Category", core.EXPENSE_TYPES)
        amount = st.number_input(f"Amount ({cur})", min_value=0.0, step=50.0)
        note = st.text_input("Note")
        if st.form_submit_button("Save spending") and amount > 0:
            data["spends"].append({"date": when.isoformat(), "category": category, "amount": amount, "note": note})
    month = [s for s in data["spends"] if s["date"][:7] == today.isoformat()[:7]]
    a, b = st.columns(2)
    a.metric("Today", money(sum(s["amount"] for s in month if s["date"] == today.isoformat())))
    b.metric("This month", money(sum(s["amount"] for s in month)))
    if month:
        frame = pd.DataFrame(month)
        st.altair_chart(alt.Chart(frame).mark_arc(innerRadius=60).encode(
            theta="sum(amount):Q", color="category:N", tooltip=["category", "sum(amount)"]),
            use_container_width=True)
        st.bar_chart(frame.groupby("date")["amount"].sum())
    item_list("spends", lambda s: f"{s['date']} {s['category']}: {money(s['amount'])} {s['note']}")

with tabs[4]:
    data["savings"] = st.number_input("Savings you have now", min_value=0.0, value=float(data["savings"]), step=500.0)
    data["extra"] = st.number_input("Extra to pay on debts every month (highest interest first)",
                                    min_value=0.0, value=float(data["extra"]), step=500.0)
plan = core.yearly_plan(data, today)

with tabs[4]:
    rows = pd.DataFrame(plan["rows"])
    a, b = st.columns(2)
    a.metric("Income, 12 months", money(rows["Income"].sum()))
    b.metric("Expenses, 12 months", money(rows["Expenses"].sum()))
    a.metric("Debt payments", money(rows["Debt payments"].sum()))
    b.metric("Debt left after 12 months", money(rows["Debt remaining"].iloc[-1]))
    a.metric("Interest added", money(plan["interest"]))
    b.metric("Set aside per month", money(plan["set_aside"]))
    flows = rows.melt("Month", ["Income", "Expenses", "Debt payments"], "Type", "Amount")
    st.altair_chart(alt.Chart(flows).mark_bar().encode(
        x=alt.X("Month:N", sort=None), xOffset="Type:N", y="Amount:Q", color="Type:N",
        tooltip=["Month", "Type", "Amount"]), use_container_width=True)
    for column in ("Debt remaining", "Cash in hand"):
        st.markdown(f"**{column}**")
        st.altair_chart(alt.Chart(rows).mark_line(point=True).encode(
            x=alt.X("Month:N", sort=None), y=f"{column}:Q", tooltip=["Month", column]),
            use_container_width=True)
    st.dataframe(rows.round(0), hide_index=True)
    if plan["order"]:
        st.markdown("**Pay extra money in this order**")
        st.text("\n".join(f"{i}. {n}" for i, n in enumerate(plan["order"], 1)))
    st.markdown("**Advice**")
    for tip in core.advice(data, plan):
        st.info(tip)
    st.caption("Estimate only: monthly interest on the remaining balance, no fees or penalties. "
               "Daily spending is recorded separately and is not added to this plan.")

with tabs[5]:
    st.caption("Sends your totals to Google Gemini. Lender names and notes are not included, "
               "but anything you type in the question is sent.")
    question = st.text_area("Ask a question", "Make me a simple monthly plan to clear my debts, save and earn more.")
    if st.button("Ask Gemini"):
        key = typed.strip() or secret_key
        if not key:
            st.error("Add your Gemini API key in the sidebar or in app Secrets.")
        else:
            try:
                with st.spinner("Thinking..."):
                    st.session_state.answer = core.ask_gemini(
                        key, [model, backup_model],
                        f"Currency: {cur}\nMy data: {core.summary_for_ai(data, plan)}\nQuestion: {question}")
            except Exception as exc:
                st.error(f"Gemini could not answer: {exc}")
    if st.session_state.get("answer"):
        st.markdown(st.session_state.answer)
        st.caption("AI can be wrong. Check important decisions with your lender or a qualified adviser.")

with tabs[6]:
    st.download_button("⬇ Download backup to this device", json.dumps(data, ensure_ascii=False, indent=1),
                       f"money-backup-{today}.json", "application/json")
    st.download_button("⬇ Download yearly plan (CSV)", pd.DataFrame(plan["rows"]).to_csv(index=False),
                       f"money-plan-{today}.csv", "text/csv")
    uploaded = st.file_uploader("Restore from backup", type="json")
    if uploaded is not None and st.button("Restore (replaces current data)"):
        restored = core.load_backup(uploaded.getvalue().decode("utf-8", errors="replace"))
        if restored is None:
            st.error("That is not a valid Money Manager backup.")
        else:
            st.session_state.data = restored
            st.rerun()
