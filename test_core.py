import json
import unittest
from datetime import date

import money_core as core

START = date(2026, 12, 3)


def debt(**over):
    d = {"name": "A", "balance": 12000.0, "rate": 0.0, "plan": core.MONTHLY, "payment": 1000.0, "date": "2026-12-10"}
    return d | over


def data(**over):
    return core.empty_data() | over


class PlanTests(unittest.TestCase):
    def test_monthly_clears_in_a_year(self):
        p = core.yearly_plan(data(debts=[debt()]), START)
        self.assertEqual(p["rows"][-1]["Debt remaining"], 0)
        self.assertEqual(p["rows"][1]["Month"], "Jan 2027")

    def test_yearly_and_set_aside(self):
        p = core.yearly_plan(data(debts=[debt(plan=core.YEARLY, payment=6000.0, date="2027-05-01")]), START)
        self.assertEqual([r["Debt payments"] for r in p["rows"]], [0] * 5 + [6000] + [0] * 6)
        self.assertEqual(p["set_aside"], 1000)
        self.assertEqual(p["short"][0], "May 2027")

    def test_one_time_and_flexible(self):
        p = core.yearly_plan(data(debts=[debt(plan=core.ONCE, payment=0.0, date="2027-02-01"),
                                         debt(name="B", plan=core.FLEX, payment=0.0)]), START)
        self.assertEqual(p["rows"][2]["Debt payments"], 12000)
        self.assertEqual(p["remaining"], {"A": 0, "B": 12000})

    def test_overdue_one_time_is_due_now(self):
        p = core.yearly_plan(data(debts=[debt(plan=core.ONCE, date="2026-01-01")]), START)
        self.assertEqual(p["rows"][0]["Debt payments"], 12000)

    def test_extra_goes_to_highest_rate(self):
        p = core.yearly_plan(data(extra=500.0, debts=[
            debt(plan=core.FLEX, payment=0.0), debt(name="B", rate=36.0, plan=core.FLEX, payment=0.0)]), START)
        self.assertEqual(p["remaining"]["A"], 12000)
        self.assertLess(p["remaining"]["B"], 12000)

    def test_past_start_date_keeps_repeating(self):
        self.assertTrue(core.is_due(core.QUARTERLY, "2026-09-01", START, 0))
        self.assertFalse(core.is_due(core.QUARTERLY, "2026-09-01", START, 1))
        self.assertFalse(core.is_due(core.YEARLY, "2027-12-01", START, 0))


class RecoveryTests(unittest.TestCase):
    def test_recovery_forecast_uses_household_income_and_surplus(self):
        d = data(incomes=[{"name":"Husband", "category":"Husband salary", "amount":30000.0, "repeat":core.MONTHLY, "date":"2026-12-01"}],
                 expenses=[{"name":"Household", "category":"Family", "amount":10000.0, "repeat":core.MONTHLY, "date":"2026-12-01"}],
                 debts=[debt(balance=10000.0, plan=core.FLEX, payment=0.0)])
        result = core.recovery_forecast(d, include_additional=False)
        self.assertTrue(result["paid_off"])
        self.assertEqual(result["months"], 1)

    def test_additional_income_is_optional(self):
        d = data(incomes=[{"name":"Salary", "category":"Husband salary", "amount":10000.0, "repeat":core.MONTHLY, "date":"2026-12-01"},
                          {"name":"Extra", "category":"Additional income", "amount":5000.0, "repeat":core.MONTHLY, "date":"2026-12-01"}])
        self.assertEqual(core.recovery_forecast(d, False)["monthly_income"], 10000.0)
        self.assertEqual(core.recovery_forecast(d, True)["monthly_income"], 15000.0)

    def test_no_debts_is_already_debt_free(self):
        result = core.recovery_forecast(data())
        self.assertTrue(result["paid_off"])
        self.assertEqual(result["months"], 0)


class OtherTests(unittest.TestCase):
    def test_backup_round_trip_and_rejects_bad(self):
        good = data(debts=[debt()])
        self.assertEqual(core.load_backup(json.dumps(good)), good)
        for bad in ("x", "[]", json.dumps(data(debts=[debt(balance=-1)])), json.dumps(data(debts=[debt(plan="z")]))):
            self.assertIsNone(core.load_backup(bad))

    def test_ai_summary_hides_names(self):
        d = data(debts=[debt(name="SecretLender")])
        self.assertNotIn("SecretLender", core.summary_for_ai(d, core.yearly_plan(d, START)))

    def test_advice_for_empty_data(self):
        self.assertTrue(core.advice(data(), core.yearly_plan(data(), START)))


if __name__ == "__main__":
    unittest.main()
