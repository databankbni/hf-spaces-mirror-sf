"""Export ARYVV catalog data to JSON files for the chatbot backend."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_ROOT / "data"
CATALOG_DIR = DATA_DIR / "catalog"
MAPPINGS_DIR = DATA_DIR / "mappings"

BASE_URL = "https://aryvv-staging.web.app"


def slugify(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def split_list(text: str, sep: str = ";") -> list[str]:
    return [p.strip() for p in text.split(sep) if p.strip()]


def split_csv(text: str) -> list[str]:
    return [p.strip() for p in text.split(",") if p.strip()]


PROGRAMS_RAW = [
    {
        "program": "Weight Optimization",
        "url_slug": "/programs/weight",
        "starting_price": "$299/mo",
        "tagline": "Not a diet. A metabolic reset.",
        "stat_highlight": "87% report sustained results at 6 mo.",
        "physician_oversight": "Board-certified oversight",
        "key_treatments": "Semaglutide, Tirzepatide, GLP-1 agonists",
        "included_components": "GLP-1 Therapy (Semaglutide/Tirzepatide); Metabolic Support Stack (NAD+, B12, amino acids); Quarterly Labs & Physician Review; Progress Tracking & Biomarker Dashboard; 1:1 Coaching Support; 2-Day Nationwide Delivery",
        "intake_steps": "Set baseline → Define goals → Physician review → Receive custom protocol",
        "description": "Physician-guided protocols using GLP-1 therapies and advanced metabolic support — each plan built around your labs, your history, and your goals.",
        "goals": ["lose weight", "metabolic health", "appetite control", "body composition", "stubborn cravings"],
        "keywords": ["semaglutide", "tirzepatide", "glp-1", "weight loss", "obesity", "overweight", "cravings", "scale stuck", "metabolism"],
        "eligibility_program": "weight",
    },
    {
        "program": "Longevity Protocol",
        "url_slug": "/programs/longevity",
        "starting_price": "$349/mo",
        "tagline": "Live longer. Function better.",
        "stat_highlight": "12+ biomarkers tracked quarterly",
        "physician_oversight": "Functional medicine oversight",
        "key_treatments": "NAD+, HRT, peptides (BPC-157, TB-500, Sermorelin, CJC-1295)",
        "included_components": "NAD+ Restoration (IV or subcutaneous); Hormonal Optimization (HRT); Peptide Therapy; Comprehensive Quarterly Labs; Senolytic & Anti-Aging Compounds; Annual Deep Review",
        "intake_steps": "Share health history → Define longevity goals → Physician review & lab order → Protocol delivered",
        "description": "Evidence-based longevity protocols including NAD+ therapies, metabolic panels, and physician-supervised biomarker optimization.",
        "goals": ["longevity", "anti-aging", "energy", "biomarker optimization", "heart health", "cardiovascular"],
        "keywords": ["nad+", "longevity", "anti-aging", "biomarkers", "cellular repair", "low energy", "aging", "heart health", "cardiovascular", "cardiac", "cholesterol"],
        "eligibility_program": "longevity",
    },
    {
        "program": "Performance/Recovery Program",
        "url_slug": "/programs/performance",
        "starting_price": "$279/mo",
        "tagline": "Recovery is the new performance.",
        "stat_highlight": "48 hr faster recovery reported at 60 days",
        "physician_oversight": "Sports medicine oversight",
        "key_treatments": "BPC-157, TB-500, GH secretagogues, testosterone optimization",
        "included_components": "BPC-157 & TB-500 Tissue Repair; Growth Hormone Secretagogues; Testosterone Optimization; IV Recovery Therapy; Anti-Inflammatory Stack; 30-Day Check-in & Protocol Adjustment",
        "intake_steps": "Tell us about training → Define performance goals → Physician review → Protocol ships within 48 hours",
        "description": "Athletic performance and body composition programs combining peptide therapies with structured monitoring and physician protocols.",
        "goals": ["performance", "recovery", "athletic recovery", "enhance performance"],
        "keywords": ["bpc-157", "tb-500", "athlete", "recovery", "inflammation", "training", "sports"],
        "eligibility_program": "performance",
    },
    {
        "program": "Fertility",
        "url_slug": "/programs/fertility",
        "starting_price": "$329/mo",
        "tagline": "Your body. Ready when you are.",
        "stat_highlight": "Hormonal optimization within 6 months (both partners)",
        "physician_oversight": "Reproductive medicine oversight",
        "key_treatments": "CoQ10, inositol, hCG, clomiphene, progesterone support",
        "included_components": "Reproductive Hormone Panel; CoQ10 & Mitochondrial Support; Inositol & Cycle Regulation; Progesterone & Luteal Support; Male Partner Protocol; 60-Day Monitoring Cycle",
        "intake_steps": "Share reproductive history → Timeline and goals → Physician review & lab order → Protocol begins within 48 hours of labs",
        "description": "Comprehensive fertility support with hormone optimization, nutritional guidance, and physician-supervised treatment protocols.",
        "goals": ["fertility", "conception", "reproductive health"],
        "keywords": ["fertility", "conceive", "pcos", "ivf", "hcg", "clomiphene", "reproductive"],
        "eligibility_program": "fertility",
    },
    {
        "program": "Sexual Wellness",
        "url_slug": "/programs/sexual-wellness",
        "starting_price": "$199/mo",
        "tagline": "Confidence begins with biology.",
        "stat_highlight": "Men & women served",
        "physician_oversight": "Physician-prescribed protocol",
        "key_treatments": "TRT, PT-141 (Bremelanotide), PDE5 inhibitors, bioidentical HRT",
        "included_components": "Testosterone Therapy (Men & Women); PT-141 Peptide; PDE5 Therapy (Men); Bioidentical HRT (Women); Full Hormone Panel — Quarterly; Ongoing Physician Support",
        "intake_steps": "Share current situation → Define goals → Physician review within 24 hours → Discreet delivery",
        "description": "Sexual health programs addressing performance, vitality, and overall wellness with discreet physician care for men and women.",
        "goals": ["sexual wellness", "libido", "vitality", "optimize hormones"],
        "keywords": ["libido", "ed", "erectile", "testosterone", "trt", "pt-141", "sexual health", "hormone"],
        "eligibility_program": "sexual-wellness",
    },
    {
        "program": "Strength",
        "url_slug": "/programs/strength",
        "starting_price": "$269/mo",
        "tagline": "Build more. Keep it longer.",
        "stat_highlight": "+18% avg lean mass gain at 6 months",
        "physician_oversight": "Physician-prescribed protocol",
        "key_treatments": "TRT, Ipamorelin, CJC-1295, creatine, leucine, BPC-157",
        "included_components": "Testosterone Optimization; Growth Hormone Secretagogues; Creatine & Leucine Stack; Cortisol & Stress Management; Tissue Repair Support; Quarterly Lab Review",
        "intake_steps": "Share training background → Define strength goals → Physician review & hormone panel → Protocol ships within 48 hours",
        "description": "Muscle building and strength optimization programs with peptide therapies, recovery protocols, and progress tracking.",
        "goals": ["strength", "muscle building", "lean mass", "body composition"],
        "keywords": ["muscle", "strength", "lean mass", "testosterone", "creatine", "bodybuilding", "plateau", "abs", "six pack", "abdominal", "core definition", "shredded", "muscle definition"],
        "eligibility_program": "strength",
    },
    {
        "program": "Hair Loss",
        "url_slug": "/programs/hair-loss",
        "starting_price": "$219/mo",
        "tagline": "Address the cause. Not just the symptom.",
        "stat_highlight": "78% report visible improvement at 6 months",
        "physician_oversight": "Physician-prescribed protocol",
        "key_treatments": "Finasteride, dutasteride, minoxidil, spironolactone, GHK-Cu peptide",
        "included_components": "Finasteride/Dutasteride (Men); Spironolactone/Minoxidil (Women); GHK-Cu Peptide Topical; Hormonal & Thyroid Optimization; Nutritional Repletion; 90-Day Response Review",
        "intake_steps": "Describe hair loss pattern → Share health history → Physician review & lab order → Protocol prescribed & shipped",
        "description": "Physician-formulated hair restoration treatments including topical and oral medications with ongoing monitoring and root-cause assessment.",
        "goals": ["hair loss", "hair restoration"],
        "keywords": ["hair loss", "balding", "finasteride", "minoxidil", "thinning hair", "dht"],
        "eligibility_program": "hair-loss",
    },
    {
        "program": "Acne",
        "url_slug": "/programs/acne",
        "starting_price": "$199/mo",
        "tagline": "Clear skin starts beneath the surface.",
        "stat_highlight": "83% report significant clearing at 90 days",
        "physician_oversight": "Physician-prescribed protocol",
        "key_treatments": "Tretinoin, spironolactone, targeted antibiotics, gut-skin axis support",
        "included_components": "Tretinoin Compounded Topical; Spironolactone/Hormonal Support; Targeted Antibiotic Protocol; Gut-Skin Axis Support; Anti-Inflammatory Stack; Barrier Repair & Scar Support",
        "intake_steps": "Describe acne pattern → Share treatment history → Physician review & targeted labs → Protocol prescribed & shipped",
        "description": "Personalized acne treatment programs with prescription medications, topical therapies, and dermatological guidance addressing systemic drivers.",
        "goals": ["acne", "clear skin", "dermatology"],
        "keywords": ["acne", "cystic acne", "tretinoin", "skin", "breakouts", "dermatology"],
        "eligibility_program": "acne",
    },
    {
        "program": "Peptides",
        "url_slug": "/programs/peptides",
        "starting_price": "$289/mo",
        "tagline": "Precision compounds. Physician oversight.",
        "stat_highlight": "12+ clinically researched peptides available",
        "physician_oversight": "Physician-supervised protocol",
        "key_treatments": "BPC-157, TB-500, Sermorelin, Ipamorelin, CJC-1295, PT-141, GHK-Cu, Selank, Epithalon, KPV",
        "included_components": "Third-Party Purity Verification Every Lot; Physician-Designed Stack; Research Citations On File; Licensed Pharmacy Compounding; 30-Day Check-In; Temperature-Controlled Delivery",
        "intake_steps": "Define primary goals → Share health context → Physician review within 24 hours → Protocol ships within 48 hours",
        "description": "Physician-prescribed, purity-verified peptide protocols built around specific goals and biology.",
        "goals": ["peptide therapy", "recovery", "longevity", "performance"],
        "keywords": ["peptides", "bpc-157", "tb-500", "sermorelin", "ipamorelin", "peptide stack"],
        "eligibility_program": "peptides",
    },
]

BUNDLES_RAW = [
    {"bundle_name": "Weight + Longevity Bundle", "categories": "Weight Optimization / Longevity", "starting_price": "From $599/mo", "savings_note": "Save vs. individual program pricing", "description": "GLP-1 therapy and metabolic reset paired with NAD+ restoration and longevity biomarker tracking.", "program_ids": ["weight-optimization", "longevity-protocol"]},
    {"bundle_name": "Performance + Strength Bundle", "categories": "Performance & Recovery / Strength", "starting_price": "From $449/mo", "savings_note": "Save vs. individual program pricing", "description": "Tissue repair peptides and GH secretagogues paired with testosterone optimization.", "program_ids": ["performance-recovery-program", "strength"]},
    {"bundle_name": "Vitality + Longevity Bundle", "categories": "Sexual Wellness / Longevity", "starting_price": "From $499/mo", "savings_note": "Save vs. individual program pricing", "description": "Hormonal optimization for sexual health and vitality combined with the full longevity biomarker protocol.", "program_ids": ["sexual-wellness", "longevity-protocol"]},
    {"bundle_name": "Services + Program Bundle", "categories": "IV Therapy / IM Therapy / Any Program", "starting_price": "Ask us", "savings_note": "Pricing varies by program + service tier", "description": "Add IV or IM therapy sessions to any active program at a discounted rate.", "program_ids": []},
]

# ---------------------------------------------------------------------------
# Shop catalog (IV / IM / test kits)
#
# Mirrors the Firestore `treatments` collection in project lyvvn-7f065, which is
# what the storefront actually renders. Verified 2026-07-31: 31 docs.
#
# `price` is the integer from Firestore. 0 means the field was never filled in —
# the site renders a literal "$0" for these, which we must NOT repeat. Those
# items become price_status="price_on_consultation" / price_from="Ask us".
#
# Descriptions are deliberately hand-written and short. The Firestore copy is
# long-form supplier text that names a third-party brand ("DripIV") — never
# import it verbatim. See KB_AUDIT_2026-07-31.md §4.3.
#
# `fs_id` is the Firestore document id, kept so Phase 2 can reconcile by id
# rather than by name.
# ---------------------------------------------------------------------------

IV_RAW = [
    ("Anti-Inflammation", 249, True, "5omgPd5Qnh2GnnWdZDLV", "Supports circulation by helping calm the body's inflammatory response."),
    ("Athletic Recovery", 249, False, "wzk0sP1y0qP3kSCokkiv", "Essential amino acids, B vitamins, taurine, and magnesium for recovery from strenuous training."),
    ("Beauty IV", 0, False, "3KBFIqxanvDJ99lXCgkk", "Beauty and skin health IV formulation."),
    ("Energy Boost", 199, False, "2mW0ZeuAV4RC36h7E6S9", "Sustainable energy and mental clarity through IV B vitamins and taurine."),
    ("Get Hydrated IV", 0, False, "ar5c0f2PNcI6Rv1WjrLB", "Hydration IV therapy for wellness and recovery."),
    ("Hangover IV", 0, False, "9RWLpuHI9iNlGt9PU678", "Recovery IV therapy for hangover relief."),
    ("Immunity", 0, False, "imUCciHdjWHDNq6saHBq", "Immune support IV formulation."),
    ("Myers Cocktail IV", 0, False, "960S3vxmesPXOe4sbc22", "Classic Myers Cocktail IV vitamin and mineral blend."),
    ("NAD+ 500 IV", 299, True, "2OrVEz04GCtP0Sjsu0SW", "NAD+ infusion at the 500 mg level for cellular energy and longevity goals."),
    ("NAD+ 1000", 0, False, "4SxtO9YunNoaNsxJMgNy", "NAD+ infusion at the 1000 mg level for cellular energy and longevity goals."),
    ("Skinny Drip IV", 0, False, "GGQWEi4g6gitC6eXo3ch", "IV formulation positioned around body composition and metabolic support goals."),
    ("Stress Relief IV", 0, False, "2YUQ4klm1zLQfQ7StFsK", "IV formulation positioned around stress, tension, and nervous system support."),
    ("Super-B Hydration", 149, False, "PEzPHlSnFpTZodLhGbvK", "A liter of electrolyte fluids with IV B vitamins for rehydration and energy conversion."),
    ("Super-B Hydration IV", 0, False, "AKCpefL4NIPbbEVBaDby", "Electrolyte and B vitamin hydration IV."),
    ("The Signature Drip IV", 0, False, "FHdgZXLjTqKH2CqULTW0", "ARYVV's signature IV blend."),
    ("Ultimate Beauty", 299, False, "LgFIBtwBzGDPzIh4iDTY", "B and C vitamins, minerals, electrolytes, and glutathione for hair, skin, and nail goals."),
    ("Ultimate Hangover", 299, False, "YmhNjebn2wzw0JjYLCa0", "B vitamins, electrolytes, and amino acids with anti-nausea and headache support, plus glutathione."),
    ("Ultimate Immunity", 299, False, "vt9uXXUekq4P2VqgU8JS", "High-dose vitamin C, zinc, and glutathione to support the immune system during illness."),
]

IM_RAW = [
    ("Glutathione Beauty Booster", 39, True, "Zmds7uOsDsE1LQw7BAM1", "Glutathione antioxidant booster for beauty and skin."),
    ("MIC B-12 Booster", 39, False, "6HQpOsDco5MTNRgip9fI", "B12 for metabolism, energy, appetite and mood."),
    ("MIC B6", 0, False, "A1umwVYycdh9iqebE1Be", "MIC B6 intramuscular booster shot."),
    ("NAD+", 0, False, "wze6QjCp1J3b6ppuuLnd", "NAD+ intramuscular booster for cellular energy and longevity."),
    ("Semaglutide", 199, False, "1zBYjMTH1XLwVaL2wOwI", "Semaglutide intramuscular injection for metabolic support."),
    ("Sermorelin", 0, False, "wzAxc7K7t1htCClKR89R", "Growth hormone secretagogue peptide booster."),
    ("Tesamorelin", 0, False, "sLuzoLxbEXo9wFVcjf0b", "GHRH analog for growth hormone support."),
    ("Testosterone Cypionate", 0, False, "cfo7oRqlsxJdyD7n3pqa", "Testosterone cypionate intramuscular injection."),
    ("Tirzepatide", 299, False, "cwp2BmIoK8saTulvTs8c", "Tirzepatide intramuscular injection for metabolic and weight goals."),
    ("Vitamin B12 (Cyanocobalamin)", 0, False, "tkyl4R5kRGRiQG9GQDqF", "Cyanocobalamin B12 injection for energy and metabolic support."),
    ("Weight Loss MIC Booster", 39, False, "DZePEB51wl00gmqmMI4u", "MIC vitamin blend for energy, fat metabolism, appetite, and mood support alongside a weight plan."),
]

# (name, price, fs_id, turnaround, orderable, description)
# "Comprehensive Panels" is marketing copy on /shop/test-kits, not a Firestore
# product — it describes a panel category you cannot add to a cart.
TEST_KITS_RAW = [
    ("Comprehensive Panels", "From $199", None, "3-5 days", False, "Expanded hormone, thyroid, and metabolic panels. A panel category — the specific panel is selected with a physician, not ordered directly from the shop."),
    ("Home Test Lab Kit", None, "4WYNRGeWyrbQ9iBSwaNi", "3-5 days", True, "At-home diagnostic lab kit with CLIA-certified processing."),
    ("Semaglutide Tablets", None, "3gQTVyXJiY6kpNucIoZn", "3-5 days", True, "At-home test kit for semaglutide protocol monitoring."),
]

BOOKINGS_RAW = [
    ("Bloodlabs", "Comprehensive blood testing with CLIA certified laboratories."),
    ("MD Consultations", "Virtual and in-person consultations with board-certified physicians."),
    ("Booster Shots", "Quick vitamin and wellness injections."),
    ("IV Therapy", "Intravenous vitamin and hydration therapy."),
    ("NAD+ Treatments", "Anti-aging and cellular regeneration therapy."),
    ("Cryo Treatments", "Whole body and localized cryotherapy."),
    ("LED Light Therapy", "Phototherapy for skin health and wellness."),
]

NOT_OFFERED = [
    {"name": "LIPO Burn Complex", "note": "Not listed on ARYVV staging catalog."},
    {"name": "NAD+ Spray", "note": "NAD+ is offered via IV, IM booster, in-clinic treatments, and Longevity program — not as a spray."},
    {"name": "Lifestyle Medications", "note": "Shop category exists but no products available on staging."},
    {"name": "Collagen Support", "note": "Not a retail ARYVV product. For physician-supervised skin/tissue support, suggest Peptides program (GHK-Cu) or Hair Loss program (GHK-Cu topical) — not generic collagen powders."},
    {"name": "Methylene Blue", "note": "Not listed on ARYVV staging catalog. For focus and brain fog, suggest Longevity Protocol biomarker optimization."},
    {"name": "Vitality Booster", "note": "Not listed on ARYVV staging catalog. For vitality and confidence, suggest Sexual Wellness program."},
]

SYMPTOM_MAPPINGS = [
    # Weight / metabolic
    {"symptoms": ["lose weight", "overweight", "obesity", "weight loss", "glp-1", "semaglutide", "tirzepatide", "cravings", "metabolic", "stubborn cravings", "scale stuck", "scale won't budge", "metabolism"], "primary_program_id": "weight-optimization", "secondary_program_ids": ["longevity-protocol"], "bundle_id": "weight-longevity-bundle"},
    # Energy / longevity (biomarkers here = protocol context, not lab kits)
    {"symptoms": ["energy", "fatigue", "tired", "low energy", "exhausted", "energy boost"], "primary_program_id": "longevity-protocol", "secondary_program_ids": ["weight-optimization"], "bundle_id": None},
    {"symptoms": ["focus", "mental clarity", "concentration", "brain fog", "sharper focus", "cognitive"], "primary_program_id": "longevity-protocol", "secondary_program_ids": ["peptides"], "bundle_id": None},
    {"symptoms": ["longevity", "anti-aging", "aging", "nad+", "biomarkers", "live longer"], "primary_program_id": "longevity-protocol", "secondary_program_ids": ["peptides"], "bundle_id": "vitality-longevity-bundle"},
    {"symptoms": ["heart health", "heart", "cardiovascular", "cardiac", "cholesterol", "blood pressure"], "primary_program_id": "longevity-protocol", "secondary_program_ids": ["comprehensive-panels"], "bundle_id": "vitality-longevity-bundle"},
    {"symptoms": ["sleep", "insomnia", "better sleep"], "primary_program_id": "longevity-protocol", "secondary_program_ids": ["peptides"], "bundle_id": None},
    # Recovery / performance (avoid bare "recovery" — use longer phrases)
    {"symptoms": ["faster recovery", "recover faster", "sore", "soreness", "joint pain", "muscle fatigue", "muscle recovery", "tissue repair"], "primary_program_id": "performance-recovery-program", "secondary_program_ids": ["peptides", "strength"], "bundle_id": "performance-strength-bundle"},
    {"symptoms": ["performance", "athlete", "athletic recovery", "training", "workout", "sports", "injury"], "primary_program_id": "performance-recovery-program", "secondary_program_ids": ["peptides", "strength"], "bundle_id": "performance-strength-bundle"},
    # Hormones / vitality
    {"symptoms": ["hormone", "hormones", "testosterone", "trt", "hrt", "endocrine", "optimize hormones"], "primary_program_id": "sexual-wellness", "secondary_program_ids": ["longevity-protocol", "strength"], "bundle_id": "vitality-longevity-bundle"},
    {"symptoms": ["libido", "sexual", "ed", "erectile", "intimacy", "vitality", "confidence", "stress", "embarrassed"], "primary_program_id": "sexual-wellness", "secondary_program_ids": ["longevity-protocol"], "bundle_id": "vitality-longevity-bundle"},
    # Strength / body composition
    {"symptoms": ["muscle", "strength", "build muscle", "lean mass", "bodybuilding", "six pack", "six packs", "abs", "abdominal", "core definition", "shredded", "muscle definition", "develop muscle", "tone up"], "primary_program_id": "strength", "secondary_program_ids": ["performance-recovery-program", "peptides", "weight-optimization"], "bundle_id": "performance-strength-bundle"},
    {"symptoms": ["body composition", "fat loss", "recomposition"], "primary_program_id": "weight-optimization", "secondary_program_ids": ["strength", "performance-recovery-program"], "bundle_id": "weight-longevity-bundle"},
    # Fertility
    {"symptoms": ["fertility", "conceive", "pregnancy", "pcos", "reproductive", "ivf", "trying to conceive", "sperm", "ovulation"], "primary_program_id": "fertility", "secondary_program_ids": [], "bundle_id": None},
    # Hair loss
    {"symptoms": ["hair loss", "balding", "thinning hair", "hair thinning", "finasteride", "minoxidil", "dht", "receding hairline"], "primary_program_id": "hair-loss", "secondary_program_ids": ["peptides"], "bundle_id": None},
    # Skin care peptides (before acne — longer phrases win on score)
    {"symptoms": ["skin care", "skincare", "skin peptide", "skin peptides", "anti-aging skin", "skin collagen", "wrinkles", "skin rejuvenation", "peptide for skin"], "primary_program_id": "peptides", "secondary_program_ids": ["hair-loss", "acne"], "bundle_id": None},
    # Acne / dermatology (no bare "skin")
    {"symptoms": ["acne", "breakouts", "cystic acne", "cystic", "hormonal acne", "tretinoin", "dermatology"], "primary_program_id": "acne", "secondary_program_ids": ["peptides"], "bundle_id": None},
    # Peptides — all catalog compounds
    {"symptoms": ["peptides", "peptide stack", "bpc-157", "tb-500", "sermorelin", "ipamorelin", "cjc-1295", "pt-141", "ghk-cu", "selank", "epithalon", "kpv", "tesamorelin", "compare bpc-157", "compare tb-500"], "primary_program_id": "peptides", "secondary_program_ids": ["performance-recovery-program", "hair-loss"], "bundle_id": None},
    # Labs / diagnostics (biomarkers removed — handled by longevity rule)
    {"symptoms": ["labs", "blood test", "blood lab", "test kit", "lab kit", "diagnostics", "bloodlabs"], "primary_program_id": "comprehensive-panels", "secondary_program_ids": ["longevity-protocol"], "bundle_id": None},
    # Active bookings / in-clinic services
    {"symptoms": ["iv therapy", "iv drip", "hydration iv", "myers cocktail"], "primary_program_id": "iv-therapy", "secondary_program_ids": ["longevity-protocol"], "bundle_id": "services-program-bundle"},
    {"symptoms": ["booster shot", "im injection", "b12 shot"], "primary_program_id": "booster-shots", "secondary_program_ids": [], "bundle_id": None},
    {"symptoms": ["md consult", "md consultation", "physician consult"], "primary_program_id": "md-consultations", "secondary_program_ids": [], "bundle_id": None},
    {"symptoms": ["cryotherapy", "cryo treatment", "cryo treatments"], "primary_program_id": "cryo-treatments", "secondary_program_ids": [], "bundle_id": None},
    {"symptoms": ["led therapy", "led light therapy", "light therapy"], "primary_program_id": "led-light-therapy", "secondary_program_ids": ["acne", "peptides"], "bundle_id": None},
    {"symptoms": ["nad treatment", "nad+ treatment", "nad treatments"], "primary_program_id": "nad-treatments", "secondary_program_ids": ["longevity-protocol"], "bundle_id": None},
    # Not offered — with redirect secondaries
    {"symptoms": ["lipo burn complex"], "primary_program_id": None, "secondary_program_ids": [], "bundle_id": None, "not_offered": "LIPO Burn Complex"},
    {"symptoms": ["nad+ spray", "nad spray"], "primary_program_id": None, "secondary_program_ids": ["longevity-protocol"], "bundle_id": None, "not_offered": "NAD+ Spray"},
    {"symptoms": ["collagen", "collagen support"], "primary_program_id": None, "secondary_program_ids": ["peptides", "hair-loss", "performance-recovery-program"], "bundle_id": None, "not_offered": "Collagen Support"},
    {"symptoms": ["methylene blue", "nootropic", "vitality booster"], "primary_program_id": None, "secondary_program_ids": ["longevity-protocol"], "bundle_id": None, "not_offered": "Retail supplement product"},
]

DISCLAIMERS = {
    "medical_advice": "I am an informational assistant, not a doctor. I cannot diagnose conditions or prescribe treatments.",
    "no_dosing": "I cannot recommend specific medication doses. All prescriptions require physician review.",
    "emergency": "If you are experiencing a medical emergency, call 911 or go to the nearest emergency room immediately.",
    "eligibility": "Program recommendations are informational. Eligibility and final treatment plans require review by a licensed ARYVV physician.",
    "results": "Individual results vary. ARYVV does not guarantee specific outcomes.",
    "contact": "General inquiries: info@lyvvn.com | 501 W Broadway #800, San Diego, CA 92101",
    "process": "Typical process: 2-minute eligibility check → physician review within 24 hours → delivery in 24-48 hours → monthly subscription with ongoing care.",
}


def build_programs() -> list[dict]:
    items = []
    for p in PROGRAMS_RAW:
        pid = slugify(p["program"])
        items.append({
            "id": pid,
            "type": "program",
            "name": p["program"],
            "status": "active",
            "price_from": p["starting_price"],
            "url": f"{BASE_URL}{p['url_slug']}",
            "eligibility_url": f"{BASE_URL}/eligibility?program={p['eligibility_program']}",
            "tagline": p["tagline"],
            "stat_highlight": p["stat_highlight"],
            "physician_oversight": p["physician_oversight"],
            "goals": p["goals"],
            "keywords": p["keywords"],
            "treatments": split_csv(p["key_treatments"]),
            "includes": split_list(p["included_components"]),
            "intake_steps": p["intake_steps"],
            "description": p["description"],
        })
    return items


def build_bundles() -> list[dict]:
    items = []
    for b in BUNDLES_RAW:
        items.append({
            "id": slugify(b["bundle_name"]),
            "type": "bundle",
            "name": b["bundle_name"],
            "status": "active",
            "price_from": b["starting_price"],
            "url": f"{BASE_URL}/packages",
            "eligibility_url": f"{BASE_URL}/eligibility",
            "categories": b["categories"],
            "savings_note": b["savings_note"],
            "description": b["description"],
            "program_ids": b["program_ids"],
            "keywords": split_csv(b["categories"].replace("/", ",")),
        })
    return items


PRICE_ON_CONSULTATION = "Ask us"


def price_fields(price: int | None) -> dict:
    """Map a Firestore integer price to the fields the bot is allowed to quote.

    A missing or zero price means the storefront renders "$0". That is a data
    gap, not a free product — surface it as consultation-priced so the bot never
    quotes a dollar figure it cannot stand behind.
    """
    if not price:
        return {
            "price_from": PRICE_ON_CONSULTATION,
            "price_status": "price_on_consultation",
        }
    return {
        "price_from": f"${price}",
        "price_status": "fixed",
    }


def build_iv() -> list[dict]:
    return [{
        "id": slugify(name),
        "type": "iv_therapy",
        "name": name,
        "status": "active",
        **price_fields(price),
        "url": f"{BASE_URL}/shop/iv-therapy",
        "tier": "PREMIUM",
        "featured": featured,
        "fs_id": fs_id,
        "description": desc,
        "keywords": [name.lower(), "iv", "iv therapy", "drip"],
    } for name, price, featured, fs_id, desc in IV_RAW]


def build_im() -> list[dict]:
    return [{
        "id": slugify(name),
        "type": "im_therapy",
        "name": name,
        "status": "active",
        **price_fields(price),
        "url": f"{BASE_URL}/shop/im-therapy",
        "featured": featured,
        "fs_id": fs_id,
        "description": desc,
        "keywords": [name.lower(), "im", "booster", "injection"],
    } for name, price, featured, fs_id, desc in IM_RAW]


def build_test_kits() -> list[dict]:
    items = []
    for name, price, fs_id, turnaround, orderable, desc in TEST_KITS_RAW:
        item = {
            "id": slugify(name),
            "type": "test_kit",
            "name": name,
            "status": "active",
            "url": f"{BASE_URL}/shop/test-kits",
            "turnaround": turnaround,
            "orderable": orderable,
            "fs_id": fs_id,
            "description": desc,
            "keywords": [name.lower(), "lab", "test kit", "biomarkers", "diagnostics"],
        }
        if price:
            item.update({"price_from": price, "price_status": "fixed"})
        else:
            item.update(price_fields(None))
        items.append(item)
    return items


def build_bookings() -> list[dict]:
    return [{
        "id": slugify(name),
        "type": "booking",
        "name": name,
        "status": "active",
        "price_from": "N/A",
        "url": f"{BASE_URL}/bookings",
        "description": desc,
        "keywords": [name.lower(), "book", "appointment", "in-clinic"],
    } for name, desc in BOOKINGS_RAW]


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  wrote {path.relative_to(BACKEND_ROOT)}")


def main() -> None:
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)

    write_json(CATALOG_DIR / "programs.json", build_programs())
    write_json(CATALOG_DIR / "bundles.json", build_bundles())
    write_json(CATALOG_DIR / "iv_therapy.json", build_iv())
    write_json(CATALOG_DIR / "im_therapy.json", build_im())
    write_json(CATALOG_DIR / "test_kits.json", build_test_kits())
    write_json(CATALOG_DIR / "bookings.json", build_bookings())
    write_json(CATALOG_DIR / "not_offered.json", NOT_OFFERED)
    write_json(MAPPINGS_DIR / "symptom_to_program.json", {"mappings": SYMPTOM_MAPPINGS})
    write_json(DATA_DIR / "disclaimers.json", DISCLAIMERS)
    print("Catalog sync complete.")


if __name__ == "__main__":
    main()
