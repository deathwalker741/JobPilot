import re

with open('data/master/galaxeye_form.html', 'r', encoding='utf-8') as f:
    content = f.read()

m = re.search(r'data-zcqa=["\']rec_\$Captcha["\']', content)
if m:
    start = max(0, m.start() - 200)
    end = min(len(content), m.end() + 800)
    print("Captcha snippet:\n", content[start:end])

