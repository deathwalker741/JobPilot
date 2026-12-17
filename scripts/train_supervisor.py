"""Train and enrich the supervisor rulebook (data/learned_corrections.json)
with consulting domain rules, recruiter post patterns, and few-shot rules.
"""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    learned_file = Path("data/learned_corrections.json")
    if not learned_file.exists():
        d = {
            "blocked_email_substrings": ["CurrentEmployer", "collabs@", "noreply@"],
            "blocked_post_keywords": [],
            "blocked_role_title_substrings": ["intern", "passionate individuals"],
            "non_human_greeting_tokens": ["linkedin", "feed", "post", "hiring", "civil", "er"],
            "company_name_normalizations": {},
            "few_shot_training_rules": [],
        }
    else:
        d = json.loads(learned_file.read_text(encoding="utf-8"))

    # 1. Company normalizations for Consulting & Strategy
    company_norms = {
        "deloitte": "Deloitte",
        "pwc": "PwC",
        "ey": "EY",
        "kpmg": "KPMG",
        "mckinsey": "McKinsey & Company",
        "bain": "Bain & Company",
        "bcg": "Boston Consulting Group (BCG)",
        "zs": "ZS Associates",
        "zsassociates": "ZS Associates",
        "accenture": "Accenture Strategy",
        "urbancompany": "Urban Company",
        "fiaglobal": "Fia Global",
        "vitasta": "Vitasta Consulting",
        "CurrentEmployer": "Your Current Company",
    }
    d.setdefault("company_name_normalizations", {}).update(company_norms)

    # 2. Blocked keywords (technical non-MBA roles at consulting firms)
    blocked_kws = [
        "water resources",
        "red teaming",
        "penetration tester",
        "soc analyst",
        "cyber security engineer",
        "civil draughtsman",
        "sap abap",
        "mulesoft",
    ]
    for kw in blocked_kws:
        if kw not in d.setdefault("blocked_post_keywords", []):
            d["blocked_post_keywords"].append(kw)

    # 3. Few-shot training rules for Consulting, Home Feed & Tailoring
    consulting_rules = [
        "For Consulting and Strategy roles (Deloitte, PwC, EY, KPMG, ZS Associates, McKinsey, Bain, BCG, boutique firms), highlight FirstName's 3+ years at Your Current Company leading PE commercial due diligence, market sizing ($6B+), TAM forecasting (₹50,000 Cr), and C-suite client decks.",
        "When evaluating LinkedIn posts for Consulting firms (Deloitte, PwC, EY, KPMG), strictly filter out technical cybersecurity (Red Teaming, SOC, Penetration Testing) and infrastructure/water resources engineering roles that do not match MBA Strategy/Consultant profiles.",
        "When detecting application forms, always capture naked domains and shortlinks ('lnkd.in/', 'forms.gle/', 'docs.google.com/forms/', 'typeform.com/', 'airtable.com/', 'tally.so/') even if the poster omitted the 'https://' prefix, and automatically normalize them with https://.",
        "When de-obfuscating recruiter emails, convert patterns like '[at]', '(at)', ' at ', '[dot]', '(dot)', ' dot ' into valid '@' and '.' characters before regex parsing.",
    ]
    for rule in consulting_rules:
        if rule not in d.setdefault("few_shot_training_rules", []):
            d["few_shot_training_rules"].append(rule)

    learned_file.parent.mkdir(parents=True, exist_ok=True)
    learned_file.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print(f"Successfully trained {learned_file}!")
    print(f"  - Company normalizations: {len(d['company_name_normalizations'])}")
    print(f"  - Blocked keywords: {len(d['blocked_post_keywords'])}")
    print(f"  - Few-shot rules: {len(d['few_shot_training_rules'])}")


if __name__ == "__main__":
    main()

