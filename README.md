# ads-agent

A chat agent that pulls Google Ads campaign data.

- **Brain:** Gemini, through Google ADK
- **Data:** the official [google-ads-mcp](https://github.com/googleads/google-ads-mcp) server, run locally over stdio
- **UI:** ADK's built-in web chat (`adk web`)

The agent is **read-only**. It only gets the tools that list accounts, run searches and read field metadata. Tools that change the account are off in `tools_config.yaml` and blocked in `ads_agent/agent.py`.

## Setup

1. **Python env**
   ```bash
   python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```
2. **Google Ads test setup** (free, done in a browser)
   - A test manager (MCC) account, with a test client account and a few campaigns under it
   - A developer token, from API Center in a real manager account
3. **Google Cloud**
   - A project with the Google Ads API enabled
   - An OAuth client of type "Desktop app"; download its JSON file
4. **Log in** with the Ads scope. The command prints a credentials path:
   ```bash
   gcloud auth application-default login \
     --scopes=https://www.googleapis.com/auth/adwords,https://www.googleapis.com/auth/cloud-platform \
     --client-id-file=/path/to/oauth_client.json
   ```
5. **Settings.** Copy `ads_agent/.env.example` to `ads_agent/.env` and fill it in. Never commit `.env`.

## Run

```bash
.venv/bin/adk web
```
Open http://localhost:8000, pick `ads_agent`, and ask something like "get the latest campaign data".

To change the model, edit `GEMINI_MODEL` in `.env`. For example, use `gemini-3.5-flash` if flash-lite gets the queries wrong.

## Note on test accounts

Google Ads test accounts never serve ads, so impressions, clicks and cost are always 0. The agent shows campaign setup (name, status, type, budget) instead.
