"""Update data/master/profile.yaml with optimized Consulting & Strategy profile.
"""

from __future__ import annotations

import yaml
from pathlib import Path


def main() -> None:
    p_path = Path("data/master/profile.yaml")
    with open(p_path, "r", encoding="utf-8") as f:
        p = yaml.safe_load(f)

    p["summary"] = (
        "Strategy & Management Consultant and MBA from Your University with 3+ years of experience "
        "across top-tier strategy consulting (Your Current Company), Founder's Office leadership "
        "(PreviousEmployer), and commercial market-access strategy. Proven track record leading analyst "
        "teams on $6B+ (₹50,000 Cr) engagements for Tier-1 clients (Amazon, Flipkart, Meesho, L’Oréal), "
        "driving ₹2.2+ Crore in new revenue, and building data-driven decision frameworks for C-suite stakeholders "
        "using Power BI, SQL, Python, and financial modeling."
    )

    p["summary_variants"] = {
        "default": p["summary"],
        "consulting": (
            "Strategy Consultant with 3+ years of experience in PE commercial due diligence, market sizing ($6B+ engagements), "
            "and competitive benchmarking at Your Current Company. Experienced in translating complex datasets "
            "into boardroom-ready recommendations for C-suite leadership. MBA from Your University."
        ),
        "strategy": (
            "Growth & Corporate Strategy professional with dual experience in strategy consulting (CurrentEmployer) "
            "and Founder's Office leadership (PreviousEmployer). Generated ₹2.2+ Cr in new commercial revenue "
            "and automated 80% of support queries via GenAI integrations."
        ),
        "product_analytics": (
            "Business & Product Analytics professional skilled in SQL, Python, Power BI, financial modeling, "
            "and metric-driven problem solving. Reduced leadership reporting turnaround from 1 week to 10 minutes. MBA from Your University."
        ),
    }

    p["target_titles"] = [
        "Associate Consultant",
        "Strategy Consultant",
        "Management Consultant",
        "Strategy Manager",
        "Chief of Staff",
        "Founder's Office",
        "Corporate Strategy Manager",
        "Business Analytics Manager",
        "Product Strategy Manager",
    ]

    p["target_locations"] = [
        "Bengaluru, Karnataka, India",
        "Hyderabad, Telangana, India",
        "Mumbai, Maharashtra, India",
        "Remote, India",
    ]

    with open(p_path, "w", encoding="utf-8") as f:
        yaml.dump(p, f, sort_keys=False, allow_unicode=True)

    print("Successfully updated data/master/profile.yaml!")


if __name__ == "__main__":
    main()

