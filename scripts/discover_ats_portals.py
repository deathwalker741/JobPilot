import asyncio
import re
import httpx
import yaml

# Curated candidate list from MNCs, Product, Remote (excluding Stripe)
COMPANIES = [
    # MNCs / Consulting / Pharma / Retail / Tech
    "McKinsey", "BCG", "Bain", "Kearney", "Oliver Wyman", "LEK Consulting", "Simon-Kucher",
    "Alvarez and Marsal", "FTI Consulting", "Accenture", "Deloitte", "IQVIA", "Trinity Life Sciences",
    "Novartis", "Pfizer", "Roche", "AstraZeneca", "Sanofi", "Eli Lilly", "GSK", "Johnson & Johnson",
    "Merck", "Abbott", "Medtronic", "Novo Nordisk", "Takeda", "Amgen", "Gilead", "Siemens Healthineers",
    "Amazon", "Walmart", "Target", "Lowes", "Loreal", "Unilever", "P&G", "Reckitt", "Nestle",
    "PepsiCo", "Coca-Cola", "Mondelez", "Nike", "Adidas", "IKEA", "Diageo",
    "Microsoft", "Google", "Adobe", "Salesforce", "SAP", "Oracle", "Cisco", "Intuit",
    "ServiceNow", "Workday", "Visa", "Mastercard", "American Express", "PayPal",
    "JPMorgan", "Goldman Sachs", "Morgan Stanley", "Barclays", "BlackRock", "Fidelity",
    "S&P Global", "Gartner", "Thomson Reuters", "NielsenIQ", "Kantar", "Experian",
    "Uber", "Booking", "Agoda", "Expedia", "Schneider Electric", "Honeywell",
    # Product Companies (India & Global SaaS)
    "Flipkart", "Meesho", "Swiggy", "Zomato", "Zepto", "Blinkit", "BigBasket", "Nykaa", "Myntra",
    "Urban Company", "Lenskart", "Purplle", "Mamaearth", "FirstCry", "Cars24", "Spinny", "CarDekho",
    "Ola", "Rapido", "MakeMyTrip", "Ixigo", "BookMyShow", "Rentomojo", "Wakefit",
    "Razorpay", "PhonePe", "CRED", "Groww", "Zerodha", "PayU", "Cashfree", "Juspay", "Pine Labs",
    "BharatPe", "Slice", "Jupiter", "Fi Money", "Navi", "Acko", "Digit Insurance", "Policybazaar",
    "Smallcase", "Dhan", "Khatabook", "Yubi", "Perfios", "Setu", "Jodo",
    "Zoho", "Freshworks", "Postman", "BrowserStack", "Chargebee", "Icertis", "Druva", "Zenoti",
    "Darwinbox", "Keka", "LeadSquared", "MoEngage", "WebEngage", "CleverTap", "HighRadius",
    "Sprinklr", "Innovaccer", "Cohesity", "Databricks", "Snowflake", "Rubrik", "Confluent",
    "Tekion", "Whatfix", "Yellow.ai", "Gupshup", "Sprinto", "Drivetrain", "Enterpret", "Hevo",
    "Udaan", "Moglix", "Infra.Market", "Zetwerk", "OfBusiness", "Delhivery", "Shiprocket",
    "Porter", "BlackBuck", "Shadowfax", "PharmEasy", "Tata 1mg", "Practo", "HealthifyMe",
    "Cult.fit", "Dozee", "upGrad", "PhysicsWallah", "Unacademy",
    # Remote-First Companies
    "GitLab", "GitHub", "Automattic", "Canonical", "HashiCorp", "Cloudflare", "MongoDB",
    "Elastic", "Grafana Labs", "Supabase", "PostHog", "Vercel", "Netlify", "Sentry",
    "LaunchDarkly", "CircleCI", "Sourcegraph", "Temporal", "Airbyte", "dbt Labs", "Dagster",
    "ClickHouse", "PlanetScale", "Tailscale", "DigitalOcean",
    "Zapier", "Notion", "Linear", "Figma", "Loom", "Miro", "Airtable", "Coda", "ClickUp",
    "Asana", "Atlassian", "Webflow", "Framer", "Retool", "Typeform", "Calendly", "Buffer",
    "Help Scout", "Ghost", "37signals", "Doist", "Toggl", "Pitch", "Raycast", "Contra",
    "Deel", "Remote", "Oyster", "Rippling", "Gusto", "Multiplier", "Velocity Global", "Papaya Global",
    "Brex", "Ramp", "Mercury", "Wise", "Revolut", "Coinbase", "Kraken", "Consensys", "Alchemy",
    "Shopify", "Gumroad", "Lemon Squeezy", "Paddle", "Paystack", "Flywire", "Xero",
    "Scale AI", "Hugging Face", "LangChain", "Cohere", "Weights & Biases", "Jasper", "Copy.ai",
    "Perplexity", "ElevenLabs", "Runway", "Okta", "1Password", "CrowdStrike", "Wiz", "Snyk",
    "Proton", "HubSpot", "Customer.io", "ActiveCampaign", "Contentsquare", "Amplitude", "Mixpanel",
    "DuckDuckGo", "Wikimedia", "Toptal", "Lyft", "Robinhood", "Dropbox", "Reddit", "Airbnb",
    "Twilio", "Spotify", "Netflix", "Palantir",
]

def slug_candidates(name: str) -> list[str]:
    clean = name.lower().replace("&", "and").replace(".", "").replace("'", "")
    no_space = re.sub(r"[^a-z0-9]", "", clean)
    dashed = re.sub(r"[^a-z0-9]+", "-", clean).strip("-")
    cands = []
    for c in [no_space, dashed]:
        if c and c not in cands:
            cands.append(c)
    return cands

async def check_one(client: httpx.AsyncClient, sem: asyncio.Semaphore, name: str, ats: str, slug: str):
    async with sem:
        try:
            if ats == "greenhouse":
                r = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", timeout=3.5)
                if r.status_code == 200:
                    jobs = r.json().get("jobs", [])
                    if isinstance(jobs, list) and len(jobs) > 0:
                        return {"name": name, "ats": "greenhouse", "board_token": slug, "job_count": len(jobs)}
            elif ats == "lever":
                r = await client.get(f"https://api.lever.co/v0/postings/{slug}?mode=json", timeout=3.5)
                if r.status_code == 200:
                    jobs = r.json()
                    if isinstance(jobs, list) and len(jobs) > 0:
                        return {"name": name, "ats": "lever", "board_token": slug, "job_count": len(jobs)}
            elif ats == "ashby":
                r = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", timeout=3.5)
                if r.status_code == 200:
                    jobs = r.json().get("jobs", [])
                    if isinstance(jobs, list) and len(jobs) > 0:
                        return {"name": name, "ats": "ashby", "board_token": slug, "job_count": len(jobs)}
        except Exception:
            pass
    return None

async def main():
    sem = asyncio.Semaphore(80)
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}) as client:
        tasks = []
        for name in COMPANIES:
            for slug in slug_candidates(name):
                for ats in ("greenhouse", "lever", "ashby"):
                    tasks.append(check_one(client, sem, name, ats, slug))
        print(f"Probing {len(tasks)} endpoints across {len(COMPANIES)} companies...", flush=True)
        results = await asyncio.gather(*tasks)
    by_name = {}
    for r in results:
        if r is not None and r["name"] not in by_name:
            by_name[r["name"]] = r
    found = list(by_name.values())
    print(f"Probed {len(COMPANIES)} companies -> Found {len(found)} live ATS career boards!")
    by_ats = {}
    for f in found:
        by_ats[f["ats"]] = by_ats.get(f["ats"], 0) + 1
    print("Breakdown by ATS:", by_ats)
    with open("data/master/discovered_ats_boards.yaml", "w", encoding="utf-8") as fp:
        yaml.safe_dump({"companies": found}, fp, sort_keys=False)
    for f in found[:25]:
        print(f"  - {f['name']}: {f['ats']} ({f['board_token']}) [{f['job_count']} jobs]")

if __name__ == "__main__":
    asyncio.run(main())
