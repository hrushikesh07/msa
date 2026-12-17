import io
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

SAMPLE = Path(__file__).resolve().parents[2] / "sample_data"
c = TestClient(app)


def up(name):
    r = c.post("/api/v1/files/upload", files={"file": (name, (SAMPLE / name).read_bytes(), "text/csv")})
    assert r.status_code == 200, r.text
    return r.json()


def test_end_to_end():
    ref, inp = up("reference_shipments.csv"), up("partner_shipments.csv")
    s = c.post("/api/v1/mappings/suggest", json={"referenceFileId": ref["id"], "inputFileId": inp["id"]}).json()
    m = {x["referenceField"]: x["inputField"] for x in s["mappings"]}
    assert m["ShipmentNumber"] == "ConsignmentId" and m["Quantity"] == "ShippedQty"
    assert m["ShipmentDate"] == "DispatchDate" and m["CustomerName"] == "Customer"
    assert "ShipmentNumber" in s["keyCandidates"]

    g = c.post("/api/v1/rules/generate", json={
        "prompt": "Match shipment number. Compare customer, origin, destination, quantity and shipment date. "
                  "Ignore punctuation and case in customer names. Flag quantity differences greater than 2%.",
        "referenceFileId": ref["id"], "inputFileId": inp["id"],
        "mappings": [{"referenceField": k, "inputField": v} for k, v in m.items()],
        "keyFields": ["ShipmentNumber"]}).json()
    assert g["errors"] == [] and g["source"] == "heuristic"
    rule = c.post("/api/v1/rules", json={"ruleSet": g["ruleSet"], "referenceFileId": ref["id"],
                                         "inputFileId": inp["id"]}, headers={"X-User": "alice"}).json()
    assert rule["version"] == 1 and rule["approvedBy"] == "alice"

    run = c.post("/api/v1/validation-runs", json={"referenceFileId": ref["id"], "inputFileId": inp["id"],
                                                  "ruleId": rule["id"]}).json()
    run = c.get(f"/api/v1/validation-runs/{run['id']}").json()
    assert run["status"] == "completed", run
    sm = run["summary"]
    assert sm["missingInInput"] == 1 and sm["unexpectedInInput"] == 1 and sm["duplicateInput"] == 1
    assert sm["mismatched"] == 3  # qty (SH-1002), date format (SH-1005), destination (SH-1007)

    exc = c.get(f"/api/v1/validation-runs/{run['id']}/exceptions", params={"type": "MISMATCH"}).json()
    assert exc["total"] == 3
    ex = exc["items"][0]
    expl = c.post(f"/api/v1/exceptions/{ex['id']}/explanation").json()
    assert expl["source"] == "deterministic" and expl["hypotheses"]

    corr = c.get(f"/api/v1/validation-runs/{run['id']}/corrections").json()
    date_fix = next(x for x in corr if x["inputField"] == "DispatchDate")
    assert date_fix["proposedValue"] == "2026-03-12" and date_fix["confidence"] == "medium"
    assert c.get(f"/api/v1/validation-runs/{run['id']}/corrected-copy").status_code == 409
    r = c.post(f"/api/v1/corrections/{date_fix['id']}/review", json={"decision": "approve"}, headers={"X-User": "bob"})
    assert r.json()["status"] == "approved" and r.json()["reviewer"] == "bob"
    out = c.get(f"/api/v1/validation-runs/{run['id']}/corrected-copy")
    assert out.status_code == 200 and "2026-03-12" in out.text
    # original upload untouched
    assert Path(c.get("/api/v1/files").json()[0]["id"]).name  # listing works, no storagePath leaked
    assert "storagePath" not in c.get("/api/v1/files").json()[0]

    x = c.get(f"/api/v1/validation-runs/{run['id']}/report?format=xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert c.get("/api/v1/dashboard").json()["runs"] == 1
    assert any(a["action"] == "correction.approved" for a in c.get("/api/v1/audit").json())


def test_rejects_bad_upload_and_bad_rule():
    r = c.post("/api/v1/files/upload", files={"file": ("evil.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400
    v = c.post("/api/v1/rules/validate", json={"ruleSet": {"ruleName": "x", "rules": []}}).json()
    assert v["valid"] is False and v["errors"]
