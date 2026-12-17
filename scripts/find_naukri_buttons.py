import re

with open("data/master/naukri_chatbot.html", "r", encoding="utf-8") as f:
    html = f.read()

# Find buttons or clickable items for options
for m in re.finditer(r'<([^>]+(button|input|li|span|div)[^>]*)>([^<]*(Skip|Save|Others)[^<]*)', html, re.IGNORECASE):
    print(m.group(0))

