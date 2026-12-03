# 💰 Money Manager

Python (Streamlit) app with Google Gemini help.

| Tab | What it does |
|---|---|
| Debts | Add one by one: monthly, 3-monthly, 6-monthly, yearly, one-time, or no EMI. Record payments. |
| Income | Every income source, plus ideas to earn more |
| Expenses | Regular and planned costs |
| Daily | Daily spending with diagrams |
| Yearly plan | 12-month table, charts, monthly set-aside, shortfall warnings, advice |
| Debt recovery | Household income scenarios, monthly budget, miscellaneous allowance, safety buffer, avalanche payoff order, payoff estimate and family goals |
| AI help | Gemini money coach (lender names are not sent) |
| Backup | Download/restore your data; export CSV and a detailed debt-recovery PDF |

## Run on a computer

    pip install -r requirements.txt
    python -m unittest test_core
    streamlit run app.py

## Put online free

1. Create a **private** GitHub repository and upload these files (keep the `.streamlit` folder).
2. Open https://share.streamlit.io, create an app from the repository, main file `app.py`.
3. In **Advanced settings → Secrets** add:

       GEMINI_API_KEY = "your-key"
       APP_PASSWORD = "a-strong-password"

Get a key at https://aistudio.google.com

## Important

- Data lasts only for the browser session. **Download a backup after changes.**
- Data is processed on the server running the app while you use it.
- Never upload your key, `secrets.toml` or backup files to GitHub.
- Debt payoff estimates assume monthly interest and exclude lender fees, penalties and changing rates. Verify figures with lenders.
- Estimates and AI answers are not professional financial advice.
