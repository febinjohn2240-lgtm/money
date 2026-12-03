"""Money calculations, backup checks and Gemini calls. No Streamlit here, so it is testable."""
from __future__ import annotations

import json
import math
from datetime import date

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"

MONTHLY, QUARTERLY, HALF, YEARLY = "Monthly", "Every 3 months", "Every 6 months", "Yearly"
ONCE, FLEX = "One time (no EMI)", "No EMI, no fixed date"
EVERY = {MONTHLY: 1, QUARTERLY: 3, HALF: 6, YEARLY: 12}
DEBT_PLANS = [MONTHLY, QUARTERLY, HALF, YEARLY, ONCE, FLEX]
REPEATS = [MONTHLY, QUARTERLY, HALF, YEARLY, ONCE]
INCOME_TYPES = ["Salary", "Business", "Side work", "Rent received", "Farming", "Family support", "Other"]
EXPENSE_TYPES = ["Food", "Rent", "Bills", "Travel", "Health", "Education", "Insurance",
                 "Family", "Shopping", "Festival", "Tax", "Other"]


def empty_data() -> dict:
    return {"debts": [], "incomes": [], "expenses": [], "spends": [], "savings": 0.0, "extra": 0.0}


def month_offset(start: date, day: str) -> int:
    d = date.fromisoformat(day)
    return (d.year - start.year) * 12 + d.month - start.month


def month_label(start: date, offset: int) -> str:
    y, m = divmod(start.month - 1 + offset, 12)
    return date(start.year + y, m + 1, 1).strftime("%b %Y")


def is_due(repeat: str, next_date: str, start: date, offset: int) -> bool:
    """Does an item fall in the month that is `offset` months after `start`?"""
    first = month_offset(start, next_date)
    if repeat == ONCE:
        return offset == first
    every = EVERY[repeat]
    return offset >= first and (offset - first) % every == 0 if first >= 0 else (offset - first) % every == 0


def yearly_plan(data: dict, start: date, months: int = 12) -> dict:
    """Month-by-month cash plan. Interest is added monthly on the remaining balance."""
    debts = [dict(d, bal=float(d["balance"])) for d in data["debts"]]
    order = sorted(debts, key=lambda d: (-d["rate"], d["bal"]))
    cash = float(data["savings"])
    rows, interest, lumpy = [], 0.0, []
    for k in range(months):
        income = sum(i["amount"] for i in data["incomes"] if is_due(i["repeat"], i["date"], start, k))
        expense, irregular = 0.0, 0.0
        for e in data["expenses"]:
            if is_due(e["repeat"], e["date"], start, k):
                expense += e["amount"]
                if e["repeat"] != MONTHLY:
                    irregular += e["amount"]
        paid = {}
        for n, d in enumerate(debts):
            if d["bal"] <= 0.005:
                continue
            added = d["bal"] * d["rate"] / 1200
            interest += added
            d["bal"] += added
            pay = 0.0
            if d["plan"] == ONCE:
                # an overdue one-time debt is treated as due now
                if k == max(month_offset(start, d["date"]), 0):
                    pay = d["bal"]
            elif d["plan"] != FLEX and is_due(d["plan"], d["date"], start, k):
                pay = min(d["payment"], d["bal"])
            d["bal"] -= pay
            if pay:
                paid[n] = pay
                if d["plan"] != MONTHLY:
                    irregular += pay
        pool = float(data["extra"])
        for d in order:
            p = min(pool, max(d["bal"], 0))
            if p > 0:
                d["bal"] -= p
                pool -= p
                n = next(i for i, x in enumerate(debts) if x is d)
                paid[n] = paid.get(n, 0) + p
        debt_pay = sum(paid.values())
        left = income - expense - debt_pay
        cash += left
        lumpy.append(irregular)
        rows.append({
            "Month": month_label(start, k), "Income": income, "Expenses": expense,
            "Debt payments": debt_pay, "Left over": left, "Cash in hand": cash,
            "Debt remaining": sum(max(d["bal"], 0) for d in debts),
            "Paying": ", ".join(f'{debts[n]["name"]} {v:,.0f}' for n, v in paid.items()),
        })
    # equal monthly amount that, saved from now, covers every non-monthly bill when it arrives
    running, set_aside = 0.0, 0.0
    for k, v in enumerate(lumpy):
        running += v
        set_aside = max(set_aside, running / (k + 1))
    return {
        "rows": rows,
        "interest": interest,
        "set_aside": math.ceil(set_aside),
        "order": [d["name"] for d in order],
        "short": [r["Month"] for r in rows if r["Cash in hand"] < -0.005],
        "remaining": {d["name"]: max(d["bal"], 0) for d in debts},
    }


def advice(data: dict, plan: dict) -> list[str]:
    rows, tips = plan["rows"], []
    income = sum(r["Income"] for r in rows)
    expense = sum(r["Expenses"] for r in rows)
    debt = sum(r["Debt payments"] for r in rows)
    if not income:
        tips.append("Add your income so the plan can show what you can afford.")
    if plan["short"]:
        tips.append(f"Money runs short first in {plan['short'][0]}. Save earlier, cut costs or ask the lender "
                    "to change the date before then.")
    if plan["set_aside"]:
        tips.append(f"Keep aside {plan['set_aside']:,} every month for yearly, one-time and other non-monthly bills.")
    if income and debt / income > 0.4:
        tips.append(f"Debt payments take {debt / income:.0%} of income. Above about 40% is risky, so avoid new loans.")
    if income and income < expense + debt:
        tips.append("You will spend more than you earn this year. Reduce optional spending and add income.")
    for d in data["debts"]:
        if d["plan"] == FLEX and plan["remaining"].get(d["name"], 0) > 0:
            tips.append(f"{d['name']} has no EMI or date. Agree a repayment date with the lender and pay part "
                        "of it whenever money is left over.")
        if d["rate"] >= 24:
            tips.append(f"{d['name']} has high interest ({d['rate']:g}%). Try to clear it first.")
    monthly = (expense + debt) / len(rows)
    if monthly:
        cover = data["savings"] / monthly
        if cover < 3:
            tips.append(f"Savings cover {cover:.1f} months. Build towards 3 to 6 months for emergencies.")
    return tips


def summary_for_ai(data: dict, plan: dict) -> str:
    """Totals only: lender names and notes are not sent."""
    debts = [{"debt": f"Debt {i}", "balance": d["balance"], "rate": d["rate"], "plan": d["plan"],
              "payment": d["payment"]} for i, d in enumerate(data["debts"], 1)]
    months = [{k: round(v) for k, v in r.items() if k not in ("Month", "Paying")} | {"month": r["Month"]}
              for r in plan["rows"]]
    spent: dict[str, float] = {}
    for s in data["spends"][-300:]:
        spent[s["category"]] = spent.get(s["category"], 0) + s["amount"]
    return json.dumps({"savings": data["savings"], "debts": debts,
                       "income_types": sorted({i["category"] for i in data["incomes"]}),
                       "recent_daily_spending": spent, "next_12_months": months})


SYSTEM = (
    "You are a careful personal money coach. Use simple English and short bullet points. Use only the numbers "
    "given; never invent figures. Help with budgeting, debt repayment order, saving, cutting expenses and "
    "realistic legal ways to earn more. Never suggest gambling, get-rich-quick schemes, specific stocks or "
    "crypto, or taking a new loan to speculate. Warn about loan scams. Say this is not professional advice."
)


def ask_gemini(api_key: str, models: list[str], prompt: str) -> str:
    """Try each model in turn and return the first answer."""
    from google import genai
    from google.genai import types

    last = "No model configured."
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=90_000))
    for model in dict.fromkeys(m.strip() for m in models if m and m.strip()):
        try:
            result = client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(system_instruction=SYSTEM, temperature=0.3))
            if result.text:
                return result.text
            last = "Gemini returned an empty answer."
        except Exception as exc:  # network, quota, bad key, unknown model
            last = str(exc)
    raise RuntimeError(last)


def _number(v) -> bool:
    return isinstance(v, (int, float)) and math.isfinite(v) and v >= 0


def load_backup(text: str) -> dict | None:
    """Return clean data from a backup file, or None if the file is not valid."""
    try:
        raw = json.loads(text)
        out = empty_data()
        for key in ("savings", "extra"):
            if not _number(raw[key]):
                return None
            out[key] = float(raw[key])
        shapes = {
            "debts": (("name", "plan", "date"), ("balance", "rate", "payment"), "plan", DEBT_PLANS),
            "incomes": (("name", "category", "repeat", "date"), ("amount",), "repeat", REPEATS),
            "expenses": (("name", "category", "repeat", "date"), ("amount",), "repeat", REPEATS),
            "spends": (("category", "note", "date"), ("amount",), None, None),
        }
        for key, (texts, numbers, choice, allowed) in shapes.items():
            for item in raw[key]:
                if not all(isinstance(item[t], str) for t in texts) or not all(_number(item[n]) for n in numbers):
                    return None
                if choice and item[choice] not in allowed:
                    return None
                date.fromisoformat(item["date"])
                out[key].append({f: item[f] for f in texts + numbers})
        return out
    except (ValueError, KeyError, TypeError):
        return None
