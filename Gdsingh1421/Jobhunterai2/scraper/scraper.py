"""
Multi-site job scraper. Uses requests + BeautifulSoup. Cookies (from the app's
WebView) are passed through for login-required sites.

Supported sites:
  naukri, indeed, linkedin, glassdoor, foundit, instahyre, wellfound, hirist,
  cutshort, internshala, timesjobs, shine, monster, freshersworld, jobsforher,
  custom (generic fallback).
"""
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Mobile Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _make_session(cookies: str):
    s = requests.Session()
    s.headers.update(HEADERS)
    if cookies:
        for pair in cookies.split(";"):
            if "=" in pair:
                k, v = pair.strip().split("=", 1)
                s.cookies.set(k, v)
    return s


def _txt(el):
    return el.get_text(" ", strip=True) if el else ""


PARSERS = {}


def register(site_id):
    def deco(fn):
        PARSERS[site_id] = fn
        return fn
    return deco


def scrape_search(site: str, url: str, cookies: str, keywords: str,
                  location: str, experience: str, role: str):
    session = _make_session(cookies)
    resp = session.get(url, timeout=25, allow_redirects=True)
    html = resp.text
    soup = BeautifulSoup(html, "lxml")

    parser = PARSERS.get(site, _parse_generic)
    jobs = parser(soup, url)
    # Dedupe by URL
    seen, out = set(), []
    for j in jobs:
        key = j.get("url") or j.get("title")
        if key in seen: continue
        seen.add(key); out.append(j)
    return out


def scrape_detail(url: str, cookies: str):
    session = _make_session(cookies)
    resp = session.get(url, timeout=25, allow_redirects=True)
    soup = BeautifulSoup(resp.text, "lxml")
    candidates = [
        soup.find("div", class_=re.compile(r"job.?description", re.I)),
        soup.find("section", class_=re.compile(r"description", re.I)),
        soup.find("div", {"id": re.compile(r"description", re.I)}),
        soup.find("div", class_=re.compile(r"styles_JDC__.*", re.I)),
        soup.find("div", class_=re.compile(r"show-more-less-html__markup", re.I)),
        soup.find("div", {"id": "jobDescriptionText"}),
        soup.find("div", class_=re.compile(r"internship_details", re.I)),
        soup.find("section", {"id": "job-description"}),
    ]
    desc = ""
    for c in candidates:
        if c:
            desc = c.get_text("\n", strip=True)
            if len(desc) > 100:
                break
    if not desc:
        blocks = soup.find_all(["div", "section", "article"])
        blocks_sorted = sorted(blocks, key=lambda b: len(b.get_text(strip=True)), reverse=True)
        if blocks_sorted:
            desc = blocks_sorted[0].get_text("\n", strip=True)[:6000]
    return {"description": desc[:8000]}


# ------------------- Site parsers -------------------

@register("naukri")
def _parse_naukri(soup, base):
    jobs = []
    for card in soup.select("article.jobTuple, div.jobTuple, div.srp-jobtuple-wrapper"):
        title_el = card.select_one("a.title, a.jobTitle")
        comp_el = card.select_one("a.subTitle, a.comp-name")
        loc_el = card.select_one("li.location, span.locWdth")
        exp_el = card.select_one("li.experience, span.expwdth")
        sal_el = card.select_one("li.salary, span.sal-wrap")
        snippet_el = card.select_one("div.job-description, span.job-desc")
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": _txt(snippet_el),
            "url": urljoin(base, title_el.get("href", "")) if title_el and title_el.get("href") else "",
            "source": "Naukri",
        })
    return [j for j in jobs if j["title"]]


@register("indeed")
def _parse_indeed(soup, base):
    jobs = []
    for card in soup.select("div.job_seen_beacon, a.tapItem"):
        title_el = card.select_one("h2 a, a.jcs-JobTitle")
        comp_el = card.select_one("span.companyName, [data-testid='company-name']")
        loc_el = card.select_one("div.companyLocation, [data-testid='text-location']")
        sal_el = card.select_one("div.salary-snippet-container, div.metadata.salary-snippet-container")
        snippet_el = card.select_one("div.job-snippet, [data-testid='job-snippet']")
        href = ""
        if title_el and title_el.get("href"):
            href = urljoin(base, title_el.get("href"))
        elif title_el:
            a = title_el.find_parent("a")
            if a and a.get("href"): href = urljoin(base, a.get("href"))
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": "",
            "salary": _txt(sal_el), "snippet": _txt(snippet_el),
            "url": href, "source": "Indeed",
        })
    return [j for j in jobs if j["title"]]


@register("linkedin")
def _parse_linkedin(soup, base):
    jobs = []
    for card in soup.select("li div.base-card, div.job-search-card, li.jobs-search-results__list-item"):
        title_el = card.select_one("h3.base-search-card__title, a.job-card-list__title")
        comp_el = card.select_one("h4.base-search-card__subtitle, a.job-card-container__company-name")
        loc_el = card.select_one("span.job-search-card__location")
        a_el = card.select_one("a.base-card__full-link, a.job-card-list__title")
        href = a_el.get("href") if a_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": "", "salary": "", "snippet": "",
            "url": urljoin(base, href) if href else "",
            "source": "LinkedIn",
        })
    return [j for j in jobs if j["title"]]


@register("glassdoor")
def _parse_glassdoor(soup, base):
    jobs = []
    for card in soup.select("li.react-job-listing, li[data-test='jobListing']"):
        title_el = card.select_one("a.jobLink, a[data-test='job-title']")
        comp_el = card.select_one("span[data-test='employer-name'], div.css-1cq48kn")
        loc_el = card.select_one("span[data-test='emp-location']")
        sal_el = card.select_one("span[data-test='detailSalary']")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": "",
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Glassdoor",
        })
    return [j for j in jobs if j["title"]]


@register("foundit")
def _parse_foundit(soup, base):
    jobs = []
    for card in soup.select("div.srpResultCardContainer, div.card-panel"):
        title_el = card.select_one("a.jobTitle, h3.jobTitle a")
        comp_el = card.select_one("span.companyName, div.companyName")
        loc_el = card.select_one("span.loc-wrap, li.loc")
        exp_el = card.select_one("span.exp-wrap, li.exp")
        sal_el = card.select_one("span.sal-wrap, li.sal")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Foundit",
        })
    return [j for j in jobs if j["title"]]


@register("instahyre")
def _parse_instahyre(soup, base):
    jobs = []
    for card in soup.select("div.opening-card, div.job-listing"):
        title_el = card.select_one("h3.opening-title, a.job-title")
        comp_el = card.select_one("p.employer-name, a.company-name")
        loc_el = card.select_one("span.location, li.locations")
        exp_el = card.select_one("span.experience, li.experience")
        sal_el = card.select_one("span.salary, li.salary")
        a_el = card.select_one("a[href*='/job']")
        href = a_el.get("href") if a_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Instahyre",
        })
    return [j for j in jobs if j["title"]]


@register("wellfound")
def _parse_wellfound(soup, base):
    jobs = []
    # Wellfound (formerly AngelList) — job cards vary; try multiple selectors
    for card in soup.select("div[data-test='JobSearchCard'], div.styles_component__uTjdx, a[href*='/jobs/']"):
        title_el = card.select_one("h2, h3, div.styles_title__xpQDw") or card
        comp_el = card.select_one("h4.styles_startupName, div.styles_startupName__WrqTo, a[href*='/company/']")
        loc_el = card.select_one("span[data-test='location'], div.styles_location__akGKS")
        href = card.get("href") if card.name == "a" else (card.select_one("a") or {}).get("href", "")
        title_text = _txt(title_el)
        if not title_text or len(title_text) > 200: continue
        jobs.append({
            "title": title_text[:120], "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": "", "salary": "", "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Wellfound",
        })
    return [j for j in jobs if j["title"]][:40]


@register("hirist")
def _parse_hirist(soup, base):
    jobs = []
    for card in soup.select("div.job-card, article.job-card, div.jobItem"):
        title_el = card.select_one("h3 a, a.job-title, h2 a")
        comp_el = card.select_one("div.company-name, span.company")
        loc_el = card.select_one("span.location, li.location")
        exp_el = card.select_one("span.experience, li.experience")
        sal_el = card.select_one("span.salary, li.salary")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Hirist",
        })
    return [j for j in jobs if j["title"]]


@register("cutshort")
def _parse_cutshort(soup, base):
    jobs = []
    for card in soup.select("div.job-card, div[class*='JobCard'], a[href*='/jobs/']"):
        title_el = card.select_one("h3, h2, div[class*='jobTitle']") or card
        comp_el = card.select_one("div[class*='company'], span[class*='company']")
        loc_el = card.select_one("span[class*='location'], div[class*='location']")
        exp_el = card.select_one("span[class*='experience']")
        sal_el = card.select_one("span[class*='salary'], div[class*='salary']")
        href = card.get("href") if card.name == "a" else ""
        if not href:
            a = card.select_one("a[href*='/jobs/']")
            href = a.get("href") if a else ""
        t = _txt(title_el)
        if not t or len(t) > 200: continue
        jobs.append({
            "title": t[:120], "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Cutshort",
        })
    return [j for j in jobs if j["title"]][:40]


@register("internshala")
def _parse_internshala(soup, base):
    jobs = []
    for card in soup.select("div.individual_internship, div.container-fluid.individual_internship"):
        title_el = card.select_one("h3.job-internship-name a, div.heading_4_5 a, a.job-title-href")
        comp_el = card.select_one("p.company-name, a.link_display_like_text, div.company_name")
        loc_el = card.select_one("a.location_link, div.location_link, span.location_name")
        sal_el = card.select_one("span.stipend, span.salary")
        exp_el = card.select_one("div.item_body, span.experience")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Internshala",
        })
    return [j for j in jobs if j["title"]]


@register("timesjobs")
def _parse_timesjobs(soup, base):
    jobs = []
    for card in soup.select("li.clearfix.job-bx, div.job-bx"):
        title_el = card.select_one("h2 a")
        comp_el = card.select_one("h3.joblist-comp-name")
        loc_el = card.select_one("ul.top-jd-dtl li:nth-of-type(2), span.top-jd-dtl-loc")
        exp_el = card.select_one("ul.top-jd-dtl li:nth-of-type(1), span.top-jd-dtl-exp")
        sal_el = card.select_one("i.material-icons + span, span.top-jd-dtl-sal")
        snippet_el = card.select_one("ul.list-job-dtl")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": _txt(snippet_el)[:200],
            "url": urljoin(base, href) if href else "", "source": "TimesJobs",
        })
    return [j for j in jobs if j["title"]]


@register("shine")
def _parse_shine(soup, base):
    jobs = []
    for card in soup.select("div.jobCard_jobCard__jjX3n, div.search_result_wrapper"):
        title_el = card.select_one("a.jobCard_pReplaceH2__xWmHg, h2 a, a.job-title")
        comp_el = card.select_one("div.jobCard_jobCard_cName__mYnow, span.company_name")
        loc_el = card.select_one("div.jobCard_jobCard_locationWrap__RD5H_, div.location")
        exp_el = card.select_one("div.jobCard_jobCard_lists_item__QcJcE, div.experience")
        sal_el = card.select_one("div.salary")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Shine",
        })
    return [j for j in jobs if j["title"]]


@register("monster")
def _parse_monster(soup, base):
    # monsterindia.com redirects to foundit; reuse foundit parser as fallback then generic
    jobs = _parse_foundit(soup, base)
    if jobs: return jobs
    return _parse_generic(soup, base)


@register("freshersworld")
def _parse_freshersworld(soup, base):
    jobs = []
    for card in soup.select("div.job-container, div.job-listing"):
        title_el = card.select_one("a.job-display-title, h3 a, span.job-title a")
        comp_el = card.select_one("h3.company-name, a.company-name-link, span.company")
        loc_el = card.select_one("span.location, div.location")
        sal_el = card.select_one("span.salary")
        exp_el = card.select_one("span.experience")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "Freshersworld",
        })
    return [j for j in jobs if j["title"]]


@register("jobsforher")
def _parse_jobsforher(soup, base):
    jobs = []
    for card in soup.select("div.job-card, div.list-of-jobs > div, article.node-job"):
        title_el = card.select_one("a.job-title, h3 a, h2 a")
        comp_el = card.select_one("div.company-name, span.company")
        loc_el = card.select_one("span.location, div.location")
        exp_el = card.select_one("span.experience")
        sal_el = card.select_one("span.salary")
        href = title_el.get("href") if title_el else ""
        jobs.append({
            "title": _txt(title_el), "company": _txt(comp_el),
            "location": _txt(loc_el), "experience": _txt(exp_el),
            "salary": _txt(sal_el), "snippet": "",
            "url": urljoin(base, href) if href else "", "source": "JobsForHer",
        })
    return [j for j in jobs if j["title"]]


def _parse_generic(soup, base):
    """Fallback for user-supplied URLs — find <a> tags that look like job links."""
    jobs = []
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        if 15 <= len(text) <= 120 and re.search(
            r"(engineer|developer|analyst|manager|scientist|designer|architect|"
            r"consultant|intern|lead|specialist|associate|executive|coordinator)", text, re.I):
            jobs.append({
                "title": text[:120], "company": "", "location": "",
                "experience": "", "salary": "", "snippet": "",
                "url": urljoin(base, a["href"]),
                "source": urlparse(base).netloc,
            })
        if len(jobs) >= 30: break
    return jobs
