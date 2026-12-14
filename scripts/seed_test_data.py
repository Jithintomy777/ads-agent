"""One-off: create a demo client account with 3 Search campaigns under the TEST manager account.

Refuses to run unless GOOGLE_ADS_LOGIN_CUSTOMER_ID is a Google Ads *test* manager account,
so it can never create anything in a real account. Not used by the agent (which is read-only).

Usage:  .venv/bin/python scripts/seed_test_data.py
"""

import os
import sys
import time
import uuid
from pathlib import Path

import google.auth
from dotenv import load_dotenv
from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / "ads_agent" / ".env")

MCC = os.environ["GOOGLE_ADS_LOGIN_CUSTOMER_ID"]
CLIENT_NAME = "Shopalyst Demo Client"
FINAL_URL = "https://www.example.com"

CAMPAIGNS = [
    {
        "name": "Summer Sale 2026",
        "budget_inr": 1500,
        "status": "ENABLED",
        "keywords": ["summer sale", "summer discount offers", "end of season sale"],
        "headlines": ["Summer Sale Is Live", "Up To 50% Off Today", "Shop The Summer Edit"],
        "descriptions": ["Big savings on summer favourites. Limited time only.", "Free delivery on orders above Rs 999."],
    },
    {
        "name": "Brand – Always On",
        "budget_inr": 500,
        "status": "ENABLED",
        "keywords": ["shopalyst demo", "shopalyst demo store", "shopalyst demo official"],
        "headlines": ["Shopalyst Demo Official", "Shop The Official Store", "Trusted By Shoppers"],
        "descriptions": ["The official Shopalyst Demo store. Shop the full range.", "Easy returns and fast delivery across India."],
    },
    {
        "name": "New Product Launch",
        "budget_inr": 2500,
        "status": "PAUSED",
        "keywords": ["new launch", "latest product launch", "new arrivals"],
        "headlines": ["Just Launched", "Meet Our Newest Product", "Be The First To Try"],
        "descriptions": ["Discover our newest launch, made for everyday use.", "Pre-order now and get early-bird pricing."],
    },
]


def client_for(login_customer_id: str) -> GoogleAdsClient:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/adwords"])
    return GoogleAdsClient(
        credentials=creds,
        developer_token=os.environ["GOOGLE_ADS_DEVELOPER_TOKEN"],
        login_customer_id=login_customer_id,
        use_proto_plus=True,
    )


def assert_test_manager(client: GoogleAdsClient) -> None:
    ga = client.get_service("GoogleAdsService")
    rows = list(ga.search(customer_id=MCC, query="SELECT customer.test_account, customer.manager FROM customer"))
    c = rows[0].customer
    if not (c.test_account and c.manager):
        sys.exit(f"Refusing: {MCC} is not a TEST manager account (test={c.test_account}, manager={c.manager}).")


def find_or_create_client(client: GoogleAdsClient) -> str:
    ga = client.get_service("GoogleAdsService")
    q = (
        "SELECT customer_client.id, customer_client.descriptive_name FROM customer_client "
        f"WHERE customer_client.level = 1 AND customer_client.descriptive_name = '{CLIENT_NAME}'"
    )
    existing = list(ga.search(customer_id=MCC, query=q))
    if existing:
        cid = str(existing[0].customer_client.id)
        print(f"Client account already exists: {cid}")
        return cid

    customer = client.get_type("Customer")
    customer.descriptive_name = CLIENT_NAME
    customer.currency_code = "INR"
    customer.time_zone = "Asia/Kolkata"
    resp = client.get_service("CustomerService").create_customer_client(customer_id=MCC, customer_client=customer)
    cid = resp.resource_name.split("/")[-1]
    print(f"Created client account: {cid}")
    time.sleep(5)  # let the new account become usable
    return cid


def existing_campaign_names(client: GoogleAdsClient, cid: str) -> set[str]:
    ga = client.get_service("GoogleAdsService")
    return {r.campaign.name for r in ga.search(customer_id=cid, query="SELECT campaign.name FROM campaign WHERE campaign.status != 'REMOVED'")}


def create_campaign(client: GoogleAdsClient, cid: str, spec: dict) -> None:
    enums = client.enums
    suffix = uuid.uuid4().hex[:6]

    # Budget
    op = client.get_type("CampaignBudgetOperation")
    b = op.create
    b.name = f"{spec['name']} budget {suffix}"
    b.amount_micros = spec["budget_inr"] * 1_000_000
    b.delivery_method = enums.BudgetDeliveryMethodEnum.STANDARD
    b.explicitly_shared = False
    budget_rn = client.get_service("CampaignBudgetService").mutate_campaign_budgets(customer_id=cid, operations=[op]).results[0].resource_name

    # Campaign
    op = client.get_type("CampaignOperation")
    c = op.create
    c.name = spec["name"]
    c.status = getattr(enums.CampaignStatusEnum, spec["status"])
    c.advertising_channel_type = enums.AdvertisingChannelTypeEnum.SEARCH
    c.campaign_budget = budget_rn
    c.manual_cpc.enhanced_cpc_enabled = False
    c.network_settings.target_google_search = True
    c.network_settings.target_search_network = True
    c.network_settings.target_content_network = False
    c.contains_eu_political_advertising = enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
    campaign_rn = client.get_service("CampaignService").mutate_campaigns(customer_id=cid, operations=[op]).results[0].resource_name

    # Ad group
    op = client.get_type("AdGroupOperation")
    ag = op.create
    ag.name = f"{spec['name']} – Ad group 1"
    ag.campaign = campaign_rn
    ag.status = enums.AdGroupStatusEnum.ENABLED
    ag.type_ = enums.AdGroupTypeEnum.SEARCH_STANDARD
    ag.cpc_bid_micros = 10 * 1_000_000
    ad_group_rn = client.get_service("AdGroupService").mutate_ad_groups(customer_id=cid, operations=[op]).results[0].resource_name

    # Keywords
    ops = []
    for kw in spec["keywords"]:
        op = client.get_type("AdGroupCriterionOperation")
        k = op.create
        k.ad_group = ad_group_rn
        k.status = enums.AdGroupCriterionStatusEnum.ENABLED
        k.keyword.text = kw
        k.keyword.match_type = enums.KeywordMatchTypeEnum.PHRASE
        ops.append(op)
    client.get_service("AdGroupCriterionService").mutate_ad_group_criteria(customer_id=cid, operations=ops)

    # Responsive search ad
    op = client.get_type("AdGroupAdOperation")
    aga = op.create
    aga.ad_group = ad_group_rn
    aga.status = enums.AdGroupAdStatusEnum.ENABLED
    aga.ad.final_urls.append(FINAL_URL)
    for text in spec["headlines"]:
        asset = client.get_type("AdTextAsset")
        asset.text = text
        aga.ad.responsive_search_ad.headlines.append(asset)
    for text in spec["descriptions"]:
        asset = client.get_type("AdTextAsset")
        asset.text = text
        aga.ad.responsive_search_ad.descriptions.append(asset)
    client.get_service("AdGroupAdService").mutate_ad_group_ads(customer_id=cid, operations=[op])

    print(f"Created campaign: {spec['name']} (₹{spec['budget_inr']}/day, {spec['status']})")


def main() -> None:
    client = client_for(MCC)
    try:
        assert_test_manager(client)
        cid = find_or_create_client(client)
        have = existing_campaign_names(client, cid)
        for spec in CAMPAIGNS:
            if spec["name"] in have:
                print(f"Skipping (already exists): {spec['name']}")
                continue
            create_campaign(client, cid, spec)
        print(f"\nDone. Set GOOGLE_ADS_CUSTOMER_ID={cid} in ads_agent/.env")
    except GoogleAdsException as e:
        for err in e.failure.errors:
            print("ERROR:", err.error_code, err.message, err.location)
        sys.exit(1)


if __name__ == "__main__":
    main()
