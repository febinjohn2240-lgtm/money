"""Money Manager: debts, yearly plan, income, expenses and Gemini advice (Streamlit)."""
from __future__ import annotations

import hmac
import json
import os
from datetime import date, datetime, timedelta, timezone

import altair as alt
import pandas as pd
import streamlit as st
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Preformatted
from xml.sax.saxutils import escape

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


tabs = st.tabs(["Debts", "Income", "Expenses", "Daily", "Yearly plan", "Debt recovery", "AI help", "Backup"])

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
    st.subheader("Family debt recovery plan")
    st.caption("Enter all household income and costs. Additional income is optional; the base plan excludes income marked Additional income.")
    c1, c2 = st.columns(2)
    data["monthly_misc"] = c1.number_input("Monthly miscellaneous spending (cash, small purchases, unexpected costs)", min_value=0.0, value=float(data.get("monthly_misc", 0)), step=500.0)
    data["monthly_buffer"] = c2.number_input("Monthly safety buffer to keep aside", min_value=0.0, value=float(data.get("monthly_buffer", 0)), step=500.0)
    base = core.recovery_forecast(data, include_additional=False)
    plus = core.recovery_forecast(data, include_additional=True)
    c1, c2, c3 = st.columns(3)
    st.metric("Current savings / money in hand", money(data.get("savings", 0)))
    c1.metric("Total listed debt", money(base["original_debt"]))
    c2.metric("Monthly income (no additional)", money(base["monthly_income"]))
    c3.metric("Monthly living costs", money(base["monthly_expenses"]))
    st.markdown("**Debt-free estimate**")
    if base["paid_off"]:
        st.success(f"Without additional income: approximately {base['months']} months ({base['months']/12:.1f} years). Estimated interest: {money(base['interest'])}.")
    else:
        st.warning("A dependable debt-free date cannot be calculated from the current income and repayment assumptions. Review the budget and minimum payments.")
    if plus["paid_off"]:
        st.info(f"With all entered income: approximately {plus['months']} months ({plus['months']/12:.1f} years). Estimated interest: {money(plus['interest'])}.")
    st.markdown("**Repayment order — highest interest first (avalanche)**")
    if base["priority"]:
        st.write("Avalanche (highest interest first): " + " → ".join(base["priority"]))
        st.write("Snowball (smallest balance first): " + " → ".join(base["snowball_priority"]))
        st.caption("Avalanche usually reduces total interest. Snowball may provide quicker early wins. Keep all required minimum payments current with either method.")
    else:
        st.write("Add debts in the Debts tab to generate the priority order.")
    st.markdown("**Monthly routine**")
    st.markdown("""1. On payday, cover housing, food, utilities, transport and other essentials.
2. Set aside the safety buffer and monthly share for annual/irregular bills.
3. Pay every debt minimum on time.
4. Send the remaining safe surplus to the highest-interest debt.
5. When it is cleared, roll that payment into the next debt.
6. Review spending weekly and update balances after every payment.""")
    if st.button("Generate detailed AI recovery analysis"):
        key = typed.strip() or secret_key
        if not key:
            st.error("Add your Gemini API key in the sidebar or app Secrets to generate the AI analysis.")
        else:
            prompt = f"""Prepare a detailed, practical family debt-recovery report in simple English.
Use only the supplied numbers. Include monthly action order, debt priority, base case without additional income, optional additional-income case, risks, expense controls, emergency savings sequence, and when a bike/car goal may be considered. Do not invent numbers or promise returns. Distinguish estimates from facts.
Currency: {cur}
Data: {core.summary_for_ai(data, plan)}
Base recovery forecast: {base}
With entered additional income: {plus}
Monthly miscellaneous: {data.get('monthly_misc', 0)}; safety buffer: {data.get('monthly_buffer', 0)}; current savings: {data.get('savings', 0)}; goals: {data.get('goals', [])}"""
            try:
                with st.spinner("Generating the family recovery analysis..."):
                    st.session_state.recovery_ai_report = core.ask_gemini(key, [model, backup_model], prompt)
            except Exception as exc:
                st.error(f"AI analysis could not be generated: {exc}")
    if st.session_state.get("recovery_ai_report"):
        st.markdown("**AI-generated recovery analysis**")
        st.markdown(st.session_state.recovery_ai_report)
    st.markdown("**Recovery recommendations**")
    st.info("Savings sequence: protect a starter emergency reserve first, clear high-interest debt, build towards 3–6 months of essential expenses, then fund planned purchases and consider long-term diversified savings/investment based on risk and time horizon. Avoid investing borrowed money. I'm not a financial advisor.")
    for tip in core.recovery_advice(data, base, plus):
        st.info(tip)
    st.caption("Forecast assumptions: recurring income/expenses are converted to monthly averages; interest is estimated monthly; fees, penalties, changing rates and lender-specific rules are not included. The existing 12-month plan remains available in the Yearly plan tab.")
    st.markdown("**Family goals (bike, car, home or other purchase)**")
    with st.form("goal_form", clear_on_submit=True):
        goal_name = st.text_input("Goal name", placeholder="e.g. Bike down payment")
        goal_amount = st.number_input("Target amount", min_value=0.0, step=10000.0)
        goal_save = st.number_input("Amount you could save monthly for this goal", min_value=0.0, step=1000.0)
        if st.form_submit_button("Add goal") and goal_name.strip() and goal_amount > 0 and goal_save > 0:
            data.setdefault("goals", []).append({"name": goal_name.strip(), "amount": float(goal_amount), "monthly": float(goal_save)})
    for g in data.get("goals", []):
        months_after_debt = (int((float(g["amount"]) + float(g["monthly"]) - 1) // float(g["monthly"])))
        st.write(f"**{g['name']}** — target {money(g['amount'])}; planned saving {money(g['monthly'])}/month; needs about {months_after_debt} months of saving after debt clearance.")
    if data.get("goals"):
        st.caption("The goal timeline starts after the base-case debt-free month. It is a planning estimate, not approval to borrow or purchase.")

with tabs[6]:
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

with tabs[7]:
    st.download_button("⬇ Download backup to this device", json.dumps(data, ensure_ascii=False, indent=1),
                       f"money-backup-{today}.json", "application/json")
    st.download_button("⬇ Download yearly plan (CSV)", pd.DataFrame(plan["rows"]).to_csv(index=False),
                       f"money-plan-{today}.csv", "text/csv")
    base_report = core.recovery_forecast(data, include_additional=False)
    extra_report = core.recovery_forecast(data, include_additional=True)
    def make_recovery_pdf():
        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm, topMargin=15*mm, bottomMargin=15*mm)
        styles = getSampleStyleSheet()
        font_name = "Helvetica"
        font_path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if font_path.exists():
            try:
                pdfmetrics.registerFont(TTFont("DejaVu", str(font_path)))
                font_name = "DejaVu"
            except Exception:
                pass
        for style_name in ("Normal", "BodyText", "Title", "Heading2"):
            styles[style_name].fontName = font_name
        story = [Paragraph("Family Debt Recovery & Financial Plan", styles["Title"]),
                 Paragraph(f"Prepared: {today.strftime('%d %B %Y')} | Currency: {cur}", styles["Normal"]), Spacer(1, 8)]
        if st.session_state.get("recovery_ai_report"):
            story.append(Paragraph("AI-generated family analysis", styles["Heading2"]))
            for line in st.session_state.recovery_ai_report.splitlines():
                if line.strip(): story.append(Paragraph(escape(line.strip()), styles["BodyText"]))
            story.append(Spacer(1, 8))
        story.append(Paragraph("1. Household snapshot", styles["Heading2"]))
        snap = [["Measure", "Without additional income", "With entered additional income"],
                ["Monthly income", money(base_report["monthly_income"]), money(extra_report["monthly_income"])],
                ["Monthly expenses incl. miscellaneous", money(base_report["monthly_expenses"]), money(extra_report["monthly_expenses"])],
                ["Total debt", money(base_report["original_debt"]), money(extra_report["original_debt"])],
                ["Current savings / cash", money(data.get("savings", 0)), money(data.get("savings", 0))],
                ["Debt remaining in forecast", money(base_report["remaining"]), money(extra_report["remaining"])],
                ["Estimated payoff", (f"{base_report['months']} months" if base_report["paid_off"] else "Not reliably reached"), (f"{extra_report['months']} months" if extra_report["paid_off"] else "Not reliably reached")]]
        t=Table(snap, repeatRows=1, colWidths=[62*mm, 54*mm, 54*mm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#173B32")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("FONTSIZE",(0,0),(-1,-1),8),("FONTNAME",(0,0),(-1,-1),font_name),("PADDING",(0,0),(-1,-1),6)])); story.append(t)
        story += [Spacer(1,8), Paragraph("2. Debt priority", styles["Heading2"])]
        debt_rows=[["Priority", "Debt", "Balance", "Interest", "Required payment", "Method"]]
        ordered=sorted(data["debts"], key=lambda d:(-float(d["rate"]),float(d["balance"])))
        for ix,d in enumerate(ordered,1): debt_rows.append([str(ix),d["name"],money(d["balance"]),f"{d['rate']:g}%",money(d["payment"]),"Avalanche"])
        if len(debt_rows)==1: debt_rows.append(["—","No debts entered","—","—","—","—"])
        t=Table(debt_rows, repeatRows=1, colWidths=[13*mm,48*mm,27*mm,19*mm,30*mm,27*mm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#173B32")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("FONTSIZE",(0,0),(-1,-1),7),("FONTNAME",(0,0),(-1,-1),font_name),("PADDING",(0,0),(-1,-1),5)])); story.append(t)
        story.append(Paragraph("Alternative Snowball order (smallest balance first): " + escape(" → ".join(base_report["snowball_priority"])), styles["BodyText"]))
        story += [Spacer(1,8), Paragraph("3. Monthly order of action", styles["Heading2"])]
        actions=["First: protect essential household costs and keep all debt minimums current.","Second: set aside the monthly safety buffer and money for annual/irregular bills.","Third: pay the minimum due on every debt.","Fourth: pay all safe surplus to the highest-interest debt; use smallest balance as the tie-breaker.","Fifth: after one debt is cleared, roll its payment into the next debt.","Sixth: review actual spending and debt balances at month-end.","Additional income is optional. Do not commit to a repayment amount that depends on uncertain side work.","After expensive debt is cleared, build an emergency reserve; only then plan regular long-term savings/investment according to risk tolerance and time horizon."]
        for a in actions: story.append(Paragraph("• "+a, styles["BodyText"]))
        story += [Spacer(1,6), Paragraph("4. Monthly budget", styles["Heading2"])]
        budget=[["Budget item","Monthly amount"],["Household income, excluding additional income",money(base_report["monthly_income"])],["Recurring living expenses",money(sum(core.monthly_equivalent(float(e["amount"]),e["repeat"]) for e in data["expenses"]))],["Miscellaneous allowance",money(data.get("monthly_misc",0))],["Safety buffer",money(data.get("monthly_buffer",0))],["Surplus before scheduled debt payments",money(base_report["monthly_surplus_before_debt"])]]
        t=Table(budget,colWidths=[105*mm,59*mm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#173B32")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.grey),("PADDING",(0,0),(-1,-1),5)])); story.append(t)
        story += [Spacer(1,8), Paragraph("5. Month-by-month payoff forecast (base case)", styles["Heading2"])]
        forecast=[["Month","Income","Living costs","Scheduled debt","Extra debt","Interest","Debt left"]]
        for r in base_report["rows"][:60]: forecast.append([str(r["Month"]),money(r["Income"]),money(r["Living expenses"]),money(r["Scheduled debt payments"]),money(r["Extra debt payment"]),money(r["Interest"]),money(r["Debt remaining"])])
        if len(forecast)==1: forecast.append(["—"]*7)
        t=Table(forecast, repeatRows=1, colWidths=[13*mm,24*mm,25*mm,27*mm,23*mm,22*mm,28*mm]); t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#173B32")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.3,colors.grey),("FONTSIZE",(0,0),(-1,-1),6.5),("FONTNAME",(0,0),(-1,-1),font_name),("PADDING",(0,0),(-1,-1),3)])); story.append(t)
        story += [Spacer(1,8), Paragraph("6. Goals and major purchases", styles["Heading2"]), Paragraph("Treat bike/car purchases as later goals, not fixed commitments. Reassess only after high-interest debt is cleared, payments are current, and a separate emergency reserve is available. Prefer saving a dedicated down payment and checking the full ownership cost (EMI, insurance, fuel, maintenance and taxes) before deciding.", styles["BodyText"])]
        for g in data.get("goals", []):
            months_goal = int((float(g["amount"]) + float(g["monthly"]) - 1) // float(g["monthly"]))
            story.append(Paragraph(f"• {g['name']}: target {money(g['amount'])}; saving {money(g['monthly'])}/month; approximately {months_goal} saving months after the debt-free point.", styles["BodyText"]))
        story += [Spacer(1,6), Paragraph("7. Important assumptions", styles["Heading2"]), Paragraph("This is an estimate, not a lender payoff quote. It assumes monthly interest, recurring income and expenses converted to monthly averages, and available surplus applied to debt. It excludes lender fees, penalties, changing interest rates, payment timing differences and unexpected emergencies. If the forecast does not reach zero, ask lenders about hardship options or revised repayment terms. Investment decisions should wait until high-cost debt and emergency savings are addressed. I'm not a financial advisor.", styles["BodyText"])]
        doc.build(story); return buf.getvalue()
    st.download_button("⬇ Download detailed debt recovery report (PDF)", make_recovery_pdf(), f"family-debt-recovery-{today}.pdf", "application/pdf", type="primary")
    uploaded = st.file_uploader("Restore from backup", type="json")
    if uploaded is not None and st.button("Restore (replaces current data)"):
        restored = core.load_backup(uploaded.getvalue().decode("utf-8", errors="replace"))
        if restored is None:
            st.error("That is not a valid Money Manager backup.")
        else:
            st.session_state.data = restored
            st.rerun()
