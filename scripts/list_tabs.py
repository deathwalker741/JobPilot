import urllib.request
import json

res = urllib.request.urlopen('http://127.0.0.1:9222/json').read()
tabs = json.loads(res)
for t in tabs:
    if t.get('type') == 'page':
        print(f"{t['id']}: {t['title']} -> {t['url']}")

