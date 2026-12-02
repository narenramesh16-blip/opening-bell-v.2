# Opening Bell · Streamlit edition

Private shared paper-trading dashboard for Streamlit Community Cloud. The GitHub package uses the existing Opening Bell market client and paper engine with a Streamlit interface. It contains no saved journal or credentials. The local Opening Bell installation is separate.

## Run locally

Use Python 3.12 or 3.13.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

The desk opens directly. You can enter and verify your Indstocks token from **Market feed**. If you want the desk to verify your token automatically on startup, add `INDSTOCKS_TOKEN` to your local `.streamlit/secrets.toml` or your app's Streamlit Secrets. Git ignores the local secrets file and journal.

## Deploy

1. Create an empty private GitHub repository named `opening-bell-streamlit`. Leave README, license, and gitignore creation unchecked because this package already includes its own files.
2. From the extracted package folder on your Mac, push these files.

   ```bash
   git init -b main
   git add .
   git commit -m "Add Opening Bell Streamlit app"
   git remote add origin https://github.com/YOUR_USERNAME/opening-bell-streamlit.git
   git push -u origin main
   ```

3. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/). Connect GitHub and grant Streamlit access to the private repository.
4. Create an app. Select that repository, branch `main`, and entry point `streamlit_app.py`. In **Advanced settings**, select Python 3.12. You can leave **Secrets** blank or configure these optional settings.

   ```toml
   # Optional, or verify through Market feed
   # INDSTOCKS_TOKEN = "your-current-token"
   # Optional for recall across host rebuilds. Use your provider's TLS connection URL.
   # DATABASE_URL = "postgresql://user:password@hostname/dbname?sslmode=require"
   ```

5. Deploy. Open the assigned HTTPS URL on each device through Streamlit's private app access. Keep the app private because every viewer can control the same desk. Check **Market feed** for token status. On a trading day, open the app and click **Scanner → Scan live** before 09:33 IST. **Catch up today** is available for missed opening signals.

## How sharing works

The devices share one paper desk, one feed, and one journal while connected to the same running deployment. Each browser has its own login session and view filters. Changes to the universe, paper session, and live feed apply across devices.

Streamlit Community Cloud may put an inactive app to sleep. Wake it before the opening scan and arm the session again after a restart. Without an optional PostgreSQL connection, the journal persists on the host's local filesystem and may be lost when the host is replaced or redeployed. With a PostgreSQL database dedicated to this app, the journal and account settings are loaded on restart. Existing local desktop paper trades are not uploaded. The broker token is kept in memory and, if supplied as a secret, stored in Streamlit's secret settings.

The edition uses native Streamlit navigation, tables, and charts. Use the browser's Print command or download the visible trades as CSV. Trading rules and controls are reused from Opening Bell, including the 0.6% target, 0.3% stop, and 15:15 IST paper square-off.

## 5× paper position sizing

The ₹2,000 margin tier buys up to ₹10,000 of stock. The ₹2,500 margin tier buys up to ₹12,500. From above ₹1,250 to ₹2,000 per share, the margin budget is one share's price and the position is five shares. A ₹500 stock uses ₹2,000 of margin for a 20-share position worth ₹10,000. Existing trades keep their recorded sizes.
