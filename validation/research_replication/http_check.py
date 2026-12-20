import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:4173"
OUT = ROOT / "review-final" / "http"
OUT.mkdir(parents=True, exist_ok=True)
text = (ROOT / "validation/datasets/r02_synthetic.csv").read_text()
def post(payload, origin=BASE):
    req = Request(BASE+"/api/two-stage", data=json.dumps(payload).encode(),
                  headers={"Content-Type":"application/json", "Origin":origin})
    try:
        with urlopen(req, timeout=180) as r:
            return r.status, json.load(r)
    except HTTPError as e:
        return e.code, json.load(e)
with urlopen(BASE+"/api/two-stage/health") as r:
    assert json.load(r) == {"version":"R03", "local":True}
for path in ["/", "/two-stage.html"]:
    with urlopen(BASE+path) as r:
        assert r.status == 200
for method in ["OLS", "WLS", "fixed", "adaptive"]:
    status, result = post({"csv":text, "method":method})
    (OUT/(method+".json")).write_text(json.dumps(result, indent=2))
    assert status == 200 and result["status"] == "GRID_CONSISTENT"
    print(method, result["parameters"])
for payload, origin, expected in [
    ({"csv":"x,y\n1,2", "method":"OLS"}, BASE, 400),
    ({"csv":text, "method":"bad"}, BASE, 400),
    ({"csv":text, "method":"OLS"}, "http://example.invalid", 403),
]:
    status, result = post(payload, origin)
    assert status == expected, (status,result)
    print("rejected", status)
print("HTTP checks passed")
