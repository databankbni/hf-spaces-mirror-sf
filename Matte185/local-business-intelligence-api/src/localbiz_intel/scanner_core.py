#!/usr/bin/env python3
"""
Local Business Intelligence API — shared enrichment core.

Discovers public local businesses from OpenStreetMap/Overpass, then audits
public business websites for contact details and commercial opportunity signals.
No login, no private data, no Conero data.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
import sys
import time
from dataclasses import dataclass, asdict
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests

USER_AGENT = "ShopperLocalBusinessIntelligenceAPI/0.1 (+market-research)"
DEFAULT_TIMEOUT = 15

EMAIL_RE = re.compile(r"(?<![\w.+-])([A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,})(?![\w.+-])", re.I)
PHONE_RE = re.compile(r"(?:\+39\s?)?(?:0\d{1,4}[\s./-]?\d{4,8}|3\d{2}[\s./-]?\d{6,7})")

SOCIAL_PATTERNS = {
    "facebook": "facebook.com",
    "instagram": "instagram.com",
    "linkedin": "linkedin.com",
    "youtube": "youtube.com",
    "tiktok": "tiktok.com",
    "tripadvisor": "tripadvisor.",
}

BOOKING_KEYWORDS = [
    "booking engine", "book now", "book direct", "prenota ora", "prenota", "booking.com",
    "vertical booking", "simple booking", "blastness", "synxis", "siteminder", "bookassist",
    "reservation", "reservations", "reserve", "camere", "rooms", "check-in", "checkin",
    "contact us", "contattaci", "request a quote", "get a quote", "free quote",
    "book appointment", "schedule appointment", "make an appointment", "appointment",
    "call now", "chiama ora", "get directions", "richiedi preventivo", "preventivo",
    "request consultation", "book consultation", "online booking", "reserve now", "menu", "order online",
]

WEAK_COPY_MARKERS = [
    "under construction", "sito in costruzione", "coming soon", "lorem ipsum",
    "pagina in costruzione", "not secure", "index of /",
]

TECH_HINTS = {
    "wordpress": ["wp-content", "wp-json", "wordpress"],
    "wix": ["wixstatic", "wix.com"],
    "squarespace": ["squarespace.com", "static1.squarespace"],
    "google_analytics": ["google-analytics.com", "gtag(", "googletagmanager.com"],
    "meta_pixel": ["connect.facebook.net", "fbq("],
    "recaptcha": ["google.com/recaptcha", "grecaptcha"],
}

CONTACT_LINK_KEYWORDS = ["contatti", "contact", "contacts", "chi-siamo", "about", "about-us", "dove-siamo", "where", "prenota", "book", "reservation", "quote", "preventivo", "appointment", "booking", "visit", "location"]


class MiniHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta: Dict[str, str] = {}
        self.links: List[Tuple[str, str]] = []
        self.text_parts: List[str] = []
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attrs_d = {k.lower(): (v or "") for k, v in attrs}
        if tag.lower() == "title":
            self._in_title = True
        elif tag.lower() == "meta":
            name = (attrs_d.get("name") or attrs_d.get("property") or "").lower()
            content = attrs_d.get("content") or ""
            if name:
                self.meta[name] = content
        elif tag.lower() == "a":
            self.links.append((attrs_d.get("href", ""), ""))

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data.strip() + " "
        if data and not data.isspace():
            self.text_parts.append(data.strip())

    @property
    def text(self) -> str:
        return " ".join(self.text_parts)


@dataclass
class BusinessRecord:
    source: str
    osm_type: str
    osm_id: int
    businessName: str
    category: str
    location: str
    address: Optional[str]
    phone: Optional[str]
    website: Optional[str]
    lat: Optional[float]
    lon: Optional[float]


@dataclass
class AuditResult:
    businessName: str
    category: str
    location: str
    address: Optional[str]
    phone: Optional[str]
    website: Optional[str]
    normalizedWebsite: Optional[str]
    publicEmails: List[str]
    publicPhones: List[str]
    socialLinks: List[str]
    statusCode: Optional[int]
    checkedPages: List[str]
    signals: Dict[str, object]
    technologies: List[str]
    opportunityScore: int
    salesAngles: List[str]
    source: str
    sourceId: str
    checkedAt: str
    error: Optional[str] = None


def normalize_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    url = url.strip()
    if not url:
        return None
    if url.startswith("www."):
        url = "https://" + url
    if not urlparse(url).scheme:
        url = "https://" + url
    return url


def overpass_query(location: str, business_types: List[str], limit: int, country: Optional[str] = None) -> str:
    """Build a broad Overpass query for supported marketplace use cases."""
    type_filters = {
        "restaurant": ['nwr["amenity"="restaurant"](area.searchArea);'],
        "cafe": ['nwr["amenity"="cafe"](area.searchArea);'],
        "bar": ['nwr["amenity"="bar"](area.searchArea);'],
        "pub": ['nwr["amenity"="pub"](area.searchArea);'],
        "bakery": ['nwr["shop"="bakery"](area.searchArea);'],
        "hotel": ['nwr["tourism"="hotel"](area.searchArea);'],
        "guest_house": ['nwr["tourism"="guest_house"](area.searchArea);'],
        "dentist": ['nwr["amenity"="dentist"](area.searchArea);'],
        "doctor": ['nwr["amenity"="doctors"](area.searchArea);'],
        "clinic": ['nwr["amenity"="clinic"](area.searchArea);'],
        "physiotherapist": ['nwr["healthcare"="physiotherapist"](area.searchArea);'],
        "veterinary": ['nwr["amenity"="veterinary"](area.searchArea);'],
        "pharmacy": ['nwr["amenity"="pharmacy"](area.searchArea);'],
        "lawyer": ['nwr["office"="lawyer"](area.searchArea);'],
        "accountant": ['nwr["office"="accountant"](area.searchArea);'],
        "estate_agent": ['nwr["office"="estate_agent"](area.searchArea);'],
        "real_estate": ['nwr["office"="estate_agent"](area.searchArea);'],
        "insurance": ['nwr["office"="insurance"](area.searchArea);'],
        "gym": ['nwr["leisure"="fitness_centre"](area.searchArea);'],
        "beauty": ['nwr["shop"="beauty"](area.searchArea);'],
        "hairdresser": ['nwr["shop"="hairdresser"](area.searchArea);'],
        "spa": ['nwr["leisure"="spa"](area.searchArea);'],
        "optician": ['nwr["shop"="optician"](area.searchArea);'],
        "car_repair": ['nwr["shop"="car_repair"](area.searchArea);'],
        "car_dealer": ['nwr["shop"="car"](area.searchArea);'],
        "plumber": ['nwr["craft"="plumber"](area.searchArea);'],
        "electrician": ['nwr["craft"="electrician"](area.searchArea);'],
        "roofer": ['nwr["craft"="roofer"](area.searchArea);'],
    }
    selected = []
    for bt in business_types:
        key = str(bt).strip().lower().replace("-", "_").replace(" ", "_")
        selected.extend(type_filters.get(key, []))
    if not selected:
        for key in ["restaurant", "cafe", "dentist", "gym", "lawyer", "beauty", "car_repair"]:
            selected.extend(type_filters[key])
    filter_block = "\n  ".join(selected[:28])
    safe_location = str(location).replace('"', '\\"')
    if country:
        safe_country = str(country).replace('"', '\\"')
        return f'''[out:json][timeout:30];
area["name"="{safe_country}"]["boundary"="administrative"]->.countryArea;
area(area.countryArea)["name"="{safe_location}"]["boundary"="administrative"]->.searchArea;
(
  {filter_block}
);
out tags center {int(limit)};'''
    return f'''[out:json][timeout:30];
area["name"="{safe_location}"]["boundary"="administrative"]->.searchArea;
(
  {filter_block}
);
out tags center {int(limit)};'''

def fetch_overpass(query: str, endpoints: List[str]) -> Dict:
    last_error = None
    for endpoint in endpoints:
        try:
            r = requests.post(
                endpoint,
                data={"data": query},
                headers={"User-Agent": USER_AGENT},
                timeout=45,
            )
            if r.status_code in (429, 502, 503, 504):
                last_error = f"{endpoint} HTTP {r.status_code}"
                time.sleep(2)
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001 prototype robustness
            last_error = f"{endpoint}: {exc}"
            time.sleep(1)
    raise RuntimeError(f"Overpass failed: {last_error}")


def address_from_tags(tags: Dict[str, str]) -> Optional[str]:
    parts = []
    street = tags.get("addr:street")
    number = tags.get("addr:housenumber")
    postcode = tags.get("addr:postcode")
    city = tags.get("addr:city")
    if street:
        parts.append(f"{street} {number or ''}".strip())
    if postcode or city:
        parts.append(" ".join(x for x in [postcode, city] if x))
    return ", ".join(parts) if parts else None


def parse_businesses(data: Dict, location: str) -> List[BusinessRecord]:
    records: List[BusinessRecord] = []
    seen = set()
    for el in data.get("elements", []):
        tags = el.get("tags", {}) or {}
        name = tags.get("name")
        website = normalize_url(tags.get("website") or tags.get("contact:website"))
        if not name or not website:
            continue
        key = (name.lower(), website.lower())
        if key in seen:
            continue
        seen.add(key)
        category = tags.get("tourism") or tags.get("amenity") or tags.get("office") or tags.get("shop") or tags.get("craft") or tags.get("healthcare") or tags.get("leisure") or "local_business"
        center = el.get("center", {})
        records.append(
            BusinessRecord(
                source="OpenStreetMap Overpass",
                osm_type=el.get("type", ""),
                osm_id=el.get("id", 0),
                businessName=name,
                category=category,
                location=location,
                address=address_from_tags(tags),
                phone=tags.get("phone") or tags.get("contact:phone"),
                website=website,
                lat=el.get("lat") or center.get("lat"),
                lon=el.get("lon") or center.get("lon"),
            )
        )
    return records


def fetch_page(url: str) -> Tuple[Optional[int], str, Optional[str], str]:
    try:
        r = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "it,en;q=0.8"},
            timeout=DEFAULT_TIMEOUT,
            allow_redirects=True,
        )
        content_type = r.headers.get("content-type", "")
        text = r.text if "text" in content_type or "html" in content_type or not content_type else ""
        return r.status_code, r.url, None, text[:1_000_000]
    except Exception as exc:  # noqa: BLE001 prototype robustness
        return None, url, str(exc), ""


def parse_html(raw_html: str) -> MiniHTMLParser:
    parser = MiniHTMLParser()
    try:
        parser.feed(raw_html)
    except Exception:
        pass
    return parser


def discover_contact_pages(base_url: str, parser: MiniHTMLParser, max_pages: int = 2) -> List[str]:
    candidates = []
    for href, _text in parser.links:
        if not href or href.startswith("mailto:") or href.startswith("tel:"):
            continue
        href_l = href.lower()
        if any(k in href_l for k in CONTACT_LINK_KEYWORDS):
            full = urljoin(base_url, href)
            if urlparse(full).netloc == urlparse(base_url).netloc and full not in candidates:
                candidates.append(full)
    return candidates[:max_pages]


def clean_phone_matches(matches: Iterable[str]) -> List[str]:
    out = []
    for m in matches:
        if not m or "*" in m:
            continue
        s = re.sub(r"\s+", " ", m).strip(" .-/")
        # Avoid JavaScript decimals and tracking IDs that often match loose phone regexes.
        if s.count(".") > 1:
            continue
        digits = re.sub(r"\D", "", s)
        has_separator = bool(re.search(r"[\s./-]", s))
        if digits.startswith("39") and len(digits) in (11, 12, 13):
            pass
        elif digits.startswith("0") and 9 <= len(digits) <= 11 and (has_separator or s.strip().startswith("+")):
            pass
        elif digits.startswith("3") and 9 <= len(digits) <= 10 and (has_separator or s.strip().startswith("+")):
            pass
        else:
            continue
        if len(set(digits)) <= 2:
            continue
        if s not in out:
            out.append(s)
    return out[:10]


def clean_email_matches(matches: Iterable[str]) -> List[str]:
    """Conservatively filter email-looking strings from public HTML.

    Modern websites often contain image asset names such as `photo@2x.jpg` that
    match a loose email regex. Those are not public contact emails and should not
    be returned as leads.
    """
    out = []
    blocked_tlds = {"png", "jpg", "jpeg", "webp", "gif", "svg", "css", "js"}
    blocked_fragments = ("@2x.", "@3x.", ".png@", ".jpg@", ".jpeg@", ".webp@", ".gif@", ".svg@")
    for raw in matches:
        if not raw:
            continue
        e = html.unescape(str(raw)).strip().strip("'\"<>(),;:[]{} ").lower()
        if not e or any(fragment in e for fragment in blocked_fragments):
            continue
        if len(e) > 120 or e.count("@") != 1:
            continue
        local, domain = e.split("@", 1)
        if not local or not domain or "." not in domain:
            continue
        tld = domain.rsplit(".", 1)[-1]
        if tld in blocked_tlds:
            continue
        if re.search(r"\.(png|jpe?g|webp|gif|svg|css|js)(?:$|[._-])", local, re.I):
            continue
        if re.search(r"\.(png|jpe?g|webp|gif|svg|css|js)(?:$|[/?#])", domain, re.I):
            continue
        if e not in out:
            out.append(e)
    return out[:10]


def classify_fetch_issue(status_code: Optional[int], error: Optional[str]) -> str:
    if error:
        err = error.lower()
        if "nameresolutionerror" in err or "could not resolve" in err or "nodename nor servname" in err:
            return "dns_failed"
        if "timeout" in err or "timed out" in err:
            return "timeout"
        if "ssl" in err or "certificate" in err:
            return "ssl_error"
        if "connection" in err:
            return "connection_error"
        return "fetch_error"
    if status_code is None:
        return "not_checked"
    if 200 <= status_code < 400:
        return "ok"
    if status_code in (401, 403):
        return "blocked_or_forbidden"
    if status_code == 404:
        return "not_found"
    if 400 <= status_code < 500:
        return "client_error"
    if status_code >= 500:
        return "server_error"
    return "unknown"


def detect_technologies(raw_html: str) -> List[str]:
    lower = raw_html.lower()
    tech = []
    for name, markers in TECH_HINTS.items():
        if any(marker in lower for marker in markers):
            tech.append(name)
    return tech


def detect_social_links(raw_html: str) -> List[str]:
    links = set()
    for domain in SOCIAL_PATTERNS.values():
        regex = re.compile(r'https?://[^\s"\'<>]*' + re.escape(domain) + r'[^\s"\'<>]*', re.I)
        for match in regex.findall(raw_html):
            cleaned = html.unescape(match).rstrip("/),'\" ")
            if re.search(r"\.(png|jpg|jpeg|gif|webp|svg)([?#].*)?$", cleaned, re.I):
                continue
            if re.search(r"/(p|reel|tv|watch|embed|shorts)/|/embed$|[?&]v=|:id", cleaned, re.I):
                continue
            # Prefer stable profile/company URLs over individual posts/videos.
            links.add(cleaned.split("?")[0].rstrip("/"))
    return sorted(links)[:15]


def score_business(record: BusinessRecord, normalized_url: Optional[str], status_code: Optional[int], pages: Dict[str, str], error: Optional[str], config: Optional[Dict] = None) -> Tuple[Dict[str, object], List[str], int, List[str]]:
    config = config or {}
    include_contacts = bool(config.get("includeContactExtraction", True))
    include_audit = bool(config.get("includeWebsiteAudit", True))
    language = str(config.get("language", "en") or "en").lower()
    homepage_html = next(iter(pages.values()), "") if pages else ""
    all_html = "\n".join(pages.values())
    parser = parse_html(homepage_html)
    lower_all = all_html.lower()
    title = parser.title.strip()
    description = parser.meta.get("description", "").strip()
    viewport = parser.meta.get("viewport", "").strip()
    body_text = parse_html(all_html).text[:5000]
    public_emails = clean_email_matches(EMAIL_RE.findall(all_html)) if include_contacts else []
    phones = clean_phone_matches(PHONE_RE.findall(all_html)) if include_contacts else []
    socials = detect_social_links(all_html) if include_contacts else []
    tech = detect_technologies(all_html) if include_audit else []
    issue_type = classify_fetch_issue(status_code, error)
    page_available = bool(pages) and issue_type == "ok"
    has_booking = include_audit and page_available and any(k in lower_all for k in BOOKING_KEYWORDS)
    has_whatsapp = include_contacts and page_available and ("wa.me/" in lower_all or "api.whatsapp.com" in lower_all or "whatsapp" in lower_all)
    record_phones = clean_phone_matches([record.phone] if record.phone else []) if include_contacts else []
    has_contact = bool(public_emails or phones or record_phones)
    has_form = include_audit and page_available and "<form" in lower_all
    has_https = bool(normalized_url and normalized_url.startswith("https://"))
    missing_meta_description = include_audit and page_available and len(description) < 50
    missing_mobile_viewport = include_audit and page_available and not viewport
    weak_copy = include_audit and page_available and any(k in lower_all for k in WEAK_COPY_MARKERS)
    very_short_home = include_audit and page_available and len(parse_html(homepage_html).text) < 500
    http_error = include_audit and issue_type != "ok"
    no_social_detected = include_contacts and page_available and not socials
    no_analytics_detected = include_audit and page_available and "google_analytics" not in tech and "meta_pixel" not in tech
    signals = {
        "includeContactExtraction": include_contacts, "includeWebsiteAudit": include_audit,
        "hasHttps": has_https if include_audit else None,
        "httpStatusOk": bool(status_code and 200 <= status_code < 400) if include_audit else None,
        "fetchIssueType": issue_type if include_audit else "not_audited",
        "pageAvailableForAudit": page_available if include_audit else False,
        "isDnsFailed": include_audit and issue_type == "dns_failed",
        "isHttp404": include_audit and issue_type == "not_found",
        "isBlockedOrForbidden": include_audit and issue_type == "blocked_or_forbidden",
        "hasPublicEmail": bool(public_emails), "hasPublicPhone": bool(phones or record_phones),
        "hasWhatsapp": has_whatsapp, "hasSocialLinks": bool(socials),
        "hasBookingEngineOrBookingCTA": has_booking, "hasContactForm": has_form,
        "missingMetaDescription": missing_meta_description, "missingMobileViewport": missing_mobile_viewport,
        "weakCopyMarkers": weak_copy, "veryShortHomepageText": very_short_home,
        "noAnalyticsDetected": no_analytics_detected,
        "titleLength": len(title) if include_audit else 0,
        "metaDescriptionLength": len(description) if include_audit else 0,
        "bodyTextSample": body_text[:300] if include_audit else "",
    }
    en=[]; it=[]; score=0
    def add(points, a, b):
        nonlocal score
        score += points; en.append(a); it.append(b)
    if include_audit:
        if issue_type == "dns_failed": add(35, "Public listing has a website/domain, but DNS does not resolve: strong website-maintenance opportunity.", "Dominio presente nei dati pubblici ma DNS non risolve: forte opportunità di manutenzione sito.")
        elif issue_type == "not_found": add(30, "Website returns 404: strong opportunity for website repair or web presence rebuild.", "Il sito restituisce 404: forte opportunità di riparazione o rifacimento presenza web.")
        elif issue_type == "ssl_error": add(25, "SSL/certificate error detected: opportunity around website trust and security.", "Errore SSL/certificato: opportunità su fiducia e sicurezza del sito.")
        elif issue_type == "blocked_or_forbidden": add(8, "The site blocks automated checks (403): manual review needed, not equivalent to a broken website.", "Il sito blocca richieste automatiche (403): serve verifica manuale, non equivale a sito rotto.")
        elif http_error: add(20, "Website unreachable or technical error detected: manual-review opportunity.", "Sito irraggiungibile o errore tecnico: opportunità da verificare manualmente.")
        if not has_https: add(18, "Non-HTTPS or insecure URL: trust and conversion improvement opportunity.", "URL non HTTPS o insicuro: opportunità per fiducia e conversione.")
        if page_available and not has_booking: add(20, "No clear booking/contact/quote CTA detected: conversion improvement opportunity.", "CTA prenotazione/contatto/preventivo non chiara: opportunità di conversione.")
        if missing_mobile_viewport: add(12, "Mobile viewport not detected: possible mobile experience issue.", "Viewport mobile non rilevato: possibile problema esperienza mobile.")
        if missing_meta_description: add(8, "Missing or weak meta description: SEO/local-search opportunity.", "Meta description mancante/debole: opportunità SEO/local search.")
        if no_analytics_detected: add(6, "Analytics/pixels not detected: campaign tracking and conversion-measurement opportunity.", "Analytics/pixel non rilevati: opportunità per tracciamento campagne e conversioni.")
        if very_short_home: add(6, "Homepage has little detectable text: possible weak copy or thin website content.", "Homepage con poco testo rilevabile: possibile copy debole o contenuto scarso.")
        if weak_copy: add(12, "Incomplete-site or placeholder-copy markers detected.", "Rilevati marker di sito incompleto o copy placeholder.")
    if include_contacts:
        if page_available and not has_whatsapp: add(8, "WhatsApp not detected: mobile contact/conversion opportunity.", "WhatsApp non rilevato: opportunità per contatto rapido da mobile.")
        if no_social_detected: add(6, "No social links detected on the website: marketing/social-proof opportunity.", "Link social non rilevati: opportunità marketing/social proof.")
        if has_contact: add(10, "Public contact available: lead is actionable for outreach.", "Contatto pubblico disponibile: lead contattabile per outreach.")
        else:
            en.append("No public contact detected on the website: less immediate lead, verify manually.")
            it.append("Contatto pubblico non rilevato sul sito: lead meno immediato, da verificare manualmente.")
    return signals, tech, min(score, 100), (it if language == "it" else en)[:8]


def audit_business(record: BusinessRecord, config: Optional[Dict] = None) -> AuditResult:
    config = config or {}
    include_contacts = bool(config.get("includeContactExtraction", True))
    normalized = normalize_url(record.website)
    pages = {}; checked_pages = []; first_status = None; error = None; final_url = normalized
    if normalized:
        first_status, final_url, error, raw = fetch_page(normalized)
        if raw:
            pages[final_url or normalized] = raw; checked_pages.append(final_url or normalized)
            parser = parse_html(raw)
            for contact_url in discover_contact_pages(final_url or normalized, parser, max_pages=2):
                status, actual, err, contact_raw = fetch_page(contact_url)
                if contact_raw:
                    pages[actual or contact_url] = contact_raw; checked_pages.append(actual or contact_url)
                time.sleep(0.2)
        elif normalized.startswith("https://"):
            fallback = "http://" + normalized[len("https://"):]
            status, actual, err, raw2 = fetch_page(fallback)
            if raw2:
                first_status, final_url, error = status, actual, None
                pages[actual or fallback] = raw2; checked_pages.append(actual or fallback)
                parser = parse_html(raw2)
                for contact_url in discover_contact_pages(actual or fallback, parser, max_pages=2):
                    status2, actual2, err2, contact_raw = fetch_page(contact_url)
                    if contact_raw:
                        pages[actual2 or contact_url] = contact_raw; checked_pages.append(actual2 or contact_url)
                    time.sleep(0.2)
    signals, tech, score, angles = score_business(record, final_url, first_status, pages, error, config=config)
    all_html = "\n".join(pages.values())
    emails = clean_email_matches(EMAIL_RE.findall(all_html)) if include_contacts else []
    phones = clean_phone_matches(PHONE_RE.findall(all_html)) if include_contacts else []
    if include_contacts:
        for record_phone in clean_phone_matches([record.phone] if record.phone else []):
            if record_phone not in phones: phones.insert(0, record_phone)
    return AuditResult(
        businessName=record.businessName, category=record.category, location=record.location, address=record.address,
        phone=record.phone, website=record.website, normalizedWebsite=final_url, publicEmails=emails,
        publicPhones=phones[:10], socialLinks=detect_social_links(all_html) if include_contacts else [],
        statusCode=first_status, checkedPages=checked_pages, signals=signals, technologies=tech,
        opportunityScore=score, salesAngles=angles, source=record.source, sourceId=f"{record.osm_type}/{record.osm_id}",
        checkedAt=dt.datetime.now(dt.timezone.utc).isoformat(), error=error)

def parse_input_businesses(config: Dict) -> List[BusinessRecord]:
    records: List[BusinessRecord] = []
    for idx, item in enumerate(config.get("inputBusinesses") or [], 1):
        name = item.get("businessName") or item.get("name")
        website = normalize_url(item.get("website"))
        if not name or not website:
            continue
        records.append(
            BusinessRecord(
                source="User input",
                osm_type="input",
                osm_id=idx,
                businessName=name,
                category=item.get("category") or "hospitality",
                location=item.get("location") or "",
                address=item.get("address"),
                phone=item.get("phone"),
                website=website,
                lat=item.get("lat"),
                lon=item.get("lon"),
            )
        )
    return records

def discover_businesses(config: Dict) -> List[BusinessRecord]:
    all_records: List[BusinessRecord] = parse_input_businesses(config)
    if all_records:
        print(f"loaded {len(all_records)} businesses from inputBusinesses", file=sys.stderr)

    locations = config.get("locations") or []
    country = config.get("country")
    business_types = config.get("businessTypes") or ["restaurant", "cafe", "dentist", "gym", "lawyer", "car_repair"]
    limit = int(config.get("maxPlacesPerLocation", 50))
    endpoints = config.get("overpassEndpoints") or ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
    for loc in locations:
        try:
            q = overpass_query(loc, business_types, limit, country=country)
            data = fetch_overpass(q, endpoints)
            records = parse_businesses(data, loc)
            print(f"discovered {len(records)} businesses with websites in {loc}", file=sys.stderr)
            all_records.extend(records)
        except Exception as exc:  # noqa: BLE001 keep Actor runs useful when one public source is slow
            print(f"warning: discovery failed for {loc}: {exc}", file=sys.stderr)
        time.sleep(1)
    # Deduplicate website/name across inputs and cities.
    out = []
    seen = set()
    for r in all_records:
        key = ((r.website or "").lower().rstrip("/"), r.businessName.lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def write_outputs(results: List[AuditResult], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "sample_output.json"
    csv_path = output_dir / "sample_output.csv"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in results], f, ensure_ascii=False, indent=2)
    fieldnames = [
        "businessName", "category", "location", "website", "normalizedWebsite",
        "phone", "publicEmails", "publicPhones", "socialLinks", "statusCode",
        "opportunityScore", "salesAngles", "technologies", "checkedPages", "error",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            d = asdict(r)
            row = {k: d.get(k) for k in fieldnames}
            for k in ["publicEmails", "publicPhones", "socialLinks", "salesAngles", "technologies", "checkedPages"]:
                row[k] = " | ".join(row[k] or [])
            writer.writerow(row)
    print(f"wrote {json_path}", file=sys.stderr)
    print(f"wrote {csv_path}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/input.sample.json")
    ap.add_argument("--output-dir", default="outputs")
    ap.add_argument("--limit", type=int, default=None, help="Override max businesses to audit")
    args = ap.parse_args()

    config = json.loads(Path(args.input).read_text(encoding="utf-8"))
    records = discover_businesses(config)
    max_to_audit = args.limit or int(config.get("maxBusinessesToAudit", 30))
    min_score = int(config.get("minOpportunityScore", 0))

    results: List[AuditResult] = []
    for i, record in enumerate(records[:max_to_audit], 1):
        print(f"[{i}/{min(max_to_audit, len(records))}] auditing {record.businessName} — {record.website}", file=sys.stderr)
        result = audit_business(record, config=config)
        if result.opportunityScore >= min_score:
            results.append(result)
        time.sleep(0.4)

    results.sort(key=lambda r: r.opportunityScore, reverse=True)
    write_outputs(results, Path(args.output_dir))

    summary = {
        "discovered_with_websites": len(records),
        "audited": min(max_to_audit, len(records)),
        "qualified_min_score": min_score,
        "qualified_output": len(results),
        "avg_score": round(sum(r.opportunityScore for r in results) / len(results), 2) if results else 0,
        "top_leads": [
            {"businessName": r.businessName, "location": r.location, "score": r.opportunityScore, "website": r.normalizedWebsite, "angles": r.salesAngles[:3]}
            for r in results[:5]
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
