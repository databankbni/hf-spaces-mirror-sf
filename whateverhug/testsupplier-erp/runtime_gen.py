"""runtime_gen.py — on-demand data generation for the Data Generator page.

Reuses the building blocks in seed.py. Everything generated here is appended to
./data JSON + ./data/manifest.json and written to ./storage, so it shows up on
every surface (HTML, API, Document Library) immediately.

Drift toggle semantics ("Data Drift" vs "Default Mapping"):
  - Orders  + drift ON : 1-2 random field drifts in the JSON/HTML record AND the
    confirmation PDF uses template v2 (~50% different layout: renamed columns that
    CAN be mapped, plus extra columns — HS Code, Origin, Freight, bank block — that
    intentionally have NO canonical mapping).
  - Materials + drift ON: 1-2 top-level key renames in the material JSON record and
    drifted column headers in the generated quality XLSX.
  - Runtime drift is NOT recorded in ground_truth_remap_key.json (exploration data).
"""
import copy
import json
import random
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

import seed
from seed import (BUYERS, DATA_DIR, FX, INCOTERMS, PLANTS, QTY_RANGE,
                  SIGNATORIES, STATUSES, STORAGE_DIR, SUPPLIER, SUPPLIER_ADDR,
                  gas_specs, precursor_specs, lot_qc_status, sha256_of,
                  write_datasheet_pdf, write_oc_pdf, write_text_coa_pdf,
                  xlsx_wide_params_rows)

CUSTOMER = "ASM"
FAMILY_PRICE = {"precursor": 3200.0, "process_gas": 1200.0, "wafer": 90.0}

# pool of plausible new materials the "Generate materials" button draws from
def _wafer_specs(diam, th_lo, th_hi, orient, dopant, res_lo, res_hi,
                 ttv, bow, warp, pc):
    S = seed.S
    return {
        "diameter_mm": S("mm", diam - 0.2, diam + 0.2),
        "thickness_um": S("µm", th_lo, th_hi),
        "orientation": S(None, allowed=[orient]),
        "resistivity_ohm_cm": S("ohm·cm", res_lo, res_hi),
        "dopant": S(None, allowed=[dopant]),
        "ttv_um": S("µm", None, ttv),
        "bow_um": S("µm", None, bow),
        "warp_um": S("µm", None, warp),
        "particle_count_gt0p12um": S("count", None, pc),
        "edge_exclusion_mm": S("mm", 2.0, 3.0),
    }


MATERIAL_POOL = [
    {"material_code": "PREC-TDMAT-01",
     "name": "Tetrakis(dimethylamino)titanium (TDMAT)", "family": "precursor",
     "cas_number": "3275-24-9", "un_number": "UN 3394", "base_unit": "L",
     "hazard_class": "4.2 Pyrophoric liquid",
     "spec_ranges": precursor_specs(99.99, 0.93, 0.97), "usd_price": 4100.0},
    {"material_code": "PREC-HCDS-01",
     "name": "Hexachlorodisilane (HCDS)", "family": "precursor",
     "cas_number": "13465-77-5", "un_number": "UN 1993", "base_unit": "L",
     "hazard_class": "8 Corrosive liquid",
     "spec_ranges": precursor_specs(99.99, 1.30, 1.34), "usd_price": 3600.0},
    {"material_code": "GAS-N2O-01",
     "name": "Nitrous oxide (N2O), 5N", "family": "process_gas",
     "cas_number": "10024-97-2", "un_number": "UN 1070", "base_unit": "CYL",
     "hazard_class": "2.2 Oxidizing gas",
     "spec_ranges": gas_specs(99.999, 45.0, 60.0), "usd_price": 620.0},
    {"material_code": "GAS-NF3-01",
     "name": "Nitrogen trifluoride (NF3), 5N", "family": "process_gas",
     "cas_number": "7783-54-2", "un_number": "UN 2451", "base_unit": "CYL",
     "hazard_class": "2.2 Oxidizing gas",
     "spec_ranges": gas_specs(99.999, 90.0, 120.0), "usd_price": 2900.0},
    {"material_code": "GAS-H2-01",
     "name": "Hydrogen (H2), UHP 6N", "family": "process_gas",
     "cas_number": "1333-74-0", "un_number": "UN 1049", "base_unit": "CYL",
     "hazard_class": "2.1 Flammable gas",
     "spec_ranges": gas_specs(99.9999, 120.0, 160.0), "usd_price": 340.0},
    {"material_code": "GAS-HE-01",
     "name": "Helium (He), UHP 6N", "family": "process_gas",
     "cas_number": "7440-59-7", "un_number": "UN 1046", "base_unit": "CYL",
     "hazard_class": "2.2 Non-flammable gas",
     "spec_ranges": gas_specs(99.9999, 120.0, 160.0), "usd_price": 780.0},
    {"material_code": "WAF-300E-01",
     "name": "Silicon wafer, 300 mm epitaxial, p/p- <100>", "family": "wafer",
     "cas_number": None, "un_number": None, "base_unit": "WAFER",
     "hazard_class": None,
     "spec_ranges": _wafer_specs(300, 755, 795, "<100>", "B", 1.0, 20.0, 1.5, 25, 35, 20),
     "usd_price": 260.0},
    {"material_code": "WAF-200P-01",
     "name": "Silicon wafer, 200 mm prime, p-type <100>", "family": "wafer",
     "cas_number": None, "un_number": None, "base_unit": "WAFER",
     "hazard_class": None,
     "spec_ranges": _wafer_specs(200, 700, 750, "<100>", "B", 1.0, 50.0, 3.0, 35, 50, 50),
     "usd_price": 62.0},
]
POOL_PRICE = {m["material_code"]: m["usd_price"] for m in MATERIAL_POOL}


# ------------------------------------------------------------------ state I/O

def _read(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _write(name, obj):
    (DATA_DIR / name).write_text(
        json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def _max_suffix(values):
    mx = 0
    for v in values:
        m = re.search(r"(\d+)$", str(v or ""))
        if m:
            mx = max(mx, int(m.group(1)))
    return mx


def _next_doc_id(manifest):
    return _max_suffix(it["document_id"] for it in manifest) + 1


def _manifest_item(doc_id, sub, dtype, mime, path, po=None, mat=None, lot=None):
    st = Path(path).stat()
    return {
        "document_id": f"DOC-{doc_id:04d}",
        "type": dtype, "related_po": po, "related_material": mat,
        "related_lot": lot, "filename": Path(path).name,
        "path": f"files/{sub}/{Path(path).name}", "mime_type": mime,
        "size_bytes": st.st_size, "sha256": sha256_of(path),
        "last_modified": datetime.fromtimestamp(
            st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds"),
    }


PDF_MIME = "application/pdf"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# ------------------------------------------------------------------ order drift ops

def _op_rename_quantity(o, rng):
    new = rng.choice(["qty", "order_qty"])
    for ln in o["lines"]:
        if "quantity" in ln:
            ln[new] = ln.pop("quantity")
    return f"rename quantity → {new}"


def _op_rename_unit_price(o, rng):
    new = rng.choice(["price_per_unit", "unit_cost"])
    for ln in o["lines"]:
        if "unit_price" in ln:
            ln[new] = ln.pop("unit_price")
    return f"rename unit_price → {new}"


def _op_rename_delivery_date(o, rng):
    new = rng.choice(["req_del_date", "delivery_dt"])
    for ln in o["lines"]:
        if "delivery_date" in ln:
            ln[new] = ln.pop("delivery_date")
    return f"rename delivery_date → {new}"


_STATUS_VARIANTS = {"confirmed": ["CONFIRMED", "Confirmed", "conf"],
                    "open": ["OPEN", "Open"], "closed": ["CLOSED", "Closed"]}


def _op_status_case(o, rng):
    cur = o.get("status")
    if cur not in _STATUS_VARIANTS:
        return None
    o["status"] = rng.choice(_STATUS_VARIANTS[cur])
    return f"enum_case status {cur} → {o['status']}"


def _op_date_format(o, rng):
    try:
        dt = date.fromisoformat(o["order_date"])
    except (KeyError, ValueError):
        return None
    fmt = rng.choice(["%m/%d/%Y", "%d-%b-%Y"])
    o["order_date"] = dt.strftime(fmt)
    return f"date_format order_date → {o['order_date']}"


def _op_total_as_string(o, rng):
    if not isinstance(o.get("total_amount"), (int, float)):
        return None
    o["total_amount"] = f"{o['total_amount']:,.2f} {o.get('currency', '')}".strip()
    return "number_as_string total_amount"


ORDER_DRIFT_OPS = [_op_rename_quantity, _op_rename_unit_price,
                   _op_rename_delivery_date, _op_status_case,
                   _op_date_format, _op_total_as_string]


def _apply_order_drift(observed, rng):
    applied = []
    for op in rng.sample(ORDER_DRIFT_OPS, k=rng.randint(1, 2)):
        desc = op(observed, rng)
        if desc:
            applied.append(desc)
    return applied


# ------------------------------------------------------------------ OC PDF template v2 (~50% different)

_ST = getSampleStyleSheet()
_SMALL = ParagraphStyle("v2small", parent=_ST["Normal"], fontSize=7.5,
                        textColor=colors.HexColor("#444f58"))
_CELL = ParagraphStyle("v2cell", parent=_ST["Normal"], fontSize=7.5)
_BANNER = ParagraphStyle("v2banner", parent=_ST["Heading1"], fontSize=16,
                         textColor=colors.white, backColor=colors.HexColor("#37474f"),
                         borderPadding=(6, 6, 6), spaceAfter=2)
_RIGHT = ParagraphStyle("v2right", parent=_ST["Normal"], fontSize=8, alignment=2)

HS_CODE = {"precursor": "2931.90", "process_gas": "2811.19", "wafer": "3818.00"}


def write_oc_pdf_v2(order, materials_by_code, path):
    """Template v2 — 'Sales Order Acknowledgement'. Same underlying order data,
    heavily different layout & labels. Mappable: Doc No, Customer PO Ref, Doc Date,
    Deliver-To Site, Terms, Qty Ordered, Price/Unit, Amount, Batch Ref, Est. Ship
    Date, Grand Total. Deliberately unmappable: HS Code, Origin, Freight, GST,
    remittance/bank block."""
    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm)
    story = []
    story.append(Paragraph(f"{SUPPLIER}<br/>{SUPPLIER_ADDR}<br/>"
                           "GST Reg. No. 202612345K", _RIGHT))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph("SALES ORDER ACKNOWLEDGEMENT", _BANNER))
    story.append(Spacer(1, 5 * mm))

    meta = [
        ["Doc No.", order["confirmation_number"],
         "Customer PO Ref", order["po_number"]],
        ["Doc Date", order["order_date"], "Sold-To", order["customer"]],
        ["Deliver-To Site", order["ship_to_plant"],
         "Terms", f"{order['incoterms']} / {order['currency']}"],
        ["Handled By", order["buyer"], "Doc Status", order["status"].title()],
    ]
    t = Table(meta, colWidths=[30 * mm, 58 * mm, 32 * mm, 62 * mm])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#37474f")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b0bec5")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))

    rows = [["Item", "Product", "Qty\nOrdered", "UoM", "Price/Unit",
             "Amount", "Batch Ref", "Est. Ship\nDate", "HS Code", "Origin"]]
    for i, ln in enumerate(order["lines"], 1):
        fam = materials_by_code.get(ln["material_code"], {}).get("family", "precursor")
        rows.append([
            i,
            Paragraph(f"<b>{ln['material_code']}</b><br/>{ln['description']}", _CELL),
            ln["quantity"], ln["unit_of_measure"],
            f"{ln['unit_price']:,.2f}", f"{ln['line_total']:,.2f}",
            ln["lot_no"], ln["delivery_date"], HS_CODE[fam], "SG",
        ])
    t = Table(rows, colWidths=[9 * mm, 42 * mm, 13 * mm, 11 * mm, 18 * mm,
                               20 * mm, 19 * mm, 19 * mm, 15 * mm, 11 * mm],
              repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#37474f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#90a4ae")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f2f5f7")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 4 * mm))

    totals = [["Subtotal", f"{order['currency']} {order['total_amount']:,.2f}"],
              ["Freight", "Prepaid & included"],
              ["GST", "0.00 (zero-rated export)"],
              ["Grand Total", f"{order['currency']} {order['total_amount']:,.2f}"]]
    t = Table(totals, colWidths=[40 * mm, 50 * mm], hAlign="RIGHT")
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#37474f")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
    ]))
    story.append(t)
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        "Remittance: DBS Bank Ltd, Singapore · SWIFT DBSSSGSG · A/C 072-004512-8. "
        "Quote the Doc No. with payment. This acknowledgement supersedes any prior "
        "quotation for the referenced customer PO.", _SMALL))
    doc.build(story)


# ------------------------------------------------------------------ generate: orders

def generate_orders(n=4, drift=False):
    rng = random.Random()
    seed.rng = rng          # building blocks in seed.py use fresh entropy
    materials = _read("materials.json")
    lots = _read("lots.json")
    observed_all = _read("orders.json")
    canonical_all = _read("canonical_orders.json")
    manifest = _read("manifest.json")

    mats_by_code = {m["material_code"]: m for m in materials}
    lots_by_mat = {}
    for l in lots:
        lots_by_mat.setdefault(l["material_code"], []).append(l)
    orderable = [c for c in mats_by_code if c in lots_by_mat]

    next_num = _max_suffix(o.get("confirmation_number") for o in canonical_all) + 1
    doc_id = _next_doc_id(manifest)
    plant_ccy = {"SG-Singapore": ["USD", "SGD"], "NL-Almere": ["EUR"],
                 "US-Phoenix": ["USD"]}
    results = []
    for _ in range(n):
        num = f"2026-{next_num:06d}"
        next_num += rng.randint(2, 9)
        plant = rng.choice(PLANTS)
        currency = rng.choice(plant_ccy[plant])
        d = date(2026, 3, 1) + timedelta(days=rng.randint(0, 120))
        codes = rng.sample(orderable, min(rng.choice([1, 2, 2, 3, 3, 4]),
                                          len(orderable)))
        lines, total = [], 0.0
        for j, code in enumerate(codes):
            m = mats_by_code[code]
            qty = rng.randint(*QTY_RANGE[m["family"]])
            usd = seed.USD_PRICE.get(code) or POOL_PRICE.get(code) \
                or FAMILY_PRICE[m["family"]]
            price = round(usd * FX[currency] * rng.uniform(0.97, 1.04), 2)
            lt = round(qty * price, 2)
            total += lt
            lines.append({
                "line_no": (j + 1) * 10, "material_code": code,
                "description": m.get("name") or m.get("material_name") or code,
                "quantity": qty, "unit_of_measure": m.get("base_unit") or m.get("uom"),
                "unit_price": price, "line_total": lt,
                "delivery_date": (d + timedelta(days=rng.randint(20, 60))).isoformat(),
                "lot_no": rng.choice(lots_by_mat[code])["lot_no"],
            })
        canonical = {
            "po_number": f"PO-{num}", "confirmation_number": f"OC-{num}",
            "customer": CUSTOMER, "ship_to_plant": plant,
            "order_date": d.isoformat(), "currency": currency,
            "incoterms": rng.choice(INCOTERMS), "status": rng.choice(STATUSES),
            "buyer": rng.choice(BUYERS), "total_amount": round(total, 2),
            "lines": lines,
        }
        observed = copy.deepcopy(canonical)
        drifts = _apply_order_drift(observed, rng) if drift else []

        pdf_path = STORAGE_DIR / "orders" / f"{canonical['confirmation_number']}.pdf"
        if drift:
            write_oc_pdf_v2(canonical, mats_by_code, pdf_path)
        else:
            write_oc_pdf(canonical, pdf_path)

        canonical_all.append(canonical)
        observed_all.append(observed)
        manifest.append(_manifest_item(doc_id, "orders", "order_confirmation",
                                       PDF_MIME, pdf_path,
                                       po=canonical["po_number"]))
        doc_id += 1
        results.append({"po_number": canonical["po_number"],
                        "confirmation_number": canonical["confirmation_number"],
                        "template": "v2 (new layout)" if drift else "v1 (classic)",
                        "drifts": drifts})

    _write("orders.json", observed_all)
    _write("canonical_orders.json", canonical_all)
    _write("manifest.json", manifest)
    _append_events([{
        "entity_type": "order", "entity_id": r["po_number"],
        "change_type": "order_created", "fields_changed": ["*"],
        "note": f"new order confirmation {r['confirmation_number']} ({r['template']})",
    } for r in results])
    return results


# ------------------------------------------------------------------ generate: materials

_MATERIAL_KEY_RENAMES = [("cas_number", "cas_no"), ("base_unit", "uom"),
                         ("hazard_class", "dg_class"), ("name", "material_name")]

_XLSX_HEADER_DRIFT = {
    "precursor": {"Fe (ppb)": "Iron", "Moisture (ppm)": "H2O (ppm)"},
    "process_gas": {"O2 (ppb)": "Oxygen", "H2O (ppb)": "Moisture (ppb)"},
    "wafer": {"TTV (µm)": "Total Thickness Variation",
              "Particle Count (>0.12 µm)": "Particles"},
}


def _pick_new_materials(existing_codes, n, rng):
    fresh = [m for m in MATERIAL_POOL if m["material_code"] not in existing_codes]
    rng.shuffle(fresh)
    picked = [copy.deepcopy(m) for m in fresh[:n]]
    while len(picked) < n:                      # pool exhausted -> -02/-03 variants
        base = copy.deepcopy(rng.choice(MATERIAL_POOL))
        for v in range(2, 100):
            code = re.sub(r"-\d+$", f"-{v:02d}", base["material_code"])
            if code not in existing_codes and \
               all(p["material_code"] != code for p in picked):
                base["material_code"] = code
                base["name"] += f" (batch line {v})"
                picked.append(base)
                break
    return picked


def generate_materials(n=2, drift=False):
    rng = random.Random()
    seed.rng = rng
    materials = _read("materials.json")
    lots = _read("lots.json")
    manifest = _read("manifest.json")
    existing_codes = {m["material_code"] for m in materials}
    existing_lot_nos = {l["lot_no"] for l in lots}
    doc_id = _next_doc_id(manifest)

    results = []
    for mat in _pick_new_materials(existing_codes, n, rng):
        mat.pop("usd_price", None)                          # strip helper key
        code = mat["material_code"]
        existing_codes.add(code)

        # 1 lot + parameters + qc
        prefix = code.split("-")[1]
        while True:
            lot_no = f"{prefix}-{rng.randint(4000, 9999)}"
            if lot_no not in existing_lot_nos:
                existing_lot_nos.add(lot_no)
                break
        mfg = date(2026, 1, 5) + timedelta(days=rng.randint(0, 140))
        life = 365 if mat["family"] == "precursor" else 730
        params = {k: seed.gen_value(sp) for k, sp in mat["spec_ranges"].items()}
        lot = {"lot_no": lot_no, "material_code": code,
               "manufacture_date": mfg.isoformat(),
               "expiry_date": (mfg + timedelta(days=life)).isoformat(),
               "qc_status": lot_qc_status(mat, params), "parameters": params,
               "qc_signatory": rng.choice(SIGNATORIES)}

        # files: datasheet + text CoA + quality XLSX
        ds_path = STORAGE_DIR / "datasheets" / f"DS-{code}.pdf"
        write_datasheet_pdf(mat, ds_path)
        coa_path = STORAGE_DIR / "coa" / f"COA-{lot_no}.pdf"
        write_text_coa_pdf(mat, lot, coa_path)
        qual_path = STORAGE_DIR / "quality" / f"QUAL-{code}.xlsx"
        overrides = _XLSX_HEADER_DRIFT[mat["family"]] if drift else None
        xlsx_wide_params_rows(qual_path, mat, [lot],
                              title=f"Quality Parameter Sheet — {code}",
                              label_overrides=overrides)

        # JSON drift: rename 1-2 top-level keys on the observed material record
        drifts = []
        observed_mat = dict(mat)
        if drift:
            for old, new in rng.sample(_MATERIAL_KEY_RENAMES, k=rng.randint(1, 2)):
                if old in observed_mat:
                    observed_mat[new] = observed_mat.pop(old)
                    drifts.append(f"rename {old} → {new}")
            drifts.append("xlsx header drift: " +
                          ", ".join(f"{a} → {b}" for a, b in overrides.items()))

        materials.append(observed_mat)
        lots.append(lot)
        for sub, dtype, mime, p, lot_ref in [
                ("datasheets", "datasheet", PDF_MIME, ds_path, None),
                ("coa", "coa", PDF_MIME, coa_path, lot_no),
                ("quality", "quality_sheet", XLSX_MIME, qual_path, None)]:
            manifest.append(_manifest_item(doc_id, sub, dtype, mime, p,
                                           mat=code, lot=lot_ref))
            doc_id += 1
        results.append({"material_code": code, "lot_no": lot_no,
                        "qc_status": lot["qc_status"], "drifts": drifts})

    _write("materials.json", materials)
    _write("lots.json", lots)
    _write("manifest.json", manifest)
    _append_events([{
        "entity_type": "material", "entity_id": r["material_code"],
        "change_type": "material_created", "fields_changed": ["*"],
        "note": f"new material with lot {r['lot_no']} (QC {r['qc_status']})",
    } for r in results])
    return results


# ------------------------------------------------------------------ restart sandbox

def reset_to_baseline():
    """Restore the initial seeded state exactly. Deletes files not in the baseline
    manifest, copies pristine baseline files back (undoing silent document
    re-issues), restores all data JSON and clears the change feed. Works the same
    locally and hosted — everything lives inside the project folder."""
    import shutil
    snap = _read("baseline_snapshot.json")
    baseline_paths = {it["path"] for it in snap["manifest"]}
    removed = 0
    for sub in ["orders", "coa", "quality", "datasheets"]:
        folder = STORAGE_DIR / sub
        if not folder.exists():
            continue
        for p in folder.glob("*"):
            if f"files/{sub}/{p.name}" not in baseline_paths:
                p.unlink()
                removed += 1
    restored = 0
    warning = None
    bl = DATA_DIR / "baseline_files"
    if bl.exists():
        for sub in ["orders", "coa", "quality", "datasheets"]:
            for p in (bl / sub).glob("*"):
                shutil.copy2(p, STORAGE_DIR / sub / p.name)
                restored += 1
    else:
        # pristine store missing (seed.py not re-run since it was introduced):
        # silently re-issued documents cannot be reverted — detect and report them
        import hashlib
        changed = []
        for it in snap["manifest"]:
            f = STORAGE_DIR / it["path"].replace("files/", "", 1)
            if f.exists():
                h = hashlib.sha256(f.read_bytes()).hexdigest()
                if h != it["sha256"]:
                    changed.append(it["filename"])
        warning = (f"data/baseline_files is missing, so {len(changed)} re-issued "
                   f"document(s) could NOT be reverted"
                   + (f" ({', '.join(changed[:5])}{'…' if len(changed) > 5 else ''})"
                      if changed else "")
                   + ". Run 'python seed.py' once to rebuild the full baseline.")
    _write("materials.json", snap["materials"])
    _write("lots.json", snap["lots"])
    _write("orders.json", snap["orders"])
    _write("canonical_orders.json", snap["canonical_orders"])
    _write("manifest.json", snap["manifest"])
    _write("change_log.json", [])
    return {"files_removed": removed, "files_restored": restored,
            "warning": warning,
            "orders": len(snap["orders"]), "materials": len(snap["materials"]),
            "documents": len(snap["manifest"])}


# ------------------------------------------------------------------ change feed / simulate activity

def _append_events(events):
    p = DATA_DIR / "change_log.json"
    log = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    seq = (log[-1]["seq"] + 1) if log else 1
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for e in events:
        e["seq"], e["timestamp"] = seq, now
        seq += 1
        log.append(e)
    _write("change_log.json", log)


def _refresh_manifest_entry(manifest, filename):
    for it in manifest:
        if it["filename"] == filename:
            p = STORAGE_DIR / it["path"].replace("files/", "", 1)
            st = p.stat()
            it["size_bytes"] = st.st_size
            it["sha256"] = sha256_of(p)
            it["last_modified"] = datetime.fromtimestamp(
                st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds")
            return it
    return None


_STATUS_NEXT = {"open": "confirmed", "confirmed": "closed"}
_REISSUE_FIELDS = ["sha256", "size_bytes", "last_modified"]


def _match_obs(observed_all, po):
    for o in observed_all:
        if o.get("po_number") == po:
            return o
    return None


def simulate_activity(drift=False):
    """One click = one 'day' of supplier activity: 2-3 order status transitions,
    1-2 order amendments with a SILENT PDF re-issue (same filename and URL, new
    sha256/last_modified in the manifest), sometimes a lot recall with corrected
    CoA, sometimes a brand-new order. Every mutation is appended to the change
    feed served at /api/v1/changes and /changes."""
    rng = random.Random()
    events = []

    # occasionally a brand-new order arrives (generate_orders persists itself
    # and logs its own order_created event to the change feed)
    if rng.random() < 0.4:
        generate_orders(1, drift)

    seed.rng = rng
    observed_all = _read("orders.json")
    canonical_all = _read("canonical_orders.json")
    lots = _read("lots.json")
    materials = _read("materials.json")
    manifest = _read("manifest.json")
    mats_by_code = {m["material_code"]: m for m in materials}

    # 1) status transitions
    cands = [o for o in canonical_all if o["status"] in _STATUS_NEXT]
    for o in rng.sample(cands, min(rng.randint(2, 3), len(cands))):
        old, new = o["status"], _STATUS_NEXT[o["status"]]
        o["status"] = new
        obs = _match_obs(observed_all, o["po_number"])
        if obs is not None:
            cur = obs.get("status")
            if cur == old:
                obs["status"] = new
            elif isinstance(cur, str) and cur.lower().startswith(old[:4]):
                obs["status"] = new.upper() if cur.isupper() else new.title()
        events.append({"entity_type": "order", "entity_id": o["po_number"],
                       "change_type": "status_transition",
                       "fields_changed": ["status"], "note": f"{old} -> {new}"})

    # 2) order amendments with silent PDF re-issue
    def _canonical_shape(obs):
        return (obs is not None
                and isinstance(obs.get("total_amount"), (int, float))
                and all("quantity" in ln and "unit_price" in ln
                        and "delivery_date" in ln for ln in obs.get("lines", [])))

    amendable = [o for o in canonical_all
                 if _canonical_shape(_match_obs(observed_all, o["po_number"]))]
    for o in rng.sample(amendable, min(rng.randint(1, 2), len(amendable))):
        obs = _match_obs(observed_all, o["po_number"])
        li = rng.randrange(len(o["lines"]))
        ln_c, ln_o = o["lines"][li], obs["lines"][li]
        if rng.random() < 0.5:
            new_qty = max(1, round(ln_c["quantity"] * rng.uniform(0.7, 1.4)))
            note = (f"line {ln_c['line_no']}: quantity "
                    f"{ln_c['quantity']} -> {new_qty}")
            fields = ["quantity", "line_total", "total_amount"]
            ln_c["quantity"] = ln_o["quantity"] = new_qty
            lt = round(new_qty * ln_c["unit_price"], 2)
            ln_c["line_total"] = ln_o["line_total"] = lt
            total = round(sum(l["line_total"] for l in o["lines"]), 2)
            o["total_amount"] = obs["total_amount"] = total
        else:
            d0 = date.fromisoformat(ln_c["delivery_date"])
            nd = (d0 + timedelta(days=rng.randint(7, 21))).isoformat()
            note = (f"line {ln_c['line_no']}: delivery_date "
                    f"{ln_c['delivery_date']} -> {nd}")
            fields = ["delivery_date"]
            ln_c["delivery_date"] = ln_o["delivery_date"] = nd
        pdf = STORAGE_DIR / "orders" / f"{o['confirmation_number']}.pdf"
        write_oc_pdf(o, pdf)        # same filename + URL, new content
        _refresh_manifest_entry(manifest, pdf.name)
        events.append({"entity_type": "order", "entity_id": o["po_number"],
                       "change_type": "order_amended",
                       "fields_changed": fields, "note": note})
        events.append({"entity_type": "document", "entity_id": pdf.name,
                       "change_type": "document_reissued",
                       "fields_changed": list(_REISSUE_FIELDS),
                       "note": "silent re-issue at the same URL"})

    # 3) occasional lot recall with corrected CoA
    if rng.random() < 0.35:
        passing = [l for l in lots if l["qc_status"] == "pass"
                   and l["material_code"] in mats_by_code]
        if passing:
            lot = rng.choice(passing)
            m = mats_by_code[lot["material_code"]]
            spec = m.get("spec_ranges", {})
            numeric = [k for k, sp in spec.items()
                       if sp.get("max") is not None and not sp.get("allowed")]
            if numeric:
                k = rng.choice(numeric)
                old_v = lot["parameters"].get(k)
                new_v = round(spec[k]["max"] * rng.uniform(1.3, 2.0), 2)
                lot["parameters"][k] = new_v
                lot["qc_status"] = "fail"
                events.append({"entity_type": "lot", "entity_id": lot["lot_no"],
                               "change_type": "lot_recalled",
                               "fields_changed": ["qc_status", f"parameters.{k}"],
                               "note": f"{k}: {old_v} -> {new_v} (out of spec); "
                                       f"qc_status pass -> fail"})
                coa = STORAGE_DIR / "coa" / f"COA-{lot['lot_no']}.pdf"
                if coa.exists():
                    m2 = dict(m)
                    m2["name"] = (m.get("name") or m.get("material_name")
                                  or m["material_code"])
                    write_text_coa_pdf(m2, lot, coa)
                    _refresh_manifest_entry(manifest, coa.name)
                    events.append({"entity_type": "document",
                                   "entity_id": coa.name,
                                   "change_type": "document_reissued",
                                   "fields_changed": list(_REISSUE_FIELDS),
                                   "note": "corrected CoA re-issued at the "
                                           "same URL"})

    _write("orders.json", observed_all)
    _write("canonical_orders.json", canonical_all)
    _write("lots.json", lots)
    _write("manifest.json", manifest)
    _append_events(events)
    return events
