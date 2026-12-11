import json, urllib.request

BASE = "http://localhost:8080"
def get(path):
    with urllib.request.urlopen(BASE + path, timeout=3) as r:
        return json.loads(r.read())

checks = []
for path in ["/", "/api/health", "/api/system/status", "/api/appliances"]:
    try:
        payload = get(path)
        checks.append((path, True, str(payload)[:160]))
    except Exception as exc:
        checks.append((path, False, str(exc)))
for path, ok, detail in checks:
    print(("PASS" if ok else "FAIL") + " " + path + " :: " + detail)
if not all(ok for _, ok, _ in checks):
    raise SystemExit(1)
