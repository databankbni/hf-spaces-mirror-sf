# scraper.py — Hardened Job Aggregator Scraper with Dual-Mode (PW + Cloudscraper)
import sys
import json
import re
import time
import random
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote

# Dependency Check
try:
    from bs4 import BeautifulSoup
    import cloudscraper
    from playwright.sync_api import sync_playwright
except ImportError as e:
    print(json.dumps({"error": f"Missing dependency: {str(e)}"}))
    sys.exit(1)

def safe_get(element, selector, attr=None, default=""):
    if not element: return default
    try:
        target = element.select_one(selector) if hasattr(element, 'select_one') else element.query_selector(selector)
        if not target: return default
        if attr: return target[attr] if hasattr(target, '__getitem__') else target.get_attribute(attr)
        return target.get_text().strip() if hasattr(target, 'get_text') else target.inner_text().strip()
    except: return default

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
]

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def parse_date_to_days(date_text):
    if not date_text: return 99
    t = str(date_text).lower()
    if any(x in t for x in ["today", "just now", "hour", "minute"]): return 0
    if "yesterday" in t: return 1
    m = re.search(r'(\d+)\s*(day|week|month)', t)
    if m:
        val = int(m.group(1))
        unit = m.group(2)
        if "day" in unit: return val
        if "week" in unit: return val * 7
        if "month" in unit: return val * 30
    return 99

def is_strict_location_match(req_loc, job_loc):
    if not req_loc: return True
    req_loc, job_loc = str(req_loc).lower().strip(), str(job_loc).lower().strip()
    if req_loc in ("india", "any", "remote", ""): return True
    if any(x in job_loc for x in ["remote", "work from home", "wfh", "anywhere"]): return True
    aliases = {"noida":["noida","greater noida","delhi ncr"],"gurgaon":["gurgaon","gurugram","delhi ncr"],"delhi":["delhi","new delhi","delhi ncr"],"bangalore":["bangalore","bengaluru"],"mumbai":["mumbai","navi mumbai","thane"],"pune":["pune","hinjewadi"],"hyderabad":["hyderabad","secunderabad"]}
    if req_loc in aliases: return any(a in job_loc for a in aliases[req_loc])
    return req_loc in job_loc

# ─────────────────────────────────────────────
# PLAYWRIGHT CORE
# ─────────────────────────────────────────────

def run_playwright_job(logic_func, *args):
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            context = browser.new_context(user_agent=random.choice(USER_AGENTS))
            page = context.new_page()
            result = logic_func(page, *args)
            browser.close()
            return result
    except Exception as e:
        print(f"PW Error: {str(e)}", file=sys.stderr)
        return None

# ─────────────────────────────────────────────
# SCRAPERS
# ─────────────────────────────────────────────

# 1. LINKEDIN (Cloudscraper Only)
def get_linkedin_jobs(query, location):
    try:
        sc = cloudscraper.create_scraper()
        url = f"https://www.linkedin.com/jobs/search?keywords={quote(query)}&location={quote(location or 'India')}&f_TPR=r604800"
        resp = sc.get(url, timeout=15)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(".base-card")
            jobs = []
            for card in cards[:15]:
                title = safe_get(card, ".base-search-card__title")
                link = safe_get(card, "a.base-card__full-link", "href")
                if not title or not link: continue
                jobs.append({
                    "title": title,
                    "company": safe_get(card, ".base-search-card__subtitle"),
                    "location": safe_get(card, ".job-search-card__location") or (location or "India"),
                    "source": "LinkedIn", 
                    "link": link.split("?")[0],
                    "date": safe_get(card, "time.job-search-card__listdate"),
                    "description": safe_get(card, ".base-search-card__snippet") or "LinkedIn Opening"
                })
            return jobs
    except: pass
    return []

# 2. NAUKRI (PW + Cloudscraper Fallback)
def get_naukri_jobs(query, location):
    res = run_playwright_job(naukri_logic, query, location)
    if res: return res
    try:
        sc = cloudscraper.create_scraper()
        q, l = query.replace(' ','-').lower(), (location or "india").replace(' ','-').lower()
        url = f"https://www.naukri.com/{q}-jobs-in-{l}"
        resp = sc.get(url, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(".srp-jobtuple-wrapper")
            return [{"title": c.select_one(".title").text.strip(), "company": "Naukri", "location": location or "India", "source": "Naukri", "link": c.select_one("a.title")["href"], "date": "Recent", "description": "Naukri Listing"} for c in cards[:10] if c.select_one(".title")]
    except: pass
    return []

def naukri_logic(page, query, location):
    q, l = query.replace(' ','-').lower(), (location or "india").replace(' ','-').lower()
    page.goto(f"https://www.naukri.com/{q}-jobs-in-{l}", timeout=25000)
    time.sleep(2)
    cards = page.query_selector_all(".srp-jobtuple-wrapper")
    jobs = []
    for c in cards[:12]:
        title = safe_get(c, "a.title")
        link = safe_get(c, "a.title", "href")
        if not title: continue
        jobs.append({
            "title": title,
            "company": safe_get(c, "a.comp-name"),
            "location": safe_get(c, ".locWdth") or (location or "India"),
            "source": "Naukri",
            "link": link,
            "date": safe_get(c, ".job-post-day"),
            "package": safe_get(c, ".sal-wrap"),
            "description": safe_get(c, ".job-desc") or "Naukri Listing"
        })
    return jobs

# 3. INDEED (PW + Cloudscraper Fallback)
def get_indeed_jobs(query, location):
    res = run_playwright_job(indeed_logic, query, location)
    if res: return res
    try:
        sc = cloudscraper.create_scraper()
        url = f"https://in.indeed.com/jobs?q={quote(query)}&l={quote(location or '')}"
        resp = sc.get(url, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(".job_seen_beacon")
            return [{"title": c.select_one("h2.jobTitle").text.strip(), "company": "Indeed", "location": location or "India", "source": "Indeed", "link": "https://in.indeed.com" + c.select_one("h2.jobTitle a")["href"], "date": "Recent", "description": "Indeed Listing"} for c in cards[:10] if c.select_one("h2.jobTitle")]
    except: pass
    return []

def indeed_logic(page, query, location):
    page.goto(f"https://in.indeed.com/jobs?q={quote(query)}&l={quote(location or '')}", timeout=25000)
    time.sleep(2)
    cards = page.query_selector_all(".job_seen_beacon")
    jobs = []
    for c in cards[:12]:
        title = safe_get(c, "a.jcs-JobTitle")
        link = safe_get(c, "a.jcs-JobTitle", "href")
        if not title: continue
        jobs.append({
            "title": title,
            "company": safe_get(c, "[data-testid='company-name']"),
            "location": safe_get(c, "[data-testid='text-location']") or (location or "India"),
            "source": "Indeed",
            "link": "https://in.indeed.com" + link if link.startswith('/') else link,
            "date": safe_get(c, "span.date") or "Recently Posted",
            "package": safe_get(c, "[data-testid='attribute_snippet-salary']"),
            "description": safe_get(c, ".job-snippet") or "Indeed Listing"
        })
    return jobs

# 4. SHINE (PW + Cloudscraper Fallback)
def get_shine_jobs(query, location):
    res = run_playwright_job(shine_logic, query, location)
    if res: return res
    try:
        sc = cloudscraper.create_scraper()
        q = query.replace(' ','-').lower()
        url = f"https://www.shine.com/job-search/{q}-jobs"
        resp = sc.get(url, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(".jdbigCard")
            return [{"title": c.select_one("h3").text.strip(), "company": "Shine", "location": location or "India", "source": "Shine", "link": url, "date": "Recent", "description": "Shine Listing"} for c in cards[:10] if c.select_one("h3")]
    except: pass
    return []

def shine_logic(page, query, location):
    q = query.replace(' ','-').lower()
    page.goto(f"https://www.shine.com/job-search/{q}-jobs", timeout=25000)
    time.sleep(2)
    cards = page.query_selector_all(".jdbigCard")
    jobs = []
    for c in cards[:12]:
        title = safe_get(c, "h3")
        if not title: continue
        jobs.append({
            "title": title,
            "company": safe_get(c, ".jobCard_jobCard_cName__m_H7Y"), 
            "location": safe_get(c, ".jobCard_jobCard_lists__fdnsc"),
            "source": "Shine",
            "link": page.url,
            "date": safe_get(c, ".jobCard_jobCard_lists_item__Y_caL:last-child") or "Recently Posted",
            "description": "Shine Listing"
        })
    return jobs

# 5. INTERNSHALA (PW + Cloudscraper Fallback)
def get_internshala_jobs(query, location):
    res = run_playwright_job(internshala_logic, query, location)
    if res: return res
    try:
        sc = cloudscraper.create_scraper()
        url = f"https://internshala.com/jobs/keywords-{quote(query)}"
        resp = sc.get(url, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            cards = soup.select(".individual_internship")
            return [{"title": c.select_one(".job-title-href").text.strip(), "company": "Internshala", "location": location or "India", "source": "Internshala", "link": "https://internshala.com" + c.select_one("a.job-title-href")["href"], "date": "Recent", "description": "Internshala Listing"} for c in cards[:10] if c.select_one(".job-title-href")]
    except: pass
    return []

def internshala_logic(page, query, location):
    page.goto(f"https://internshala.com/jobs/keywords-{quote(query)}", timeout=25000)
    time.sleep(2)
    cards = page.query_selector_all(".individual_internship")
    jobs = []
    for c in cards[:12]:
        title = safe_get(c, ".job-title-href")
        link = safe_get(c, "a.job-title-href", "href")
        if not title: continue
        jobs.append({
            "title": title,
            "company": safe_get(c, ".company-name"),
            "location": safe_get(c, ".location_link"),
            "source": "Internshala",
            "link": "https://internshala.com" + link if link.startswith('/') else link,
            "date": safe_get(c, ".status-container") or "Recently Posted",
            "package": safe_get(c, ".desktop-text") or safe_get(c, ".salary_container"),
            "description": "Internshala Listing"
        })
    return jobs

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    if len(sys.argv) < 2: print(json.dumps([])); return
    
    # Extract API arguments passed from main.py
    query = sys.argv[1]
    req_location = sys.argv[2] if len(sys.argv) > 2 else ""
    req_exp = sys.argv[3] if len(sys.argv) > 3 else ""
    req_sal = sys.argv[4] if len(sys.argv) > 4 else ""
    req_shift = sys.argv[5] if len(sys.argv) > 5 else ""

    # Enforce strict shift matching via search query augmentation
    search_query = query
    if req_shift and req_shift.lower() != "any" and req_shift.lower() != "flexible":
        search_query = f"{query} {req_shift}"

    scrapers = [("LinkedIn", get_linkedin_jobs), ("Naukri", get_naukri_jobs), ("Indeed", get_indeed_jobs), ("Shine", get_shine_jobs), ("Internshala", get_internshala_jobs)]
    results = {}
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_map = {executor.submit(func, search_query, req_location): name for name, func in scrapers}
        for future in as_completed(future_map):
            name = future_map[future]
            try:
                data = future.result()
                if data: results[name] = data
            except: pass
    
    combined = []
    max_l = max((len(s) for s in results.values()), default=0)
    for i in range(max_l):
        for s in results:
            if i < len(results[s]): combined.append(results[s][i])
    
    seen = set()
    unique = []
    for j in combined:
        if j["link"] not in seen:
            if is_strict_location_match(req_location, j["location"]):
                unique.append(j)
                seen.add(j["link"])
    print(json.dumps(unique[:100]))

if __name__ == "__main__":
    main()
