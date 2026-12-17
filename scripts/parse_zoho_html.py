import re
from html.parser import HTMLParser

with open('data/master/galaxeye_form.html', 'r', encoding='utf-8') as f:
    content = f.read()

# Find lyte-yield or containers
print("=== LABELS FOUND ===")
labels = re.findall(r'<label[^>]*>(.*?)</label>', content, re.DOTALL)
for l in labels:
    clean = re.sub(r'<[^>]+>', '', l).strip()
    if clean:
        print(f"Label: {clean}")

print("\n=== INPUTS AND THEIR IMMEDIATE CONTEXT ===")
for m in re.finditer(r'<input[^>]+name=["\']([^"\']+)["\'][^>]*>', content):
    name = m.group(1)
    start = max(0, m.start() - 300)
    end = min(len(content), m.end() + 100)
    context = content[start:end]
    clean_txt = re.sub(r'<[^>]+>', ' ', context)
    clean_txt = re.sub(r'\s+', ' ', clean_txt).strip()
    print(f"Name: {name}")
    print(f"Context: {clean_txt[-150:]}\n")

print("\n=== ALL DATA-ZCQA ATTRIBUTES ===")
for m in re.finditer(r'data-zcqa=["\']([^"\']+)["\']', content):
    print(f"data-zcqa: {m.group(1)}")
