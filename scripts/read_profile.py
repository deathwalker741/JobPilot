import yaml

with open('data/master/profile.yaml', 'r', encoding='utf-8') as f:
    prof = yaml.safe_load(f)

print("Name:", prof.get('personal', {}).get('name'))
print("Email:", prof.get('personal', {}).get('email'))
print("Phone:", prof.get('personal', {}).get('phone'))
print("LinkedIn:", prof.get('personal', {}).get('linkedin'))
print("Location:", prof.get('personal', {}).get('location'))

with open('data/master/answers_bank.yaml', 'r', encoding='utf-8') as f:
    ans = yaml.safe_load(f)
print("\nAnswers Bank:")
print(yaml.dump(ans, default_flow_style=False))

