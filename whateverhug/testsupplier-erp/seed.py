"""seed.py — deterministic generator for the TestSupplier source ERP.

Regenerates, with a fixed random seed:
  ./data/            materials.json, lots.json, orders.json (observed = drift applied),
                     canonical_orders.json, manifest.json
  ./storage/orders/      16 order-confirmation PDFs
  ./storage/coa/         6 scanned (image-only) + 4 text CoA PDFs
  ./storage/quality/     5 XLSX parameter sheets (different layouts)
  ./storage/datasheets/  1 datasheet PDF per material
  ./ground_truth_remap_key.json   (validation/grading reference — never feed to the remapper)

Run:  python seed.py
"""
import hashlib
import json
import os
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

SEED = 42
rng = random.Random(SEED)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
STORAGE_DIR = Path(os.environ.get("STORAGE_DIR", str(BASE_DIR / "storage")))

SUPPLIER = "TestSupplier-Advanced-Materials Pte Ltd"
SUPPLIER_ADDR = "12 Tuas View Circuit, Singapore 637575"
CUSTOMER = "ASM"
PLANTS = ["SG-Singapore", "NL-Almere", "US-Phoenix"]
INCOTERMS = ["FCA", "DAP", "CIP"]
STATUSES = ["open", "confirmed", "closed"]
BUYERS = ["Mei Lin Tan", "Jeroen van der Berg", "Carlos Mendez",
          "Sarah Whitfield", "Priya Nair"]
SIGNATORIES = ["Dr. Wei Zhang, QC Manager", "S. Ramanathan, QA Lead",
               "K. Osman, Quality Engineer"]

# ------------------------------------------------------------------ labels

LABELS = {
    "assay_gc_pct": "Assay GC (%)",
    "impurity_fe_ppb": "Fe (ppb)", "impurity_cr_ppb": "Cr (ppb)",
    "impurity_ni_ppb": "Ni (ppb)", "impurity_cu_ppb": "Cu (ppb)",
    "impurity_na_ppb": "Na (ppb)", "impurity_k_ppb": "K (ppb)",
    "impurity_zn_ppb": "Zn (ppb)", "impurity_ca_ppb": "Ca (ppb)",
    "impurity_mg_ppb": "Mg (ppb)",
    "chloride_ppm": "Chloride (ppm)", "moisture_ppm": "Moisture (ppm)",
    "particles_per_ml_gt0p3um": "Particles/mL (>0.3 µm)",
    "density_g_ml_20c": "Density (g/mL @20 °C)",
    "purity_pct": "Purity (%)",
    "o2_ppb": "O2 (ppb)", "h2o_ppb": "H2O (ppb)", "co2_ppb": "CO2 (ppb)",
    "n2_ppb": "N2 (ppb)", "thc_ppb": "THC (ppb)",
    "cylinder_pressure_bar": "Cylinder Pressure (bar)",
    "diameter_mm": "Diameter (mm)", "thickness_um": "Thickness (µm)",
    "orientation": "Orientation", "resistivity_ohm_cm": "Resistivity (ohm·cm)",
    "dopant": "Dopant", "ttv_um": "TTV (µm)", "bow_um": "Bow (µm)",
    "warp_um": "Warp (µm)", "particle_count_gt0p12um": "Particle Count (>0.12 µm)",
    "edge_exclusion_mm": "Edge Exclusion (mm)",
}

ROUND_BY_UNIT = {"ppb": 0, "ppm": 2, "%": 4, "g/mL": 3, "bar": 1, "mm": 2,
                 "µm": 1, "ohm·cm": 2, "count/mL": 0, "count": 0}


def S(unit=None, mn=None, mx=None, allowed=None):
    return {"unit": unit, "min": mn, "max": mx, "allowed": allowed}


PRECURSOR_IMPURITIES = {
    "impurity_fe_ppb": 20, "impurity_cr_ppb": 10, "impurity_ni_ppb": 10,
    "impurity_cu_ppb": 10, "impurity_na_ppb": 30, "impurity_k_ppb": 30,
    "impurity_zn_ppb": 20, "impurity_ca_ppb": 30, "impurity_mg_ppb": 20,
}


def precursor_specs(assay_min, dens_lo, dens_hi):
    sp = {"assay_gc_pct": S("%", assay_min, 100.0)}
    for k, mx in PRECURSOR_IMPURITIES.items():
        sp[k] = S("ppb", None, mx)
    sp.update({
        "chloride_ppm": S("ppm", None, 1.0),
        "moisture_ppm": S("ppm", None, 5.0),
        "particles_per_ml_gt0p3um": S("count/mL", None, 25),
        "density_g_ml_20c": S("g/mL", dens_lo, dens_hi),
    })
    return sp


def gas_specs(purity_min, press_lo, press_hi, include_n2=True):
    sp = {
        "purity_pct": S("%", purity_min, 100.0),
        "o2_ppb": S("ppb", None, 200), "h2o_ppb": S("ppb", None, 200),
        "co2_ppb": S("ppb", None, 100), "thc_ppb": S("ppb", None, 100),
        "cylinder_pressure_bar": S("bar", press_lo, press_hi),
    }
    if include_n2:
        sp["n2_ppb"] = S("ppb", None, 400)
    return sp


MATERIALS = [
    {"material_code": "PREC-TMA-01", "name": "Trimethylaluminum (TMA), semiconductor grade",
     "family": "precursor", "cas_number": "75-24-1", "un_number": "UN 3394",
     "base_unit": "L", "hazard_class": "4.2 Pyrophoric liquid",
     "spec_ranges": precursor_specs(99.995, 0.748, 0.756)},
    {"material_code": "PREC-TEMAH-01", "name": "TEMAHf — Tetrakis(ethylmethylamino)hafnium",
     "family": "precursor", "cas_number": "352535-01-4", "un_number": "UN 3399",
     "base_unit": "L", "hazard_class": "4.3 Water-reactive",
     "spec_ranges": precursor_specs(99.99, 1.25, 1.30)},
    {"material_code": "PREC-3DMAS-01", "name": "Tris(dimethylamino)silane (3DMAS)",
     "family": "precursor", "cas_number": "15112-89-7", "un_number": "UN 1993",
     "base_unit": "L", "hazard_class": "3 Flammable liquid",
     "spec_ranges": precursor_specs(99.99, 0.82, 0.86)},
    {"material_code": "PREC-BDEAS-01", "name": "Bis(diethylamino)silane (BDEAS)",
     "family": "precursor", "cas_number": "27804-64-4", "un_number": "UN 1993",
     "base_unit": "L", "hazard_class": "3 Flammable liquid",
     "spec_ranges": precursor_specs(99.99, 0.81, 0.84)},
    {"material_code": "GAS-SIH4-01", "name": "Silane (SiH4), 6N electronic grade",
     "family": "process_gas", "cas_number": "7803-62-5", "un_number": "UN 2203",
     "base_unit": "CYL", "hazard_class": "2.1 Pyrophoric gas",
     "spec_ranges": gas_specs(99.9999, 100.0, 140.0)},
    {"material_code": "GAS-NH3-01", "name": "Ammonia (NH3), 6N electronic grade",
     "family": "process_gas", "cas_number": "7664-41-7", "un_number": "UN 1005",
     "base_unit": "CYL", "hazard_class": "2.3 Toxic gas",
     "spec_ranges": gas_specs(99.9999, 7.0, 10.0)},
    {"material_code": "GAS-DCS-01", "name": "Dichlorosilane (SiH2Cl2), 4N5",
     "family": "process_gas", "cas_number": "4109-96-0", "un_number": "UN 2189",
     "base_unit": "CYL", "hazard_class": "2.3 Toxic gas",
     "spec_ranges": gas_specs(99.995, 1.0, 3.0)},
    {"material_code": "GAS-WF6-01", "name": "Tungsten hexafluoride (WF6), 5N",
     "family": "process_gas", "cas_number": "7783-82-6", "un_number": "UN 2196",
     "base_unit": "CYL", "hazard_class": "2.3 Toxic, corrosive gas",
     "spec_ranges": gas_specs(99.999, 0.8, 1.5)},
    {"material_code": "GAS-AR-01", "name": "Argon (Ar), UHP 6N",
     "family": "process_gas", "cas_number": "7440-37-1", "un_number": "UN 1006",
     "base_unit": "CYL", "hazard_class": "2.2 Non-flammable gas",
     "spec_ranges": gas_specs(99.9999, 120.0, 160.0)},
    {"material_code": "GAS-N2-01", "name": "Nitrogen (N2), UHP 6N",
     "family": "process_gas", "cas_number": "7727-37-9", "un_number": "UN 1066",
     "base_unit": "CYL", "hazard_class": "2.2 Non-flammable gas",
     "spec_ranges": gas_specs(99.9999, 120.0, 160.0, include_n2=False)},
    {"material_code": "WAF-300P-01", "name": "Silicon wafer, 300 mm prime, p-type <100>",
     "family": "wafer", "cas_number": None, "un_number": None,
     "base_unit": "WAFER", "hazard_class": None,
     "spec_ranges": {
         "diameter_mm": S("mm", 299.8, 300.2),
         "thickness_um": S("µm", 755.0, 795.0),
         "orientation": S(None, allowed=["<100>"]),
         "resistivity_ohm_cm": S("ohm·cm", 1.0, 50.0),
         "dopant": S(None, allowed=["B"]),
         "ttv_um": S("µm", None, 2.0),
         "bow_um": S("µm", None, 30.0),
         "warp_um": S("µm", None, 40.0),
         "particle_count_gt0p12um": S("count", None, 30),
         "edge_exclusion_mm": S("mm", 2.0, 3.0),
     }},
    {"material_code": "WAF-200T-01", "name": "Silicon wafer, 200 mm test, n-type <111>",
     "family": "wafer", "cas_number": None, "un_number": None,
     "base_unit": "WAFER", "hazard_class": None,
     "spec_ranges": {
         "diameter_mm": S("mm", 199.8, 200.2),
         "thickness_um": S("µm", 700.0, 750.0),
         "orientation": S(None, allowed=["<111>"]),
         "resistivity_ohm_cm": S("ohm·cm", 0.005, 100.0),
         "dopant": S(None, allowed=["P"]),
         "ttv_um": S("µm", None, 5.0),
         "bow_um": S("µm", None, 40.0),
         "warp_um": S("µm", None, 60.0),
         "particle_count_gt0p12um": S("count", None, 100),
         "edge_exclusion_mm": S("mm", 2.0, 3.0),
     }},
]

MAT = {m["material_code"]: m for m in MATERIALS}

# unit price in USD per base unit
USD_PRICE = {"PREC-TMA-01": 2450.0, "PREC-TEMAH-01": 9200.0,
             "PREC-3DMAS-01": 3100.0, "PREC-BDEAS-01": 2800.0,
             "GAS-SIH4-01": 2400.0, "GAS-NH3-01": 950.0, "GAS-DCS-01": 1750.0,
             "GAS-WF6-01": 4200.0, "GAS-AR-01": 320.0, "GAS-N2-01": 280.0,
             "WAF-300P-01": 165.0, "WAF-200T-01": 38.0}
FX = {"USD": 1.0, "EUR": 0.92, "SGD": 1.35}
QTY_RANGE = {"precursor": (2, 10), "process_gas": (1, 6), "wafer": (25, 100)}
LOT_PREFIX = {"PREC-TMA-01": "TMA", "PREC-TEMAH-01": "TEMAH",
              "PREC-3DMAS-01": "DMAS", "PREC-BDEAS-01": "BDEAS",
              "GAS-SIH4-01": "SIH4", "GAS-NH3-01": "NH3", "GAS-DCS-01": "DCS",
              "GAS-WF6-01": "WF6", "GAS-AR-01": "AR", "GAS-N2-01": "N2",
              "WAF-300P-01": "W300", "WAF-200T-01": "W200"}
LOTS_PER_MATERIAL = {"PREC-TMA-01": 3, "PREC-TEMAH-01": 2, "PREC-3DMAS-01": 1,
                     "PREC-BDEAS-01": 2, "GAS-SIH4-01": 2, "GAS-NH3-01": 2,
                     "GAS-DCS-01": 1, "GAS-WF6-01": 1, "GAS-AR-01": 1,
                     "GAS-N2-01": 1, "WAF-300P-01": 2, "WAF-200T-01": 1}


# ------------------------------------------------------------------ generation helpers

def _round(value, unit):
    nd = ROUND_BY_UNIT.get(unit or "", 2)
    v = round(value, nd)
    return int(v) if nd == 0 else v


def gen_value(spec):
    if spec.get("allowed"):
        return rng.choice(spec["allowed"])
    lo, hi = spec.get("min"), spec.get("max")
    if lo is not None and hi is not None:
        v = rng.uniform(lo + 0.15 * (hi - lo), hi - 0.15 * (hi - lo))
    elif hi is not None:
        v = rng.uniform(0.05 * hi, 0.70 * hi)
    else:
        v = rng.uniform(0, 1)
    return _round(v, spec.get("unit"))


def in_spec(spec, value):
    if spec.get("allowed") is not None:
        return value in spec["allowed"]
    if isinstance(value, str):
        return True
    if spec.get("min") is not None and value < spec["min"]:
        return False
    if spec.get("max") is not None and value > spec["max"]:
        return False
    return True


def lot_qc_status(material, params):
    sp = material["spec_ranges"]
    ok = all(in_spec(sp[k], v) for k, v in params.items() if k in sp)
    return "pass" if ok else "fail"


# ------------------------------------------------------------------ lots

def build_lots():
    lots = []
    n = 4400
    for m in MATERIALS:
        code = m["material_code"]
        for _ in range(LOTS_PER_MATERIAL[code]):
            n += rng.randint(3, 97)
            lot_no = f"{LOT_PREFIX[code]}-{n}"
            mfg = date(2026, 1, 5) + timedelta(days=rng.randint(0, 140))
            life = 365 if m["family"] == "precursor" else 730
            params = {k: gen_value(sp) for k, sp in m["spec_ranges"].items()}
            lots.append({
                "lot_no": lot_no,
                "material_code": code,
                "manufacture_date": mfg.isoformat(),
                "expiry_date": (mfg + timedelta(days=life)).isoformat(),
                "qc_status": None,  # set below
                "parameters": params,
                "qc_signatory": rng.choice(SIGNATORIES),
            })
    # 2 genuine out-of-spec lots
    tma_lots = [l for l in lots if l["material_code"] == "PREC-TMA-01"]
    tma_lots[2]["parameters"]["moisture_ppm"] = 8.24            # max 5.0 -> fail
    sih4_lots = [l for l in lots if l["material_code"] == "GAS-SIH4-01"]
    sih4_lots[1]["parameters"]["o2_ppb"] = 355                  # max 200 -> fail
    for l in lots:
        l["qc_status"] = lot_qc_status(MAT[l["material_code"]], l["parameters"])
    return lots


# ------------------------------------------------------------------ orders

def build_orders(lots):
    lots_by_mat = {}
    for l in lots:
        lots_by_mat.setdefault(l["material_code"], []).append(l)

    orders = []
    po_n = 100 + rng.randint(5, 20)
    d = date(2026, 3, 2)
    plant_ccy = {"SG-Singapore": ["USD", "SGD"], "NL-Almere": ["EUR"],
                 "US-Phoenix": ["USD"]}
    codes = [m["material_code"] for m in MATERIALS]
    for i in range(16):
        po_n += rng.randint(2, 14)
        d = d + timedelta(days=rng.randint(4, 9))
        num = f"2026-{po_n:06d}"
        plant = PLANTS[i % 3]
        currency = rng.choice(plant_ccy[plant])
        n_lines = rng.choice([1, 2, 2, 3, 3, 4])
        mats = rng.sample(codes, n_lines)
        # order 15 (index 14) must contain a precursor 'L' line for UoM drift
        if i == 14 and not any(c.startswith("PREC") for c in mats):
            mats[0] = "PREC-TMA-01"
        lines, total = [], 0.0
        for j, code in enumerate(mats):
            m = MAT[code]
            qty = rng.randint(*QTY_RANGE[m["family"]])
            price = round(USD_PRICE[code] * FX[currency] * rng.uniform(0.97, 1.04), 2)
            lt = round(qty * price, 2)
            total += lt
            lines.append({
                "line_no": (j + 1) * 10,
                "material_code": code,
                "description": m["name"],
                "quantity": qty,
                "unit_of_measure": m["base_unit"],
                "unit_price": price,
                "line_total": lt,
                "delivery_date": (d + timedelta(days=rng.randint(20, 60))).isoformat(),
                "lot_no": rng.choice(lots_by_mat[code])["lot_no"],
            })
        orders.append({
            "po_number": f"PO-{num}",
            "confirmation_number": f"OC-{num}",
            "customer": CUSTOMER,
            "ship_to_plant": plant,
            "order_date": d.isoformat(),
            "currency": currency,
            "incoterms": rng.choice(INCOTERMS),
            "status": rng.choice(STATUSES),
            "buyer": rng.choice(BUYERS),
            "total_amount": round(total, 2),
            "lines": lines,
        })
    return orders


# ------------------------------------------------------------------ drift injection

GT_RECORDS = []


def gt(record_id, surface, drifts):
    GT_RECORDS.append({"record_id": record_id, "surface": surface, "drifts": drifts})


def apply_order_drift(orders):
    """3 of 16 orders drifted, 1-2 fields each. Returns observed copies."""
    observed = [json.loads(json.dumps(o)) for o in orders]

    # drifted order A (index 3): rename quantity->qty + enum_case status
    a = observed[3]
    orders[3]["status"] = a["status"] = "confirmed"
    a["status"] = "CONFIRMED"
    for ln in a["lines"]:
        ln["qty"] = ln.pop("quantity")
    gt(a["confirmation_number"], "order_json_html", [
        {"canonical_field": "quantity", "observed_field": "qty",
         "drift_type": "rename"},
        {"canonical_field": "status", "observed_field": "status",
         "drift_type": "enum_case",
         "note": "canonical value 'confirmed' observed as 'CONFIRMED'"},
    ])

    # drifted order B (index 8): date_format on order_date + number_as_string on total
    b = observed[8]
    iso = b["order_date"]
    dt = date.fromisoformat(iso)
    b["order_date"] = dt.strftime("%m/%d/%Y")
    b["total_amount"] = f"{orders[8]['total_amount']:,.2f} {b['currency']}"
    gt(b["confirmation_number"], "order_json_html", [
        {"canonical_field": "order_date", "observed_field": "order_date",
         "drift_type": "date_format",
         "note": f"ISO '{iso}' observed as US format '{b['order_date']}'"},
        {"canonical_field": "total_amount", "observed_field": "total_amount",
         "drift_type": "number_as_string",
         "note": "number observed as formatted string with currency suffix"},
    ])

    # drifted order C (index 14): rename unit_price + enum_case UoM L->Litre
    c = observed[14]
    drifts = [{"canonical_field": "unit_price", "observed_field": "price_per_unit",
               "drift_type": "rename"}]
    uom_drifted = False
    for ln in c["lines"]:
        ln["price_per_unit"] = ln.pop("unit_price")
        if not uom_drifted and ln.get("unit_of_measure") == "L":
            ln["unit_of_measure"] = "Litre"
            uom_drifted = True
    if uom_drifted:
        drifts.append({"canonical_field": "unit_of_measure",
                       "observed_field": "unit_of_measure",
                       "drift_type": "enum_case",
                       "note": "canonical value 'L' observed as 'Litre'"})
    gt(c["confirmation_number"], "order_json_html", drifts)

    return observed


# ------------------------------------------------------------------ PDF helpers (reportlab)

STYLES = getSampleStyleSheet()
H1 = ParagraphStyle("h1x", parent=STYLES["Heading1"], fontSize=15, spaceAfter=4)
SMALL = ParagraphStyle("smallx", parent=STYLES["Normal"], fontSize=8,
                       textColor=colors.HexColor("#5c6b76"))
GRID = TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9db2bf")),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eff4")),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("FONTSIZE", (0, 0), (-1, -1), 8),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
])


def company_header(story, doc_title):
    story.append(Paragraph(f"<b>{SUPPLIER}</b>", STYLES["Normal"]))
    story.append(Paragraph(SUPPLIER_ADDR, SMALL))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(doc_title, H1))


def write_oc_pdf(order, path):
    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    story = []
    company_header(story, f"ORDER CONFIRMATION {order['confirmation_number']}")
    hdr = [
        ["PO Number", order["po_number"], "Order Date", order["order_date"]],
        ["Customer", order["customer"], "Ship-to Plant", order["ship_to_plant"]],
        ["Currency", order["currency"], "Incoterms", order["incoterms"]],
        ["Status", order["status"], "Buyer", order["buyer"]],
    ]
    t = Table(hdr, colWidths=[28 * mm, 60 * mm, 28 * mm, 58 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9db2bf")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eff4")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#e8eff4")),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    rows = [["Line", "Material", "Description", "Qty", "UoM",
             "Unit Price", "Line Total", "Delivery", "Lot No."]]
    for ln in order["lines"]:
        rows.append([ln["line_no"], ln["material_code"],
                     Paragraph(ln["description"], SMALL),
                     ln["quantity"], ln["unit_of_measure"],
                     f"{ln['unit_price']:,.2f}", f"{ln['line_total']:,.2f}",
                     ln["delivery_date"], ln["lot_no"]])
    t = Table(rows, colWidths=[10 * mm, 26 * mm, 43 * mm, 10 * mm, 12 * mm,
                               20 * mm, 22 * mm, 20 * mm, 20 * mm])
    t.setStyle(GRID)
    story.append(t)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        f"<b>Total: {order['currency']} {order['total_amount']:,.2f}</b>",
        STYLES["Normal"]))
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        "This order confirmation acknowledges the referenced ASM purchase order. "
        "Certificates of Analysis for each lot are available in the document library.",
        SMALL))
    doc.build(story)


def coa_rows(material, lot):
    rows = []
    for k, v in lot["parameters"].items():
        sp = material["spec_ranges"][k]
        if sp.get("allowed"):
            spec_txt = " / ".join(sp["allowed"])
        else:
            lo = sp["min"] if sp["min"] is not None else ""
            hi = sp["max"] if sp["max"] is not None else ""
            spec_txt = (f"{lo} – {hi}" if lo != "" and hi != ""
                        else (f"≥ {lo}" if lo != "" else f"≤ {hi}"))
        rows.append((LABELS[k], sp.get("unit") or "—", spec_txt, str(v),
                     "PASS" if in_spec(sp, v) else "FAIL"))
    return rows


def write_text_coa_pdf(material, lot, path):
    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    story = []
    company_header(story, "CERTIFICATE OF ANALYSIS")
    hdr = [
        ["Material", f"{material['material_code']} — {material['name']}"],
        ["Lot No.", lot["lot_no"]],
        ["Manufacture Date", lot["manufacture_date"]],
        ["Expiry Date", lot["expiry_date"]],
        ["QC Status", lot["qc_status"].upper()],
    ]
    t = Table(hdr, colWidths=[40 * mm, 134 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9db2bf")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eff4")),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    rows = [["Parameter", "Unit", "Specification", "Measured", "Result"]]
    rows += [list(r) for r in coa_rows(material, lot)]
    t = Table(rows, colWidths=[52 * mm, 22 * mm, 40 * mm, 32 * mm, 18 * mm])
    t.setStyle(GRID)
    story.append(t)
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph(f"Approved by: {lot['qc_signatory']}", STYLES["Normal"]))
    story.append(Paragraph(
        "Results relate only to the lot referenced above.", SMALL))
    doc.build(story)


# ------------------------------------------------------------------ scanned CoA (PIL, image-only PDF, poppler-free)

def _font(size, bold=False):
    cands = []
    if bold:
        cands = ["C:/Windows/Fonts/arialbd.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
    else:
        cands = ["C:/Windows/Fonts/arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
    for c in cands:
        try:
            return ImageFont.truetype(c, size)
        except Exception:
            continue
    return ImageFont.load_default()


def write_scanned_coa_pdf(material, lot, path, label_overrides=None):
    """Render the CoA to a bitmap, add rotation + noise, save as image-only PDF."""
    label_overrides = label_overrides or {}
    W, H = 1240, 1754  # A4 @150 dpi
    img = Image.new("RGB", (W, H), (250, 249, 246))
    d = ImageDraw.Draw(img)
    f_title, f_h, f_b, f_s = _font(46, True), _font(30, True), _font(26), _font(20)

    x, y = 90, 70
    d.text((x, y), SUPPLIER, font=f_h, fill=(20, 30, 40)); y += 42
    d.text((x, y), SUPPLIER_ADDR, font=f_s, fill=(70, 80, 90)); y += 60
    d.text((x, y), "CERTIFICATE OF ANALYSIS", font=f_title, fill=(10, 20, 30)); y += 90

    for lab, val in [("Material", f"{material['material_code']} — {material['name']}"),
                     ("Lot No.", lot["lot_no"]),
                     ("Manufacture Date", lot["manufacture_date"]),
                     ("Expiry Date", lot["expiry_date"]),
                     ("QC Status", lot["qc_status"].upper())]:
        d.text((x, y), f"{lab}:", font=f_b, fill=(20, 30, 40))
        d.text((x + 330, y), val[:48], font=f_b, fill=(20, 30, 40))
        y += 40
    y += 30

    # column header
    cols = [(x, "Parameter"), (x + 460, "Spec"), (x + 760, "Measured"), (x + 990, "Result")]
    for cx, htxt in cols:
        d.text((cx, y), htxt, font=f_h, fill=(20, 30, 40))
    y += 46
    d.line((x, y - 6, W - 90, y - 6), fill=(90, 100, 110), width=3)

    for label, unit, spec_txt, val, res in coa_rows(material, lot):
        label = label_overrides.get(label, label)
        unit_sfx = "" if unit == "—" or "(" in label else f" {unit}"
        d.text((x, y), label, font=f_b, fill=(25, 35, 45))
        d.text((x + 460, y), spec_txt.replace("≥", ">=").replace("≤", "<=").replace("–", "-"),
               font=f_b, fill=(25, 35, 45))
        d.text((x + 760, y), f"{val}{unit_sfx}", font=f_b, fill=(25, 35, 45))
        d.text((x + 990, y), res, font=f_b, fill=(120, 20, 20) if res == "FAIL" else (25, 70, 35))
        y += 38

    y += 60
    d.text((x, y), f"Approved by: {lot['qc_signatory']}", font=f_b, fill=(25, 35, 45))
    d.line((x + 320, y + 60, x + 700, y + 60), fill=(60, 70, 80), width=2)
    d.text((x + 320, y + 66), "Authorized signature", font=f_s, fill=(90, 100, 110))

    # scanner artefacts: slight rotation, speckle noise, mild blur, grayscale
    img = img.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC,
                     expand=False, fillcolor=(235, 233, 228))
    px = img.load()
    for _ in range(6000):
        sx, sy = rng.randrange(W), rng.randrange(H)
        g = rng.randint(120, 235)
        px[sx, sy] = (g, g, g)
    img = img.filter(ImageFilter.GaussianBlur(0.6)).convert("L")
    img.save(str(path), "PDF", resolution=150.0)


# ------------------------------------------------------------------ datasheets

def write_datasheet_pdf(material, path):
    doc = SimpleDocTemplate(str(path), pagesize=A4,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    story = []
    company_header(story, f"PRODUCT DATASHEET — {material['material_code']}")
    hdr = [["Name", material["name"]],
           ["Family", material["family"]],
           ["CAS Number", material["cas_number"] or "—"],
           ["UN Number", material["un_number"] or "—"],
           ["Base Unit", material["base_unit"]],
           ["Hazard Class", material["hazard_class"] or "—"]]
    t = Table(hdr, colWidths=[40 * mm, 134 * mm])
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9db2bf")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e8eff4")),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    rows = [["Parameter", "Unit", "Spec Min", "Spec Max", "Allowed"]]
    for k, sp in material["spec_ranges"].items():
        rows.append([LABELS[k], sp.get("unit") or "—",
                     "" if sp["min"] is None else sp["min"],
                     "" if sp["max"] is None else sp["max"],
                     ", ".join(sp["allowed"]) if sp.get("allowed") else ""])
    t = Table(rows, colWidths=[60 * mm, 24 * mm, 26 * mm, 26 * mm, 38 * mm])
    t.setStyle(GRID)
    story.append(t)
    doc.build(story)


# ------------------------------------------------------------------ XLSX quality sheets (5 layouts)

BOLD = Font(bold=True)
HDR_FILL = PatternFill("solid", fgColor="E8EFF4")


def _style_header(ws, row, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = BOLD
        cell.fill = HDR_FILL
    for c in range(1, ncols + 1):
        ws.column_dimensions[get_column_letter(c)].width = 22


def xlsx_wide_params_rows(path, material, lots, title=None,
                          col_order="std", label_overrides=None):
    """Layouts A/C: parameters as rows, one measured column per lot."""
    label_overrides = label_overrides or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Parameters"
    r = 1
    if title:
        ws.cell(row=r, column=1, value=title).font = Font(bold=True, size=13)
        r += 2
    lot_cols = [l["lot_no"] for l in lots]
    if col_order == "std":       # A: Parameter | Unit | Spec Min | Spec Max | lots...
        header = ["Parameter", "Unit", "Spec Min", "Spec Max"] + lot_cols
    else:                        # C: Parameter | lots... | Spec Min | Spec Max | Unit
        header = ["Parameter"] + lot_cols + ["Spec Min", "Spec Max", "Unit"]
    for c, h in enumerate(header, 1):
        ws.cell(row=r, column=c, value=h)
    _style_header(ws, r, len(header))
    r += 1
    for k, sp in material["spec_ranges"].items():
        label = label_overrides.get(LABELS[k], LABELS[k])
        vals = [l["parameters"][k] for l in lots]
        if col_order == "std":
            row = [label, sp.get("unit"), sp["min"], sp["max"]] + vals
        else:
            row = [label] + vals + [sp["min"], sp["max"], sp.get("unit")]
        for c, v in enumerate(row, 1):
            ws.cell(row=r, column=c, value=v)
        r += 1
    wb.save(str(path))


def xlsx_transposed(path, material, lots, title, header_map=None,
                    value_transform=None):
    """Layout D: lots as rows, parameters as columns."""
    header_map = header_map or {}
    value_transform = value_transform or {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Lots"
    ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=13)
    keys = list(material["spec_ranges"].keys())
    header = ["Lot No.", "Mfg Date", "QC Status"] + \
             [header_map.get(LABELS[k], LABELS[k]) for k in keys]
    for c, h in enumerate(header, 1):
        ws.cell(row=3, column=c, value=h)
    _style_header(ws, 3, len(header))
    for i, l in enumerate(lots):
        row = [l["lot_no"], l["manufacture_date"], l["qc_status"]]
        for k in keys:
            v = l["parameters"][k]
            if k in value_transform:
                v = value_transform[k](v)
            row.append(v)
        for c, v in enumerate(row, 1):
            ws.cell(row=4 + i, column=c, value=v)
    wb.save(str(path))


def xlsx_tidy(path, material, lots, title=None, value_overrides=None):
    """Layouts B/E: long/tidy — one row per (lot, parameter)."""
    value_overrides = value_overrides or {}   # {(lot_no, key): value}
    wb = Workbook()
    ws = wb.active
    ws.title = "Measurements"
    r = 1
    if title:
        ws.cell(row=r, column=1, value=title).font = Font(bold=True, size=13)
        r += 2
    header = ["lot_no", "parameter", "unit", "value", "spec_min", "spec_max", "in_spec"]
    for c, h in enumerate(header, 1):
        ws.cell(row=r, column=c, value=h)
    _style_header(ws, r, len(header))
    r += 1
    for l in lots:
        for k, sp in material["spec_ranges"].items():
            v = l["parameters"][k]
            ok = in_spec(sp, v)
            v = value_overrides.get((l["lot_no"], k), v)
            row = [l["lot_no"], LABELS[k], sp.get("unit"), v,
                   sp["min"], sp["max"], "Y" if ok else "N"]
            for c, val in enumerate(row, 1):
                ws.cell(row=r, column=c, value=val)
            r += 1
    wb.save(str(path))


# ------------------------------------------------------------------ manifest

def sha256_of(path):
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


def build_manifest(canonical_orders, lots):
    lot_to_po = {}
    for o in canonical_orders:
        for ln in o["lines"]:
            lot_to_po.setdefault(ln["lot_no"], o["po_number"])
    oc_to_po = {o["confirmation_number"]: o["po_number"] for o in canonical_orders}
    lot_to_mat = {l["lot_no"]: l["material_code"] for l in lots}

    items, i = [], 0
    spec = [("orders", "order_confirmation", "application/pdf"),
            ("coa", "coa", "application/pdf"),
            ("quality", "quality_sheet",
             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("datasheets", "datasheet", "application/pdf")]
    for sub, dtype, mime in spec:
        folder = STORAGE_DIR / sub
        for p in sorted(folder.glob("*")):
            i += 1
            stem = p.stem
            related_po = related_mat = related_lot = None
            if dtype == "order_confirmation":
                related_po = oc_to_po.get(stem)
            elif dtype == "coa":
                related_lot = stem.replace("COA-", "")
                related_mat = lot_to_mat.get(related_lot)
                related_po = lot_to_po.get(related_lot)
            elif dtype == "quality_sheet":
                related_mat = stem.replace("QUAL-", "")
            elif dtype == "datasheet":
                related_mat = stem.replace("DS-", "")
            st = p.stat()
            items.append({
                "document_id": f"DOC-{i:04d}",
                "type": dtype,
                "related_po": related_po,
                "related_material": related_mat,
                "related_lot": related_lot,
                "filename": p.name,
                "path": f"files/{sub}/{p.name}",   # app prepends base URL
                "mime_type": mime,
                "size_bytes": st.st_size,
                "sha256": sha256_of(p),
                "last_modified": datetime.fromtimestamp(
                    st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds"),
            })
    return items


# ------------------------------------------------------------------ main

def main():
    for sub in ["orders", "coa", "quality", "datasheets"]:
        (STORAGE_DIR / sub).mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    lots = build_lots()
    canonical_orders = build_orders(lots)
    observed_orders = apply_order_drift(canonical_orders)

    lot_by_no = {l["lot_no"]: l for l in lots}

    def lots_of(code):
        return [l for l in lots if l["material_code"] == code]

    # ---- storage: order confirmation PDFs (rendered from canonical values)
    for o in canonical_orders:
        write_oc_pdf(o, STORAGE_DIR / "orders" / f"{o['confirmation_number']}.pdf")

    # ---- storage: CoA PDFs — 6 scanned + 4 text
    scanned = [lots_of("PREC-TMA-01")[0], lots_of("PREC-TEMAH-01")[0],
               lots_of("GAS-SIH4-01")[1],           # out-of-spec lot
               lots_of("GAS-NH3-01")[0], lots_of("PREC-BDEAS-01")[0],
               lots_of("WAF-300P-01")[0]]
    text = [lots_of("PREC-TMA-01")[2],              # out-of-spec lot
            lots_of("GAS-DCS-01")[0], lots_of("GAS-WF6-01")[0],
            lots_of("WAF-200T-01")[0]]
    for l in scanned:
        overrides = {}
        if l is lots_of("PREC-TEMAH-01")[0]:
            overrides = {"Fe (ppb)": "Iron"}        # label drift on ONE scanned CoA
        write_scanned_coa_pdf(MAT[l["material_code"]], l,
                              STORAGE_DIR / "coa" / f"COA-{l['lot_no']}.pdf",
                              label_overrides=overrides)
    temah_lot = lots_of("PREC-TEMAH-01")[0]
    gt(f"COA-{temah_lot['lot_no']}.pdf", "scanned_pdf", [
        {"canonical_field": "impurity_fe_ppb", "observed_field": "Iron",
         "drift_type": "rename",
         "note": "parameter label 'Fe (ppb)' printed as 'Iron'; value still in ppb"},
    ])
    for l in text:
        write_text_coa_pdf(MAT[l["material_code"]], l,
                           STORAGE_DIR / "coa" / f"COA-{l['lot_no']}.pdf")

    # ---- storage: 5 XLSX quality sheets, different layouts
    # A. canonical wide (params as rows)
    xlsx_wide_params_rows(STORAGE_DIR / "quality" / "QUAL-WAF-300P-01.xlsx",
                          MAT["WAF-300P-01"], lots_of("WAF-300P-01"),
                          title="Quality Parameter Sheet — WAF-300P-01")
    # B. canonical long/tidy
    xlsx_tidy(STORAGE_DIR / "quality" / "QUAL-GAS-NH3-01.xlsx",
              MAT["GAS-NH3-01"], lots_of("GAS-NH3-01"))
    # C. wide, shuffled column order + 2 header renames (excel_header drift)
    xlsx_wide_params_rows(STORAGE_DIR / "quality" / "QUAL-PREC-TEMAH-01.xlsx",
                          MAT["PREC-TEMAH-01"], lots_of("PREC-TEMAH-01"),
                          title="TEMAHf lot quality summary",
                          col_order="shuffled",
                          label_overrides={"Fe (ppb)": "Iron", "Cu (ppb)": "Cu_ppb"})
    gt("QUAL-PREC-TEMAH-01.xlsx", "excel", [
        {"canonical_field": "impurity_fe_ppb", "observed_field": "Iron",
         "drift_type": "excel_header"},
        {"canonical_field": "impurity_cu_ppb", "observed_field": "Cu_ppb",
         "drift_type": "excel_header"},
    ])
    # D. transposed (lots as rows) + THE star case: Fe reported in ppm (1000x off)
    #    plus one header rename
    xlsx_transposed(STORAGE_DIR / "quality" / "QUAL-PREC-TMA-01.xlsx",
                    MAT["PREC-TMA-01"], lots_of("PREC-TMA-01"),
                    title="TMA — Lot Quality Overview",
                    header_map={"Fe (ppb)": "Fe [ppm]",
                                "Moisture (ppm)": "H2O (ppm)"},
                    value_transform={"impurity_fe_ppb": lambda v: round(v / 1000.0, 4)})
    gt("QUAL-PREC-TMA-01.xlsx", "excel", [
        {"canonical_field": "impurity_fe_ppb", "observed_field": "Fe [ppm]",
         "drift_type": "unit",
         "note": "reported in ppm; multiply by 1000 to normalise to ppb"},
        {"canonical_field": "moisture_ppm", "observed_field": "H2O (ppm)",
         "drift_type": "excel_header"},
    ])
    # E. long/tidy + grade_notation drift on purity value
    sih4_lots = lots_of("GAS-SIH4-01")
    overrides = {(sih4_lots[0]["lot_no"], "purity_pct"): "6N"}
    xlsx_tidy(STORAGE_DIR / "quality" / "QUAL-GAS-SIH4-01.xlsx",
              MAT["GAS-SIH4-01"], sih4_lots,
              title="SiH4 Quality Measurements", value_overrides=overrides)
    gt("QUAL-GAS-SIH4-01.xlsx", "excel", [
        {"canonical_field": "purity_pct", "observed_field": "purity_pct",
         "drift_type": "grade_notation",
         "note": f"lot {sih4_lots[0]['lot_no']}: numeric percent (99.9999) observed "
                 "as grade string '6N'"},
    ])

    # ---- storage: datasheets for every material
    for m in MATERIALS:
        write_datasheet_pdf(m, STORAGE_DIR / "datasheets" / f"DS-{m['material_code']}.pdf")

    # ---- data JSON
    manifest = build_manifest(canonical_orders, lots)
    (DATA_DIR / "materials.json").write_text(
        json.dumps(MATERIALS, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA_DIR / "lots.json").write_text(
        json.dumps(lots, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA_DIR / "orders.json").write_text(
        json.dumps(observed_orders, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA_DIR / "canonical_orders.json").write_text(
        json.dumps(canonical_orders, indent=2, ensure_ascii=False), encoding="utf-8")
    (DATA_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    # baseline snapshot = the "Restart Sandbox" restore point (data + file index)
    (DATA_DIR / "baseline_snapshot.json").write_text(json.dumps({
        "materials": MATERIALS, "lots": lots, "orders": observed_orders,
        "canonical_orders": canonical_orders, "manifest": manifest},
        indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- ground-truth remap key
    total_records = len(canonical_orders) + 15      # 16 orders + 15 quality files
    key = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "canonical_contract_version": "v1",
        "note": ("This key is the validation/grading reference only. Feed it to your "
                 "remapper's grader, never to the remapper itself — the AI is meant "
                 "to discover the mapping blind."),
        "summary": {
            "total_records": total_records,
            "drifted_records": len(GT_RECORDS),
            "drift_pct": round(100.0 * len(GT_RECORDS) / total_records, 1),
        },
        "records": GT_RECORDS,
    }
    (BASE_DIR / "ground_truth_remap_key.json").write_text(
        json.dumps(key, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- console summary
    n_fail = sum(1 for l in lots if l["qc_status"] == "fail")
    print(f"materials : {len(MATERIALS)}")
    print(f"lots      : {len(lots)}  (out-of-spec: {n_fail})")
    print(f"orders    : {len(canonical_orders)}")
    print(f"storage   : {len(manifest)} files "
          f"({sum(1 for m_ in manifest if m_['type'] == 'order_confirmation')} OC PDFs, "
          f"{sum(1 for m_ in manifest if m_['type'] == 'coa')} CoAs, "
             f"{sum(1 for m_ in manifest if m_['type'] == 'quality_sheet')} XLSX, "
          f"{sum(1 for m_ in manifest if m_['type'] == 'datasheet')} datasheets)")
    print(f"drift     : {len(GT_RECORDS)}/{total_records} records "
          f"({key['summary']['drift_pct']}%) -> ground_truth_remap_key.json")


def snapshot_baseline_files():
    """Copy pristine storage files to data/baseline_files (used by Restart Sandbox
    to undo silent document re-issues) and start an empty change feed."""
    import shutil
    bl = DATA_DIR / "baseline_files"
    if bl.exists():
        shutil.rmtree(bl)
    for sub in ["orders", "coa", "quality", "datasheets"]:
        shutil.copytree(STORAGE_DIR / sub, bl / sub)
    (DATA_DIR / "change_log.json").write_text("[]", encoding="utf-8")


if __name__ == "__main__":
    main()
    snapshot_baseline_files()
