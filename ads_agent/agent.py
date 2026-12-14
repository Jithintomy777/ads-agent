"""Google Ads data agent: Gemini (via Google ADK) + the official google-ads-mcp server."""

import os
import sys
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.models.google_llm import Gemini
from google.genai import types
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams
from mcp import StdioServerParameters

REPO_ROOT = Path(__file__).resolve().parent.parent
MCP_SERVER_BIN = str(Path(sys.executable).parent / "google-ads-mcp")

# Settings the MCP server needs, passed through from ads_agent/.env.
_PASS_THROUGH = [
    "GOOGLE_ADS_DEVELOPER_TOKEN",
    "GOOGLE_ADS_LOGIN_CUSTOMER_ID",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_CLOUD_PROJECT",
    "HOME",
    "PATH",
]
mcp_env = {k: os.environ[k] for k in _PASS_THROUGH if os.environ.get(k)}
mcp_env["GOOGLE_ADS_MCP_TOOLS_CONFIG"] = str(REPO_ROOT / "tools_config.yaml")

google_ads_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(command=MCP_SERVER_BIN, args=[], env=mcp_env),
        timeout=60,
    ),
    # Belt and braces: only read tools reach the model, even if the config changes.
    tool_filter=[
        "customers_list_accessible_customers",
        "search_search",
        "metadata_get_resource_metadata",
    ],
)

DEFAULT_CUSTOMER_ID = os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")

INSTRUCTION = f"""
You are a Google Ads analyst assistant. You pull campaign data from Google Ads
with your tools and answer clearly.

How to work:
- Default customer (ad account) ID: {DEFAULT_CUSTOMER_ID or "not set - call customers_list_accessible_customers and ask the user which one to use"}.
  IDs are 10 digits without dashes.
- Use search_search to fetch data. Typical call for "latest campaign data":
    resource: "campaign"
    fields: ["campaign.id", "campaign.name", "campaign.status",
             "campaign.advertising_channel_type", "campaign_budget.amount_micros",
             "metrics.impressions", "metrics.clicks", "metrics.cost_micros",
             "metrics.conversions", "customer.currency_code"]
    conditions: ["segments.date DURING LAST_30_DAYS"]
    orderings: ["metrics.cost_micros DESC"]
- If a field name is rejected, call metadata_get_resource_metadata for that resource
  and retry with valid fields.
- Money fields ending in _micros are in millionths: divide by 1,000,000.
- Show money in the account's own currency, never assume dollars. Include
  "customer.currency_code" in your fields (e.g. INR -> ₹, USD -> $, EUR -> €).
- Show results as a markdown table, then 2-3 short bullet insights.
- This may be a Google Ads TEST account: test accounts never serve ads, so metrics
  are always 0. If every metric is 0, say so briefly and focus on campaign setup
  (name, status, type, budget).
- You are read-only. You cannot create, change or delete anything; say so if asked.
"""

root_agent = LlmAgent(
    name="google_ads_agent",
    model=Gemini(
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        # Gemini sometimes answers 503 "high demand" / 429 rate limit: retry with backoff.
        retry_options=types.HttpRetryOptions(
            attempts=5, initial_delay=2, max_delay=30, http_status_codes=[429, 500, 503, 504]
        ),
    ),
    description="Answers questions about Google Ads campaigns using live API data.",
    instruction=INSTRUCTION,
    tools=[google_ads_tools],
)
