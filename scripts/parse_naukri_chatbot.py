import re

with open("data/master/naukri_chatbot.html", "r", encoding="utf-8") as f:
    html = f.read()

print("Text lines:")
clean = re.sub(r'<[^>]+>', '\n', html)
for line in clean.splitlines():
    l = line.strip()
    if l:
        print(" ", l)

