import yaml
import json

with open('data/master/profile.yaml', 'r', encoding='utf-8') as f:
    p = yaml.safe_load(f)

print("Contact:")
print(json.dumps(p.get('contact'), indent=2))
print("\nEducation:")
print(json.dumps(p.get('education'), indent=2))
print("\nExperience:")
for exp in p.get('experience', []):
    print(f"  - {exp.get('title')} at {exp.get('company')} ({exp.get('start_date')} to {exp.get('end_date')}, {exp.get('location')})")
print("\nSkills:")
print(json.dumps(p.get('skills'), indent=2))

