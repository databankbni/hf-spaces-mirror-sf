"""TestSupplier-Advanced-Materials Pte Ltd — dummy source ERP / supplier portal.

One FastAPI app, three surfaces:
  A. Scrapable HTML (real DOM tables)      /  /orders  /orders/{po}  /materials  /materials/{code}  /documents
  B. REST API                              /api/v1/*   (OpenAPI at /api/v1/openapi.json, Swagger at /docs)
  C. Storage layer (stable file URLs)      /files/*

Plus /generator (on-demand data generation with a Data Drift toggle) and
POST /reset ("Restart Sandbox" — restore the seeded baseline, delete generated files).

Config is env-driven (PORT, BASE_URL, DATA_DIR, STORAGE_DIR) — no hardcoded hosts/ports
in app logic. Absolute URLs derive from BASE_URL if set, else from the incoming request.
"""
import asyncio
import json
import mimetypes
import os
import threading
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import (HTMLResponse, PlainTextResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
STORAGE_DIR = Path(os.environ.get("STORAGE_DIR", str(BASE_DIR / "storage")))

SUPPLIER_ID = os.environ.get("SUPPLIER_ID", "TESTSUP-SG")
SUPPLIER_NAME = "TestSupplier-Advanced-Materials Pte Ltd"

# make sure .xlsx gets the right MIME type on every OS
mimetypes.add_type(
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx")
mimetypes.add_type("application/pdf", ".pdf")

app = FastAPI(
    title="TestSupplier-Advanced-Materials — Source ERP",
    description="Dummy supplier ERP/portal emitting order confirmations, CoAs and "
                "quality parameter sheets. Canonical contract v1.",
    version="1.1.0",
    openapi_url="/api/v1/openapi.json",
    docs_url="/docs",
)

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/files", StaticFiles(directory=str(STORAGE_DIR)), name="files")


# ---------------------------------------------------------------- helpers

def _load(name):
    p = DATA_DIR / name
    if not p.exists():
        raise HTTPException(503, f"Seed data missing ({name}) — run seed.py first")
    return json.loads(p.read_text(encoding="utf-8"))


def orders_all():
    return _load("orders.json")


def materials_all():
    return _load("materials.json")


def lots_all():
    return _load("lots.json")


def manifest_all():
    return _load("manifest.json")


def base_url(request: Request) -> str:
    """BASE_URL env wins; otherwise derive from the incoming request."""
    env = os.environ.get("BASE_URL")
    if env:
        return env.rstrip("/")
    return str(request.base_url).rstrip("/")


def find_order(po_number: str):
    for o in orders_all():
        if o.get("po_number") == po_number:
            return o
    raise HTTPException(404, f"order {po_number} not found")


def find_material(code: str):
    for m in materials_all():
        if m["material_code"] == code:
            return m
    raise HTTPException(404, f"material {code} not found")


def find_lot(lot_no: str):
    for l in lots_all():
        if l["lot_no"] == lot_no:
            return l
    raise HTTPException(404, f"lot {lot_no} not found")


def manifest_with_urls(request: Request):
    b = base_url(request)
    items = []
    for it in manifest_all():
        d = dict(it)
        d["url"] = f"{b}/{d.pop('path')}"
        items.append(d)
    return items


def order_summary(o):
    """Summary row for list views — tolerant of drifted keys."""
    return {
        "po_number": o.get("po_number"),
        "confirmation_number": o.get("confirmation_number"),
        "order_date": o.get("order_date") or o.get("order_dt"),
        "ship_to_plant": o.get("ship_to_plant"),
        "status": o.get("status"),
        "currency": o.get("currency"),
        "total_amount": o.get("total_amount"),
        "line_count": len(o.get("lines", [])),
    }


def storage_exists(*parts) -> bool:
    return (STORAGE_DIR.joinpath(*parts)).exists()


def filter_orders(items, status=None, plant=None, q=None):
    """Filter tolerant of drifted keys/values."""
    out = []
    for o in items:
        if status and str(o.get("status", "")).lower() != status.lower():
            continue
        if plant and o.get("ship_to_plant") != plant:
            continue
        if q:
            blob = json.dumps(o).lower()
            if q.lower() not in blob:
                continue
        out.append(o)
    return out


# ---------------------------------------------------------------- surface B: REST API

@app.get("/api/v1/orders", tags=["orders"])
def api_orders(page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=100),
               status: str = Query(None), plant: str = Query(None),
               q: str = Query(None, description="free-text search")):
    all_o = filter_orders(orders_all(), status, plant, q)
    start = (page - 1) * page_size
    items = all_o[start:start + page_size]
    return {
        "page": page,
        "page_size": page_size,
        "total": len(all_o),
        "items": items,
    }


@app.get("/api/v1/orders/{po_number}", tags=["orders"])
def api_order(po_number: str, request: Request):
    o = dict(find_order(po_number))
    oc = o.get("confirmation_number", "")
    b = base_url(request)
    o["_links"] = {
        "self": f"{b}/api/v1/orders/{po_number}",
        "html": f"{b}/orders/{po_number}",
        "pdf": f"{b}/files/orders/{oc}.pdf",
    }
    return o


@app.get("/api/v1/orders/{po_number}/pdf", tags=["orders"])
def api_order_pdf(po_number: str):
    o = find_order(po_number)
    oc = o.get("confirmation_number", "")
    if not storage_exists("orders", f"{oc}.pdf"):
        raise HTTPException(404, "PDF not found")
    return RedirectResponse(url=f"/files/orders/{oc}.pdf")


@app.get("/api/v1/materials", tags=["materials"])
def api_materials(family: str = Query(None)):
    mats = materials_all()
    if family:
        mats = [m for m in mats if m.get("family") == family]
    return mats


@app.get("/api/v1/materials/{material_code}", tags=["materials"])
def api_material(material_code: str):
    return find_material(material_code)


@app.get("/api/v1/coa/{lot_no}", tags=["quality"])
def api_coa(lot_no: str):
    return find_lot(lot_no)


@app.get("/api/v1/documents", tags=["documents"])
def api_documents(request: Request):
    return manifest_with_urls(request)


@app.get("/api/v1/filled", tags=["orders"])
def api_filled(request: Request, id: str = Query(..., description="PO number")):
    """Alias for /api/v1/orders/{id} (kept per original request)."""
    return api_order(id, request)


@app.get("/api/v1/changes", tags=["changes"])
def api_changes(since: str = Query(None, description="seq cursor (integer) or ISO timestamp"),
                entity_type: str = Query(None, description="order | lot | document | material"),
                limit: int = Query(200, ge=1, le=1000)):
    """Change feed: every mutation made by Simulate Activity. Poll with
    ?since=<latest_seq you have seen>. Re-issued documents keep their URL --
    compare sha256/last_modified in /api/v1/documents to catch silent changes."""
    pth = DATA_DIR / "change_log.json"
    log = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    latest = log[-1]["seq"] if log else 0
    if since:
        if since.isdigit():
            log = [e for e in log if e["seq"] > int(since)]
        else:
            log = [e for e in log if e["timestamp"] > since]
    if entity_type:
        log = [e for e in log if e.get("entity_type") == entity_type]
    return {"latest_seq": latest, "count": len(log[:limit]), "events": log[:limit]}


@app.get("/api/v1/conformance", tags=["quality"])
def api_conformance(material_code: str = Query(None)):
    """Gold-layer reference: every lot's measured parameters checked against its
    material's spec_ranges, with explicit violations. Downstream analytics can be
    graded against this."""
    mats = {m["material_code"]: m for m in materials_all()}
    report = []
    for l in lots_all():
        if material_code and l["material_code"] != material_code:
            continue
        spec = mats.get(l["material_code"], {}).get("spec_ranges", {})
        violations = []
        for k, v in l.get("parameters", {}).items():
            sp = spec.get(k)
            if not sp:
                continue
            if sp.get("allowed") is not None:
                if v not in sp["allowed"]:
                    violations.append({"parameter": k, "value": v,
                                       "allowed": sp["allowed"], "unit": sp.get("unit")})
                continue
            if isinstance(v, str):
                continue
            if sp.get("min") is not None and v < sp["min"]:
                violations.append({"parameter": k, "value": v, "bound": "min",
                                   "limit": sp["min"], "unit": sp.get("unit")})
            if sp.get("max") is not None and v > sp["max"]:
                violations.append({"parameter": k, "value": v, "bound": "max",
                                   "limit": sp["max"], "unit": sp.get("unit")})
        report.append({"lot_no": l["lot_no"], "material_code": l["material_code"],
                       "qc_status": l.get("qc_status"),
                       "in_spec": not violations, "violations": violations})
    return {"lots": report,
            "out_of_spec_count": sum(1 for r in report if not r["in_spec"])}


@app.get("/api/v1/orders.csv", tags=["orders"])
def api_orders_csv():
    """All order confirmations flattened to CSV (one row per line item). Columns
    are the union of observed keys, so drifted field names appear as extra
    sparse columns — a fourth extraction surface for the downstream remapper."""
    import csv
    import io
    orders = orders_all()
    hcols, lcols = [], []
    for o in orders:
        for k in o:
            if k != "lines" and k not in hcols:
                hcols.append(k)
        for ln in o.get("lines", []):
            for k in ln:
                if k not in lcols:
                    lcols.append(k)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(hcols + [f"line_{c}" for c in lcols])
    for o in orders:
        head = [o.get(k, "") for k in hcols]
        for ln in o.get("lines", [{}]):
            w.writerow(head + [ln.get(k, "") for k in lcols])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=orders.csv"})


# ---------------------------------------------------------------- webhooks

def _webhooks():
    pth = DATA_DIR / "webhooks.json"
    return json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []


def _save_webhooks(hooks):
    (DATA_DIR / "webhooks.json").write_text(
        json.dumps(hooks, indent=2), encoding="utf-8")


def _log_delivery(entry):
    pth = DATA_DIR / "webhook_log.json"
    log = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    log.append(entry)
    pth.write_text(json.dumps(log[-50:], indent=2), encoding="utf-8")


def notify_webhooks(events):
    """Best-effort push of change events to every registered webhook URL."""
    hooks = _webhooks()
    if not hooks or not events:
        return
    body = json.dumps({"source": SUPPLIER_ID, "event_count": len(events),
                       "events": events}).encode("utf-8")

    def _send(hook):
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            req = urllib.request.Request(
                hook["url"], data=body,
                headers={"Content-Type": "application/json",
                         "X-Source": SUPPLIER_ID})
            with urllib.request.urlopen(req, timeout=4) as r:
                _log_delivery({"url": hook["url"], "timestamp": ts,
                               "status": r.status, "events": len(events)})
        except Exception as exc:
            _log_delivery({"url": hook["url"], "timestamp": ts,
                           "status": f"error: {exc}", "events": len(events)})

    for h in hooks:
        threading.Thread(target=_send, args=(h,), daemon=True).start()


def _recent_feed_events(n):
    pth = DATA_DIR / "change_log.json"
    log = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    return log[-n:] if n else []


@app.get("/api/v1/webhooks", tags=["webhooks"])
def api_webhooks_list():
    return _webhooks()


@app.post("/api/v1/webhooks", tags=["webhooks"])
def api_webhooks_add(url: str = Query(..., description="URL that receives POSTed change events")):
    hooks = _webhooks()
    for h in hooks:
        if h["url"] == url:
            return h
    hook = {"id": f"WH-{len(hooks) + 1:03d}", "url": url,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    hooks.append(hook)
    _save_webhooks(hooks)
    return hook


@app.delete("/api/v1/webhooks/{hook_id}", tags=["webhooks"])
def api_webhooks_delete(hook_id: str):
    hooks = [h for h in _webhooks() if h["id"] != hook_id]
    _save_webhooks(hooks)
    return {"ok": True, "remaining": len(hooks)}


# ---------------------------------------------------------------- auto-simulation

_auto_state = {"enabled": False, "interval_min": 10.0}


async def _auto_loop():
    while _auto_state["enabled"]:
        await asyncio.sleep(max(5.0, _auto_state["interval_min"] * 60))
        if not _auto_state["enabled"]:
            break
        try:
            import runtime_gen
            events = await asyncio.to_thread(runtime_gen.simulate_activity, False)
            notify_webhooks(events)
        except Exception:
            pass


@app.post("/generator/auto", include_in_schema=False)
async def generator_auto(enable: str = Form(None), interval_min: float = Form(10.0)):
    _auto_state["interval_min"] = max(0.1, interval_min)
    if enable == "on" and not _auto_state["enabled"]:
        _auto_state["enabled"] = True
        asyncio.get_running_loop().create_task(_auto_loop())
        msg = (f"Auto-simulation ON — one simulated day every "
               f"{_auto_state['interval_min']:g} min while the server runs.")
    else:
        _auto_state["enabled"] = False
        msg = "Auto-simulation OFF."
    return RedirectResponse(url=f"/generator?msg={quote(msg)}", status_code=303)


@app.post("/generator/webhook", include_in_schema=False)
def generator_webhook(url: str = Form(""), delete: str = Form(None)):
    if delete:
        _save_webhooks([h for h in _webhooks() if h["id"] != delete])
        msg = f"Webhook {delete} removed."
    elif url.strip():
        hook = api_webhooks_add(url.strip())
        msg = f"Webhook {hook['id']} registered: {hook['url']}"
    else:
        msg = "No webhook URL given."
    return RedirectResponse(url=f"/generator?msg={quote(msg)}", status_code=303)


# ---------------------------------------------------------------- surface A: HTML

PAGE_SIZE_HTML = 8


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(request: Request, msg: str = None):
    orders = orders_all()
    lots = lots_all()
    by_status, by_plant = {}, {}
    for o in orders:
        st = str(o.get("status", "?")).lower()
        by_status[st] = by_status.get(st, 0) + 1
        pl = o.get("ship_to_plant", "?")
        by_plant[pl] = by_plant.get(pl, 0) + 1
    pth = DATA_DIR / "change_log.json"
    log = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    return templates.TemplateResponse(request, "index.html", {
        "request": request,
        "supplier": SUPPLIER_NAME,
        "supplier_id": SUPPLIER_ID,
        "n_orders": len(orders),
        "n_materials": len(materials_all()),
        "n_documents": len(manifest_all()),
        "n_lots": len(lots),
        "n_lots_fail": sum(1 for l in lots if l.get("qc_status") == "fail"),
        "n_changes": len(log),
        "by_status": by_status,
        "by_plant": by_plant,
        "msg": msg,
    })


@app.get("/orders", response_class=HTMLResponse, include_in_schema=False)
def orders_page(request: Request, page: int = Query(1, ge=1),
                status: str = Query(None), plant: str = Query(None),
                q: str = Query(None)):
    all_o = filter_orders(orders_all(), status, plant, q)
    n_pages = max(1, -(-len(all_o) // PAGE_SIZE_HTML))
    page = min(page, n_pages)
    rows = [order_summary(o)
            for o in all_o[(page - 1) * PAGE_SIZE_HTML: page * PAGE_SIZE_HTML]]
    qs = ""
    for k, v in (("status", status), ("plant", plant), ("q", q)):
        if v:
            qs += f"&{k}={quote(v)}"
    return templates.TemplateResponse(request, "orders.html", {
        "request": request, "supplier": SUPPLIER_NAME,
        "rows": rows, "page": page, "n_pages": n_pages, "total": len(all_o),
        "status": status or "", "plant": plant or "", "q": q or "", "qs": qs,
        "plants": ["SG-Singapore", "NL-Almere", "US-Phoenix"],
    })


@app.get("/orders/{po_number}", response_class=HTMLResponse, include_in_schema=False)
def order_page(request: Request, po_number: str):
    o = find_order(po_number)
    oc = o.get("confirmation_number", "")
    header = {k: v for k, v in o.items() if k != "lines"}
    lines = o.get("lines", [])
    # union of line keys, first-line order preserved
    line_cols = []
    for ln in lines:
        for k in ln.keys():
            if k not in line_cols:
                line_cols.append(k)
    # doc links per line
    docs = []
    for ln in lines:
        mat = ln.get("material_code")
        lot = ln.get("lot_no")
        entry = {"material_code": mat, "lot_no": lot, "links": []}
        if lot and storage_exists("coa", f"COA-{lot}.pdf"):
            entry["links"].append((f"CoA PDF (COA-{lot}.pdf)", f"/files/coa/COA-{lot}.pdf"))
        if lot:
            entry["links"].append((f"CoA JSON ({lot})", f"/api/v1/coa/{lot}"))
        if mat and storage_exists("quality", f"QUAL-{mat}.xlsx"):
            entry["links"].append((f"Quality sheet (QUAL-{mat}.xlsx)", f"/files/quality/QUAL-{mat}.xlsx"))
        if mat and storage_exists("datasheets", f"DS-{mat}.pdf"):
            entry["links"].append((f"Datasheet (DS-{mat}.pdf)", f"/files/datasheets/DS-{mat}.pdf"))
        docs.append(entry)
    return templates.TemplateResponse(request, "order_detail.html", {
        "request": request, "supplier": SUPPLIER_NAME,
        "po_number": po_number, "oc": oc, "header": header,
        "lines": lines, "line_cols": line_cols, "docs": docs,
        "pdf_url": f"/files/orders/{oc}.pdf" if storage_exists("orders", f"{oc}.pdf") else None,
    })


@app.get("/materials", response_class=HTMLResponse, include_in_schema=False)
def materials_page(request: Request, family: str = Query(None)):
    mats = materials_all()
    if family:
        mats = [m for m in mats if m.get("family") == family]
    return templates.TemplateResponse(request, "materials.html", {
        "request": request, "supplier": SUPPLIER_NAME, "materials": mats,
        "family": family or "",
    })


@app.get("/materials/{material_code}", response_class=HTMLResponse, include_in_schema=False)
def material_page(request: Request, material_code: str):
    m = find_material(material_code)
    lots = [l for l in lots_all() if l["material_code"] == material_code]
    return templates.TemplateResponse(request, "material_detail.html", {
        "request": request, "supplier": SUPPLIER_NAME, "m": m, "lots": lots,
        "qual_url": f"/files/quality/QUAL-{material_code}.xlsx"
        if storage_exists("quality", f"QUAL-{material_code}.xlsx") else None,
        "ds_url": f"/files/datasheets/DS-{material_code}.pdf"
        if storage_exists("datasheets", f"DS-{material_code}.pdf") else None,
    })


@app.get("/documents", response_class=HTMLResponse, include_in_schema=False)
def documents_page(request: Request):
    return templates.TemplateResponse(request, "documents.html", {
        "request": request, "supplier": SUPPLIER_NAME,
        "items": manifest_with_urls(request),
    })


@app.get("/changes", response_class=HTMLResponse, include_in_schema=False)
def changes_page(request: Request):
    pth = DATA_DIR / "change_log.json"
    log = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    return templates.TemplateResponse(request, "changes.html", {
        "request": request, "supplier": SUPPLIER_NAME,
        "events": list(reversed(log)),
    })


# ---------------------------------------------------------------- data generator + sandbox reset

@app.get("/generator", response_class=HTMLResponse, include_in_schema=False)
def generator_page(request: Request, msg: str = None):
    pth = DATA_DIR / "webhook_log.json"
    deliveries = json.loads(pth.read_text(encoding="utf-8")) if pth.exists() else []
    return templates.TemplateResponse(request, "generator.html", {
        "request": request, "supplier": SUPPLIER_NAME,
        "n_orders": len(orders_all()), "n_materials": len(materials_all()),
        "n_documents": len(manifest_all()), "msg": msg,
        "webhooks": _webhooks(), "deliveries": list(reversed(deliveries[-5:])),
        "auto": _auto_state,
    })


@app.post("/generator/orders", include_in_schema=False)
def generator_orders(drift: str = Form(None)):
    import runtime_gen
    created = runtime_gen.generate_orders(4, drift == "on")
    notify_webhooks(_recent_feed_events(len(created)))
    parts = []
    for c in created:
        s = f"{c['po_number']} [{c['template']}]"
        if c["drifts"]:
            s += " drift: " + "; ".join(c["drifts"])
        parts.append(s)
    mode = "Data Drift" if drift == "on" else "Default Mapping"
    msg = f"Generated 4 order confirmations ({mode}) — " + " · ".join(parts)
    return RedirectResponse(url=f"/generator?msg={quote(msg)}", status_code=303)


@app.post("/generator/materials", include_in_schema=False)
def generator_materials(drift: str = Form(None)):
    import runtime_gen
    created = runtime_gen.generate_materials(2, drift == "on")
    notify_webhooks(_recent_feed_events(len(created)))
    parts = []
    for c in created:
        s = f"{c['material_code']} (lot {c['lot_no']}, QC {c['qc_status']})"
        if c["drifts"]:
            s += " drift: " + "; ".join(c["drifts"])
        parts.append(s)
    mode = "Data Drift" if drift == "on" else "Default Mapping"
    msg = f"Generated 2 materials ({mode}) — " + " · ".join(parts)
    return RedirectResponse(url=f"/generator?msg={quote(msg)}", status_code=303)


@app.post("/generator/simulate", include_in_schema=False)
def generator_simulate(drift: str = Form(None)):
    import runtime_gen
    events = runtime_gen.simulate_activity(drift == "on")
    notify_webhooks(events)
    if events:
        msg = (f"Simulated 1 day of supplier activity — {len(events)} event(s): "
               + " · ".join(f"[{e['change_type']}] {e['entity_id']} — {e['note']}"
                            for e in events))
    else:
        msg = "Simulated 1 day — no eligible records to change (try Restart Sandbox)."
    return RedirectResponse(url=f"/generator?msg={quote(msg)}", status_code=303)


@app.post("/reset", include_in_schema=False)
def reset_sandbox():
    import runtime_gen
    r = runtime_gen.reset_to_baseline()
    notify_webhooks([{"entity_type": "sandbox", "entity_id": SUPPLIER_ID,
                      "change_type": "sandbox_reset", "fields_changed": ["*"],
                      "note": "state restored to seeded baseline; change feed cleared",
                      "seq": 0,
                      "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")}])
    msg = (f"Sandbox restored to the seeded baseline — deleted "
           f"{r['files_removed']} generated file(s); back to {r['orders']} orders, "
           f"{r['materials']} materials, {r['documents']} documents. "
           f"Change feed cleared, re-issued documents restored.")
    if r.get("warning"):
        msg += f" WARNING: {r['warning']}"
    return RedirectResponse(url=f"/?msg={quote(msg)}", status_code=303)


# ---------------------------------------------------------------- crawl story

@app.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots(request: Request):
    return (f"User-agent: *\nAllow: /\n\nSitemap: {base_url(request)}/sitemap.xml\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request):
    b = base_url(request)
    urls = [f"{b}/", f"{b}/orders", f"{b}/materials", f"{b}/documents", f"{b}/changes"]
    urls += [f"{b}/orders/{o.get('po_number')}" for o in orders_all()]
    urls += [f"{b}/materials/{m['material_code']}" for m in materials_all()]
    body = "\n".join(f"  <url><loc>{u}</loc></url>" for u in urls)
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           f"{body}\n</urlset>\n")
    return Response(content=xml, media_type="application/xml")


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("app:app", host="0.0.0.0", port=port)
