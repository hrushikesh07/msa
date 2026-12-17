import hashlib
import re
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response, FileResponse
from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.models import RuleSet, check_columns, field_pairs, summarize
from app.services import anomaly, engine, explain as explain_svc, mapping, report, rulegen
from app.services.llm import get_provider, get_llm_status
from app.services.parsing import ALLOWED_EXT, read_table
from app.services.profiler import profile_dataframe
from app.services import transform as transform_svc
from app.store import new_id, now, store

router = APIRouter(prefix="/api/v1")


@router.get("/ai/status")
async def ai_status():
    return await get_llm_status()


def actor(x_user: str | None) -> str:
    return (x_user or "demo-user")[:80]


def _file(file_id: str) -> dict:
    f = store.state["files"].get(file_id)
    if not f:
        raise HTTPException(404, f"File {file_id} not found")
    return f


def _public(f: dict) -> dict:
    return {k: v for k, v in f.items() if k != "storagePath"}


def _load(f: dict):
    return read_table(f["storagePath"], f["ext"], f.get("sheet"))[0]


# ---------------------------------------------------------------- files
@router.post("/files/upload")
async def upload(file: UploadFile = File(...), x_user: Optional[str] = Header(None)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    fid = new_id()
    folder = store.dir / "uploads" / fid
    folder.mkdir(parents=True)
    path = folder / f"original{ext}"
    h, size, limit = hashlib.sha256(), 0, settings.max_upload_mb * 1024 * 1024
    with open(path, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                path.unlink()
                raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
            h.update(chunk)
            out.write(chunk)
    try:
        df, warnings, sheet = read_table(path, ext)
    except Exception as e:
        path.unlink(missing_ok=True)
        raise HTTPException(422, f"Could not parse file: {e}")
    rec = {"id": fid, "name": Path(file.filename).name[:200], "ext": ext, "size": size, "checksum": h.hexdigest(),
           "sheet": sheet, "rowCount": len(df), "warnings": warnings, "profile": profile_dataframe(df),
           "uploadedAt": now(), "storagePath": str(path)}
    with store.lock:
        store.state["files"][fid] = rec
        store.save()
    store.audit(actor(x_user), "file.upload", "file", fid, {"name": rec["name"], "checksum": rec["checksum"]})
    return _public(rec)


@router.get("/files")
def list_files():
    return [_public(f) for f in store.state["files"].values()]


@router.get("/files/{file_id}/profile")
def file_profile(file_id: str):
    f = _file(file_id)
    # valueSample is internal, used for mapping scoring
    cols = [{k: v for k, v in c.items() if k != "valueSample"} for c in f["profile"]["columns"]]
    return {"fileId": file_id, "rowCount": f["profile"]["rowCount"], "columns": cols, "warnings": f["warnings"]}


# ---------------------------------------------------------------- mappings
class SuggestReq(BaseModel):
    referenceFileId: str
    inputFileId: str


@router.post("/mappings/suggest")
async def suggest(req: SuggestReq):
    rp, ip = _file(req.referenceFileId)["profile"], _file(req.inputFileId)["profile"]
    s = mapping.suggest_mappings(rp, ip)
    llm = get_provider()
    if llm:
        s = await mapping.refine_with_llm(llm, rp, ip, s)
    return s


class MappingItem(BaseModel):
    referenceField: str
    inputField: Optional[str] = None


class TemplateReq(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    mappings: list[MappingItem]
    keyFields: list[str] = []


@router.post("/mapping-templates")
def save_template(req: TemplateReq, x_user: Optional[str] = Header(None)):
    tid = new_id()
    rec = {"id": tid, **req.model_dump(), "createdAt": now(), "createdBy": actor(x_user)}
    with store.lock:
        store.state["templates"][tid] = rec
        store.save()
    store.audit(actor(x_user), "mapping_template.save", "mapping_template", tid, {"name": req.name})
    return rec


@router.get("/mapping-templates")
def list_templates():
    return list(store.state["templates"].values())


# ---------------------------------------------------------------- rules
class GenerateReq(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    referenceFileId: str
    inputFileId: str
    mappings: list[MappingItem]
    keyFields: list[str] = []


@router.post("/rules/generate")
async def generate_rules(req: GenerateReq):
    rp, ip = _file(req.referenceFileId)["profile"], _file(req.inputFileId)["profile"]
    try:
        return await rulegen.generate_ruleset(get_provider(), req.prompt, [m.model_dump() for m in req.mappings],
                                              req.keyFields, rp, ip)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))


class ValidateRuleReq(BaseModel):
    ruleSet: dict
    referenceFileId: Optional[str] = None
    inputFileId: Optional[str] = None


def _validate_ruleset(raw: dict, ref_id: str | None, in_id: str | None) -> tuple[RuleSet | None, list[str]]:
    try:
        rs = RuleSet.model_validate(raw)
    except ValidationError as e:
        return None, [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()]
    errors: list[str] = []
    if ref_id and in_id:
        errors = check_columns(rs, [c["name"] for c in _file(ref_id)["profile"]["columns"]],
                               [c["name"] for c in _file(in_id)["profile"]["columns"]])
    return rs, errors


@router.post("/rules/validate")
def validate_rules(req: ValidateRuleReq):
    rs, errors = _validate_ruleset(req.ruleSet, req.referenceFileId, req.inputFileId)
    return {"valid": rs is not None and not errors, "errors": errors, "summary": summarize(rs) if rs else []}


@router.post("/rules")
def save_rule(req: ValidateRuleReq, x_user: Optional[str] = Header(None)):
    rs, errors = _validate_ruleset(req.ruleSet, req.referenceFileId, req.inputFileId)
    if rs is None or errors:
        raise HTTPException(422, {"errors": errors})
    with store.lock:
        versions = [r["version"] for r in store.state["rules"].values() if r["ruleName"] == rs.ruleName]
        version = max(versions, default=0) + 1
        rs.version = version
        rid = new_id()
        rec = {"id": rid, "ruleName": rs.ruleName, "version": version, "ruleSet": rs.model_dump(exclude_none=True),
               "status": "approved", "approvedBy": actor(x_user), "approvedAt": now(), "summary": summarize(rs)}
        store.state["rules"][rid] = rec
        store.save()
    store.audit(actor(x_user), "rule.approve", "rule", rid, {"name": rs.ruleName, "version": version})
    return rec


@router.get("/rules")
def list_rules():
    return list(store.state["rules"].values())


@router.get("/rules/{rule_id}")
def get_rule(rule_id: str):
    r = store.state["rules"].get(rule_id)
    if not r:
        raise HTTPException(404, "Rule not found")
    return r


@router.get("/rules/{rule_id}/download")
def download_rule(rule_id: str):
    r = get_rule(rule_id)
    import json
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", r["ruleName"])
    return Response(json.dumps(r["ruleSet"], indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}_v{r["version"]}.json"'})


# ---------------------------------------------------------------- validation runs
class RunReq(BaseModel):
    referenceFileId: str
    inputFileId: str
    ruleId: str


async def _execute_run(run_id: str):
    run = store.state["runs"][run_id]
    try:
        run["status"] = "running"
        store.save()
        ref, inp = _file(run["referenceFile"]["id"]), _file(run["inputFile"]["id"])
        rs = RuleSet.model_validate(store.state["rules"][run["ruleId"]]["ruleSet"])
        ref_df, in_df = _load(ref), _load(inp)
        res = engine.run_validation(ref_df, in_df, rs)
        for ex in res["exceptions"]:
            ex["id"] = f"{run_id}.e{ex['seq']}"
        anomalies = anomaly.detect_anomalies(ref_df, in_df, field_pairs(rs))
        corrections = explain_svc.build_corrections(run_id, res["exceptions"])
        # Exact pass/fail decisions remain deterministic. Ollama adds an AI interpretation of the results.
        ai_insights = await explain_svc.analyze_validation(get_provider(), res["summary"], res["exceptions"], anomalies)
        store.save_results(run_id, {"exceptions": res["exceptions"], "anomalies": anomalies,
                                    "corrections": corrections, "aiInsights": ai_insights})
        run["summary"] = {**res["summary"], "anomalies": len(anomalies), "corrections": len(corrections)}
        run["status"], run["completedAt"] = "completed", now()
    except Exception as e:  # surfaced to the user; details stay in logs
        run["status"], run["error"] = "failed", str(e)[:300]
    store.save()


@router.post("/validation-runs", status_code=202)
def start_run(req: RunReq, bg: BackgroundTasks, x_user: Optional[str] = Header(None)):
    ref, inp = _file(req.referenceFileId), _file(req.inputFileId)
    rule = store.state["rules"].get(req.ruleId)
    if not rule or rule["status"] != "approved":
        raise HTTPException(422, "Rule must exist and be approved")
    rid = new_id()
    brief = lambda f: {"id": f["id"], "name": f["name"], "checksum": f["checksum"]}
    run = {"id": rid, "status": "queued", "createdAt": now(), "createdBy": actor(x_user),
           "referenceFile": brief(ref), "inputFile": brief(inp), "ruleId": rule["id"], "ruleName": rule["ruleName"],
           "ruleVersion": rule["version"], "engineVersion": engine.ENGINE_VERSION, "summary": None}
    with store.lock:
        store.state["runs"][rid] = run
        store.save()
    store.audit(actor(x_user), "run.start", "run", rid, {"rule": rule["id"], "version": rule["version"]})
    bg.add_task(_execute_run, rid)  # production: Celery/Dramatiq worker
    return run


def _run(run_id: str) -> dict:
    r = store.state["runs"].get(run_id)
    if not r:
        raise HTTPException(404, "Run not found")
    return r


@router.get("/validation-runs")
def list_runs():
    return sorted(store.state["runs"].values(), key=lambda r: r["createdAt"], reverse=True)


@router.get("/validation-runs/{run_id}")
def get_run(run_id: str):
    return _run(run_id)


@router.get("/validation-runs/{run_id}/exceptions")
def get_exceptions(run_id: str, type: Optional[str] = None, search: Optional[str] = None,
                   page: int = Query(1, ge=1), pageSize: int = Query(25, ge=1, le=200)):
    _run(run_id)
    items = store.load_results(run_id)["exceptions"]
    if type:
        items = [e for e in items if e["type"] == type]
    if search:
        q = search.lower()
        items = [e for e in items if q in e["key"].lower() or any(
            q in str(f["referenceValue"]).lower() or q in str(f["inputValue"]).lower() for f in e["failures"])]
    total = len(items)
    return {"total": total, "page": page, "pageSize": pageSize, "items": items[(page - 1) * pageSize: page * pageSize]}


@router.get("/validation-runs/{run_id}/anomalies")
def get_anomalies(run_id: str):
    _run(run_id)
    return store.load_results(run_id)["anomalies"]


@router.get("/validation-runs/{run_id}/ai-insights")
def get_validation_ai_insights(run_id: str):
    _run(run_id)
    return store.load_results(run_id).get("aiInsights", {
        "source": "ollama", "status": "pending", "overview": "AI analysis is being prepared.",
        "topIssues": [], "recommendations": []
    })


@router.get("/validation-runs/{run_id}/corrections")
def get_corrections(run_id: str):
    _run(run_id)
    return store.load_results(run_id)["corrections"]


def _split(composite: str) -> str:
    return composite.split(".")[0]


@router.post("/exceptions/{exception_id}/explanation")
async def explain_exception(exception_id: str):
    run_id = _split(exception_id)
    _run(run_id)
    res = store.load_results(run_id)
    ex = next((e for e in res["exceptions"] if e["id"] == exception_id), None)
    if not ex:
        raise HTTPException(404, "Exception not found")
    ex["explanation"] = await explain_svc.explain(get_provider(), ex)
    store.save_results(run_id, res)
    return ex["explanation"]


class ReviewReq(BaseModel):
    decision: Literal["approve", "reject", "edit"]
    editedValue: Optional[str] = Field(default=None, max_length=1000)


@router.post("/corrections/{correction_id}/review")
def review_correction(correction_id: str, req: ReviewReq, x_user: Optional[str] = Header(None)):
    run_id = _split(correction_id)
    _run(run_id)
    with store.lock:
        res = store.load_results(run_id)
        c = next((c for c in res["corrections"] if c["id"] == correction_id), None)
        if not c:
            raise HTTPException(404, "Correction not found")
        if req.decision == "edit" and not req.editedValue:
            raise HTTPException(422, "editedValue is required for 'edit'")
        c["status"] = {"approve": "approved", "reject": "rejected", "edit": "edited"}[req.decision]
        c["finalValue"] = (req.editedValue if req.decision == "edit" else c["proposedValue"]) \
            if req.decision != "reject" else None
        c["reviewer"], c["reviewedAt"] = actor(x_user), now()
        store.save_results(run_id, res)
    store.audit(actor(x_user), f"correction.{c['status']}", "correction", correction_id,
                {"field": c["inputField"], "original": c["originalValue"], "final": c["finalValue"]})
    return c


@router.get("/validation-runs/{run_id}/report")
def download_report(run_id: str, format: Literal["xlsx", "csv"] = "xlsx"):
    run = _run(run_id)
    if run["status"] != "completed":
        raise HTTPException(409, "Run is not completed")
    res = store.load_results(run_id)
    if format == "csv":
        return Response(report.build_csv(res), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="report_{run_id}.csv"'})
    return Response(report.build_xlsx(run, res),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="report_{run_id}.xlsx"'})


@router.get("/validation-runs/{run_id}/corrected-copy")
def corrected_copy(run_id: str):
    run = _run(run_id)
    if run["status"] != "completed":
        raise HTTPException(409, "Run is not completed")
    res = store.load_results(run_id)
    if not any(c["status"] in ("approved", "edited") for c in res["corrections"]):
        raise HTTPException(409, "No approved corrections to apply")
    inp = _file(run["inputFile"]["id"])
    data, mime, ext = report.build_corrected_copy(_load(inp), res["corrections"], inp["ext"])
    store.audit("system", "corrected_copy.export", "run", run_id, {})
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="corrected_{run_id}{ext}"'})


# ---------------------------------------------------------------- dashboard / audit
@router.get("/dashboard")
def dashboard():
    runs = list(store.state["runs"].values())
    done = [r for r in runs if r["status"] == "completed" and r["summary"]]
    return {
        "filesProcessed": len(store.state["files"]), "runs": len(runs),
        "passRate": round(sum(r["summary"]["passRate"] for r in done) / len(done), 2) if done else None,
        "openExceptions": sum(r["summary"]["exceptions"] for r in done),
        "anomalyAlerts": sum(r["summary"]["anomalies"] for r in done),
        "savedTemplates": len(store.state["templates"]), "savedRules": len(store.state["rules"]),
        "recentRuns": sorted(runs, key=lambda r: r["createdAt"], reverse=True)[:5],
    }


@router.get("/audit")
def audit(limit: int = Query(100, ge=1, le=1000)):
    return store.state["audit"][-limit:][::-1]


# ---------------------------------------------------------------- AI file transformation
class TransformPlanReq(BaseModel):
    fileId: str
    prompt: str = Field(min_length=3, max_length=8000)


class TransformExecuteReq(BaseModel):
    fileId: str
    plan: dict


@router.post("/transformations/plan")
async def create_transformation_plan(req: TransformPlanReq):
    source = _file(req.fileId)
    df = _load(source)
    sample = df.head(5).fillna("").to_dict(orient="records")
    try:
        plan = await transform_svc.create_plan(get_provider(), req.prompt, list(df.columns), sample)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"fileId": req.fileId, "sourceName": source["name"], "plan": plan.model_dump(),
            "rowCount": len(df), "columns": list(df.columns)}


@router.post("/transformations/execute", status_code=201)
def execute_transformation(req: TransformExecuteReq, x_user: Optional[str] = Header(None)):
    source = _file(req.fileId)
    original = _load(source)
    try:
        plan = transform_svc.TransformPlan.model_validate(req.plan)
        result, changes = transform_svc.execute(original, plan)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc))
    tid = new_id()
    folder = store.dir / "outputs" / tid
    folder.mkdir(parents=True, exist_ok=True)
    out_path = folder / (Path(source["name"]).stem + "_modified.xlsx")
    result.to_excel(out_path, index=False, engine="openpyxl")
    rec = {"id": tid, "fileId": req.fileId, "sourceName": source["name"],
           "name": out_path.name, "rowCount": len(result), "columnCount": len(result.columns),
           "columns": list(result.columns), "changes": changes, "summary": plan.summary,
           "createdAt": now(), "storagePath": str(out_path)}
    with store.lock:
        store.state["transformations"][tid] = rec
        store.save()
    store.audit(actor(x_user), "file.transform", "transformation", tid,
                {"sourceFileId": req.fileId, "operations": len(changes), "outputRows": len(result)})
    return {k: v for k, v in rec.items() if k != "storagePath"}


@router.get("/transformations")
def list_transformations():
    return [{k: v for k, v in r.items() if k != "storagePath"}
            for r in sorted(store.state["transformations"].values(), key=lambda x: x["createdAt"], reverse=True)]


@router.get("/transformations/{transformation_id}/preview")
def transformation_preview(transformation_id: str, page: int = Query(1, ge=1), pageSize: int = Query(25, ge=1, le=200)):
    rec = store.state["transformations"].get(transformation_id)
    if not rec:
        raise HTTPException(404, "Transformation not found")
    df = read_table(rec["storagePath"], ".xlsx")[0]
    start = (page - 1) * pageSize
    return {"total": len(df), "page": page, "pageSize": pageSize, "columns": list(df.columns),
            "items": df.iloc[start:start + pageSize].fillna("").to_dict(orient="records")}


@router.get("/transformations/{transformation_id}/download")
def download_transformation(transformation_id: str):
    rec = store.state["transformations"].get(transformation_id)
    if not rec:
        raise HTTPException(404, "Transformation not found")
    return FileResponse(rec["storagePath"], filename=rec["name"],
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
