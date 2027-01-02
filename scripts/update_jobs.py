#!/usr/bin/env python3
"""
Automated zero-touch job feed updater for Karnataka Jobs Hub.
Reads public RSS feeds configured in data/sources.json, generates original
structured royalty-free summary pages under jobs/<slug>.html, updates
data/jobs.json, and rebuilds sitemap.xml.
"""

from __future__ import annotations

import datetime as dt
import html
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

try:
    from pypdf import PdfReader  # type: ignore
except ImportError:
    PdfReader = None

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from agents.editorial_team import (  # noqa: E402
    AnalyzerAgent,
    CreatorAgent,
    MonitorAgent,
    PdfHunterAgent,
    PublisherAgent,
    ScoutAgent,
    SyllabusAffiliateAgent,
    VerifierAgent,
)

DATA_DIR = ROOT / "data"
JOBS_DIR = ROOT / "jobs"
IMAGES_DIR = ROOT / "images"
JOBS_JSON = DATA_DIR / "jobs.json"
SOURCES_JSON = DATA_DIR / "sources.json"
SITEMAP_XML = ROOT / "sitemap.xml"

try:
    import feedparser  # type: ignore
except ImportError:
    feedparser = None

try:
    import requests  # type: ignore
except ImportError:
    requests = None

try:
    from bs4 import BeautifulSoup  # type: ignore
except ImportError:
    BeautifulSoup = None


def decode_google_news_url(gnews_url: str) -> str:
    """
    Pure-Python decoder for Google News RSS article redirect URLs
    (news.google.com/rss/articles/<id>) using the public batchexecute endpoint.
    Returns the original publisher URL if decoded, otherwise returns gnews_url.
    """
    if not gnews_url or "news.google.com" not in gnews_url or requests is None:
        return gnews_url
    try:
        parsed = urlparse(gnews_url)
        parts = [p for p in parsed.path.split("/") if p]
        if "articles" not in parts:
            return gnews_url
        article_id = parts[-1].split("?")[0]
        page_url = f"https://news.google.com/articles/{article_id}"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
            )
        }
        r1 = requests.get(page_url, headers=headers, timeout=10)
        if not r1.ok:
            return gnews_url
        sg_m = re.search(r'data-n-a-sg="([^"]+)"', r1.text)
        ts_m = re.search(r'data-n-a-ts="([^"]+)"', r1.text)
        if not (sg_m and ts_m):
            return gnews_url
        sg, ts = sg_m.group(1), ts_m.group(1)
        payload = [
            "Fbv4je",
            f'["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"{article_id}",{ts},"{sg}"]',
        ]
        r2 = requests.post(
            "https://news.google.com/_/DotsSplashUi/data/batchexecute",
            headers={**headers, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
            data={"f.req": json.dumps([[payload]])},
            timeout=10,
        )
        if not r2.ok:
            return gnews_url
        body = r2.text.split("\n\n", 1)[-1]
        data = json.loads(body)
        inner = json.loads(data[0][2])
        decoded = inner[1]
        if isinstance(decoded, str) and decoded.startswith(("http://", "https://")) and "news.google.com" not in decoded:
            return decoded
    except Exception:
        return gnews_url
    return gnews_url


# Verified official government portals for direct .pdf notifications
OFFICIAL_PDF_PAGES = [
    ("KEA", "Karnataka Examinations Authority (KEA)", "Karnataka", "https://cetonline.karnataka.gov.in/kea/"),
    ("KPSC", "Karnataka Public Service Commission (KPSC)", "Karnataka", "https://kpsc.kar.nic.in/"),
    ("Police", "Karnataka State Police (KSP)", "Karnataka", "https://recruitment.ksp.gov.in/"),
    ("Teacher", "Karnataka School Education Department", "Karnataka", "https://schooleducation.karnataka.gov.in/"),
    ("Railway", "Railway Recruitment Board (RRB Bengaluru)", "Karnataka", "https://www.rrbbnc.gov.in/"),
    ("Central Board", "Union Public Service Commission (UPSC)", "All India", "https://upsc.gov.in/whats-new"),
    ("Central Board", "Staff Selection Commission (SSC)", "All India", "https://ssc.gov.in/"),
]


def fetch_official_pdf_jobs(existing_slugs: set[str], existing_pdfs: set[str], max_per_site: int = 4) -> list[dict[str, Any]]:
    """
    Directly scans official Karnataka & Central govt recruitment portals for
    genuine direct `.pdf` notification links so clicking Open/Download PDF
    opens the real government PDF immediately.
    """
    found: list[dict[str, Any]] = []
    if requests is None or BeautifulSoup is None:
        return found

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        )
    }
    good_words = (
        "notification", "recruit", "vacancy", "advt", "advertisement", "kset", "kas",
        "fda", "sda", "ao", "aao", "je", "psi", "constable", "teacher", "gpstr", "hstr",
        "forest", "admit", "hall ticket", "result", "merit", "selection", "cutoff", "cut off",
        "answer key", "key answer", "syllabus", "exam", "corrigendum", "provisional", "final list",
    )
    skip_words = ("tender", "budget", "rti", "annual report", "circular", "holiday", "privacy", "sitemap", "help")
    today = dt.date.today().isoformat()

    for default_cat, org, state, page_url in OFFICIAL_PDF_PAGES:
        try:
            resp = requests.get(page_url, headers=headers, timeout=12, allow_redirects=True)
            if not resp.ok or "text/html" not in resp.headers.get("Content-Type", "").lower():
                continue
            soup = BeautifulSoup(resp.text[:500000], "html.parser")
            site_count = 0
            for a in soup.find_all("a", href=True):
                if site_count >= max_per_site:
                    break
                href = urljoin(resp.url or page_url, a["href"].strip())
                if not href.startswith(("http://", "https://")):
                    continue
                if not urlparse(href).path.lower().endswith(".pdf"):
                    continue
                if href in existing_pdfs:
                    continue
                text = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or "").strip()
                if len(text) < 10:
                    continue
                combo = f"{text} {urlparse(href).path}".lower()
                if any(sw in combo for sw in skip_words):
                    continue
                if not any(gw in combo for gw in good_words):
                    continue

                title = f"{text[:120]}"
                if org.split("(")[0].strip().lower() not in title.lower():
                    short_org = re.search(r"\(([^)]+)\)", org)
                    prefix = short_org.group(1) if short_org else org.split(",")[0]
                    title = f"{prefix}: {title}"
                slug = slugify(title)
                if slug in existing_slugs:
                    continue

                cat = infer_category(title, default_cat)
                edu = infer_education(title)
                summary = (
                    f"Direct official PDF notification published by {org} regarding {title}. "
                    f"Click Open / Download PDF below to view the original government notification directly."
                )
                found.append({
                    "id": slug,
                    "slug": slug,
                    "title": title,
                    "organization": org,
                    "category": cat,
                    "state": state,
                    "education": edu,
                    "vacancies": "See Official PDF",
                    "posted_date": today,
                    "last_date": "See Official PDF",
                    "summary": summary,
                    "official_url": page_url,
                    "notification_pdf_url": href,
                    "apply_url": page_url,
                    "is_new": True,
                    "is_upcoming": infer_is_upcoming(title, summary),
                    "pdf_v2_checked": True,
                    "source": f"{org} (Direct PDF)",
                })
                existing_slugs.add(slug)
                existing_pdfs.add(href)
                site_count += 1
        except Exception as exc:
            print(f"[WARN] Official PDF scan failed for {page_url}: {exc}", file=sys.stderr)
            continue
    return found


def _extract_fields_from_text(text: str, title: str = "") -> dict[str, Any]:
    """Extract real vacancies, dates, age limit, pay scale, fees & selection from article/PDF text."""
    out: dict[str, Any] = {}
    combo = f"{title} {text}"
    clean = re.sub(r"\s+", " ", combo)

    m_vac = re.search(
        r"\b(\d{1,6})\s*\+?\s*(?:vacanc(?:y|ies)|posts?|openings?|seats?|trainee|engineer|assistant|officer|constable|teacher|apprentice)\b",
        clean, re.I,
    )
    if m_vac:
        out["vacancies"] = f"{m_vac.group(1)} Posts"

    m_ld = re.search(
        r"(?:last\s*date|closing\s*date|deadline|apply\s*(?:before|till|upto|by)|closes\s*(?:on)?)\s*[:\-]?\s*"
        r"(\d{1,2}[-/]\d{1,2}[-/]202\d|\d{1,2}\s+[A-Z][a-z]{2,8}(?:,?\s*202\d)?|[A-Z][a-z]{2,8}\s+\d{1,2}(?:,?\s*202\d)?)",
        clean, re.I,
    )
    if m_ld:
        out["last_date"] = m_ld.group(1).strip()

    m_age = re.search(
        r"(?:age\s*limit|minimum\s*age|maximum\s*age)\s*[:\-]?\s*(\d{2}\s*(?:to|-|–)\s*\d{2}\s*years?|"
        r"(?:up\s*to|max(?:imum)?)\s*\d{2}\s*years?)",
        clean, re.I,
    )
    if m_age:
        out["age_limit"] = m_age.group(1).strip().title()

    m_pay = re.search(
        r"(?:pay\s*scale|salary|stipend|basic\s*pay|pay\s*matrix|ctc)\s*[:\-]?\s*"
        r"((?:rs\.?|₹)\s*[\d,]+(?:\s*(?:to|-|–)\s*(?:rs\.?|₹)?\s*[\d,]+)?(?:\s*(?:per\s*month|pm|/month))?|level[-\s]*\d{1,2})",
        clean, re.I,
    )
    if m_pay:
        out["pay_scale"] = m_pay.group(1).strip()

    m_fee_gen = re.search(
        r"(?:general|ur|obc)\s*(?:category|candidates)?\s*[:\-]?\s*((?:rs\.?|₹)\s*[\d,]+|nil|no\s*fee|exempted)",
        clean, re.I,
    )
    m_fee_sc = re.search(
        r"(?:sc\s*/?\s*st|pwd|cat[-\s]*1|female)\s*(?:category|candidates)?\s*[:\-]?\s*((?:rs\.?|₹)\s*[\d,]+|nil|no\s*fee|exempted)",
        clean, re.I,
    )
    if m_fee_gen or m_fee_sc:
        out["application_fee"] = [
            ["General / OBC", m_fee_gen.group(1).strip() if m_fee_gen else "See official notice"],
            ["SC / ST / Cat-1 / PwD", m_fee_sc.group(1).strip() if m_fee_sc else "Exempted / See notice"],
            ["Payment Mode", "Online (UPI / Net Banking / Card)"],
        ]

    stages = []
    for kw, lbl in (
        ("cbt|computer based|written exam|prelims|mains", "Written Exam (CBT / OMR)"),
        ("physical|pst|pet|endurance", "Physical Standard / Efficiency Test"),
        ("skill test|typing", "Skill Test"),
        ("interview|viva", "Personal Interview"),
        ("document verification", "Document Verification"),
    ):
        if re.search(kw, clean, re.I):
            stages.append(lbl)
    if stages:
        out["selection_process"] = " → ".join(stages[:4])
    return out


def extract_pdf_and_official_links(article_url: str, fallback_portal: str = "", title: str = "") -> dict[str, Any]:
    """
    Safely inspects an article URL (decoding Google News RSS redirects first)
    to grab any REAL direct notification `.pdf` link and official `.gov.in`/`.nic.in`/board portal link.
    Never fabricates URLs; returns empty strings if none are found.
    """
    result: dict[str, Any] = {"notification_pdf_url": "", "apply_url": "", "decoded_url": "", "fields": {}, "raw_text": ""}
    if not article_url or article_url == "#" or requests is None or BeautifulSoup is None:
        return result

    target_url = decode_google_news_url(article_url) if "news.google.com" in article_url else article_url
    if target_url != article_url:
        result["decoded_url"] = target_url
    if "news.google.com" in target_url:
        return result

    browser_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
        )
    }
    try:
        resp = requests.get(target_url, headers=browser_headers, timeout=10, allow_redirects=True)
        if not resp.ok:
            return result
        final_url = resp.url or target_url
        # If the link itself is already a direct PDF
        if final_url.lower().split("?")[0].endswith(".pdf") or "application/pdf" in resp.headers.get("Content-Type", "").lower():
            result["notification_pdf_url"] = final_url
            return result
        if "text/html" not in resp.headers.get("Content-Type", "").lower():
            return result

        soup = BeautifulSoup(resp.text[:300000], "html.parser")
        body_txt = soup.get_text(" ", strip=True)[:8000]
        result["raw_text"] = body_txt
        result["fields"] = _extract_fields_from_text(body_txt, title=title)
        pdf_candidates: list[tuple[int, str]] = []
        official_candidates: list[tuple[int, str]] = []
        official_hosts = (
            ".gov.in", ".nic.in", ".bank.in", ".ac.in", ".edu.in",
            "ibps.in", "sbi.co.in", "rbi.org.in", "nabard.org", "canarabank.com",
            "karnatakabank.com", "hal-india.co.in", "bel-india.in", "bemlindia.in",
            "bhel.in", "isro.gov.in", "drdo.gov.in", "ksrtc.in", "bmrc.co.in",
            "rrbbnc.gov.in", "rrchubli.in", "kmfnandini.coop",
        )
        skip_words = ("privacy", "terms", "cookie", "epaper", "brochure", "annual-report", "annual_report", "calendar", "newsletter", "gstin", "gst-", "policy", "compliance", "disclaimer", "tariff", "rate-card", "ratecard", "advertisement/gst", "nseindia.com/corporate", "bseindia.com")
        good_pdf_words = ("notification", "advt", "advertisement", "recruit", "vacancy", "corrigendum", "notice", "result", "merit", "syllabus", "admit", "hall", "cen", "kpsc", "kea", "ksp")

        for a in soup.find_all("a", href=True):
            href = urljoin(final_url, a["href"].strip())
            if not href.startswith(("http://", "https://")):
                continue
            parsed = urlparse(href)
            host = (parsed.hostname or "").lower()
            path_low = parsed.path.lower()
            text_low = (a.get_text(" ", strip=True) or "").lower()
            combo = f"{path_low} {text_low}"

            if "news.google.com" in host or any(s in host for s in ("facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com", "whatsapp.com", "t.me", "linkedin.com")):
                continue

            if path_low.endswith(".pdf"):
                if any(sw in combo for sw in skip_words):
                    continue
                score = 0
                if any(h in host for h in official_hosts):
                    score += 10
                if any(gw in combo for gw in good_pdf_words):
                    score += 5
                if "pdf" in text_low or "download" in text_low or "notification" in text_low:
                    score += 3
                pdf_candidates.append((score, href))
            elif any(h in host for h in official_hosts):
                score = 1
                if any(w in combo for w in ("apply", "recruit", "career", "notif", "register", "portal")):
                    score += 4
                official_candidates.append((score, href))

        if pdf_candidates:
            pdf_candidates.sort(key=lambda x: x[0], reverse=True)
            result["notification_pdf_url"] = pdf_candidates[0][1]
            if PdfReader is not None:
                try:
                    pr = requests.get(result["notification_pdf_url"], headers=browser_headers, timeout=10)
                    if pr.ok and pr.content[:4] == b"%PDF":
                        reader = PdfReader(io.BytesIO(pr.content))
                        ptxt = " ".join((p.extract_text() or "") for p in reader.pages[:4])[:6000]
                        result["raw_text"] = (ptxt + "\n" + result.get("raw_text", ""))[:8000]
                        pdf_fields = _extract_fields_from_text(ptxt, title=title)
                        result["fields"].update(pdf_fields)
                except Exception:
                    pass
        if official_candidates:
            official_candidates.sort(key=lambda x: x[0], reverse=True)
            result["apply_url"] = official_candidates[0][1]
    except Exception:
        return result
    return result


def slugify(text: str, max_len: int = 70) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text).strip("-")
    return (text[:max_len].rstrip("-")) or "job-notification"


def extract_date_label(title: str) -> str:
    """Extracts a real date/month/year label written in the headline, or empty string."""
    m = re.search(
        r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+202[67])\b",
        title,
        re.IGNORECASE,
    )
    if m:
        return m.group(1)
    m = re.search(
        r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2}(?:,?\s*202[67])?)\b",
        title,
        re.IGNORECASE,
    )
    if m:
        return m.group(1)
    m = re.search(
        r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+202[67])\b",
        title,
        re.IGNORECASE,
    )
    if m:
        return m.group(1)
    if "2027" in title and any(k in title.lower() for k in ("upcoming", "expected", "calendar", "soon", "plan")):
        return "2027 (Expected)"
    return ""


def infer_is_upcoming(title: str, summary: str = "", vacancies: str = "", last_date: str = "", category: str = "") -> bool:
    """
    True ONLY for genuine future / not-yet-released notifications or exam calendars.
    Excludes released/closing notifications, results, admit cards, and political/opinion news.
    """
    if category in ("Results", "Admit Card", "Answer Key", "Syllabus"):
        return False
    t = title.lower()
    excluded = (
        "notification out", "notification released", "released for", "out for",
        "apply online", "registration open", "link active", "apply before",
        "closes today", "last chance", "last date to apply", "ends today", "extended",
        "result", "merit list", "cutoff", "cut off", "score card", "scorecard",
        "answer key", "admit card", "hall ticket", "call letter", "city intimation",
        "scam", "protest", "strike", "controversy", "resign", "passing",
        "quota", "bill:", "local jobs bill", "proposes", "rules:", "finalises",
        "highlights more than", "what athletes", "shortage", "under scanner", "minister",
        "revises recruitment rules", "paused", "may be paused", "put fresh hiring on hold",
        "steps down", "row:", "hurdles",
    )
    if any(b in t for b in excluded):
        return False
    upcoming_signals = (
        "upcoming", "expected", "notification soon", "soon?", "to be released",
        "to be announced", "shortly", "approved", "aims to", "fast-track",
        "may release", "likely to", "next month", "tentative", "activates",
        "exam calendar", "calendar 2027", "recruitment soon", "not yet",
    )
    hay = f"{title} {vacancies} {last_date}".lower()
    return any(k in hay for k in upcoming_signals)


def infer_category(title: str, default_cat: str) -> str:
    t = title.lower()
    if any(k in t for k in ("admit card", "hall ticket", "call letter", "city intimation")):
        return "Admit Card"
    if any(k in t for k in ("result", "merit list", "selection list", "score card", "scorecard", "cutoff", "cut off")):
        return "Results"
    if any(k in t for k in ("answer key", "key answer", "response sheet")):
        return "Answer Key"
    if "syllabus" in t or "exam pattern" in t:
        return "Syllabus"
    if any(k in t for k in ("railway", "rrb", "rrc", "swr", "south western railway")):
        return "Railway"
    if any(k in t for k in ("postal", "gds", "india post")):
        return "Postal"
    if any(k in t for k in ("bank", "ibps", "sbi", "rbi", "nabard", "dcc bank", "apex bank", "canara bank", "karnataka bank", "grameena bank", "cooperative bank")):
        return "Bank"
    if any(k in t for k in ("police", "ksp", "ksfes", "psi", "constable", "warder", "excise")):
        return "Police"
    if any(k in t for k in ("teacher", "kset", "tet", "ctet", "lecturer", "professor", "gpstr", "hstr", "pstr", "kgbv")):
        return "Teacher"
    if any(k in t for k in ("kea", "kset", "pgcet", "kcet")):
        return "KEA"
    if any(k in t for k in ("kpsc", "kas", "fda", "sda")):
        return "KPSC"
    if any(k in t for k in ("upcoming", "expected", "shortly")):
        return "Upcoming Jobs"
    if any(k in t for k in ("health", "nhm", "dhfws", "forest", "rdpr", "pdo", "anganwadi", "wcd", "kptcl", "bescom", "hescom", "gescom", "mescom", "ksrtc", "bmtc", "nwkrtc", "kkrtc", "bbmp", "pwd", "high court", "district court", "village accountant", "dc office", "deputy commissioner", "tahsildar", "zilla panchayat", "taluk panchayat", "gram panchayat", "bill collector", "gram sahayak", "kmf", "bmrcl", "bda", "bwssb", "kuwsdb", "kpcl", "kiadb", "university", "municipality", "city corporation", "town municipal", "social welfare", "bcwd", "agriculture", "horticulture", "animal husbandry")):
        return "Karnataka Jobs"
    return default_cat


def infer_org(title: str) -> str:
    t = title.upper()
    mapping = [
        ("KPSC", "Karnataka Public Service Commission (KPSC)"),
        ("KEA", "Karnataka Examinations Authority (KEA)"),
        ("KSET", "Karnataka Examinations Authority (KEA)"),
        ("KSP", "Karnataka State Police (KSP)"),
        ("KPTCL", "Karnataka Power Transmission Corporation (KPTCL)"),
        ("BESCOM", "Bangalore Electricity Supply Company (BESCOM)"),
        ("HESCOM", "Hubli Electricity Supply Company (HESCOM)"),
        ("GESCOM", "Gulbarga Electricity Supply Company (GESCOM)"),
        ("MESCOM", "Mangalore Electricity Supply Company (MESCOM)"),
        ("KSRTC", "Karnataka State Road Transport Corporation (KSRTC)"),
        ("BMTC", "Bengaluru Metropolitan Transport Corporation (BMTC)"),
        ("NWKRTC", "North Western Karnataka Road Transport (NWKRTC)"),
        ("KKRTC", "Kalyana Karnataka Road Transport (KKRTC)"),
        ("HIGH COURT", "High Court of Karnataka"),
        ("DISTRICT COURT", "Karnataka District Judiciary"),
        ("DC OFFICE", "District Deputy Commissioner (DC) Office, Karnataka"),
        ("DEPUTY COMMISSIONER", "District Deputy Commissioner (DC) Office, Karnataka"),
        ("TAHSILDAR", "Taluk / Tahsildar Office, Karnataka"),
        ("ZILLA PANCHAYAT", "Karnataka Zilla Panchayat"),
        ("TALUK PANCHAYAT", "Karnataka Taluk Panchayat"),
        ("GRAM PANCHAYAT", "Karnataka Gram Panchayat (RDPR)"),
        ("BILL COLLECTOR", "Karnataka Gram Panchayat (RDPR)"),
        ("APEX BANK", "Karnataka State Cooperative Apex Bank"),
        ("DCC BANK", "Karnataka District Central Cooperative (DCC) Bank"),
        ("KARNATAKA GRAMEENA BANK", "Karnataka Grameena Bank (KGB)"),
        ("KARNATAKA BANK", "Karnataka Bank"),
        ("CANARA BANK", "Canara Bank"),
        ("NABARD", "NABARD"),
        ("HAL", "Hindustan Aeronautics Limited (HAL)"),
        ("BEL", "Bharat Electronics Limited (BEL)"),
        ("BEML", "Bharat Earth Movers Limited (BEML)"),
        ("BHEL", "Bharat Heavy Electricals Limited (BHEL)"),
        ("BSNL", "Bharat Sanchar Nigam Limited (BSNL)"),
        ("NTPC", "NTPC Limited"),
        ("ESIC", "Employees' State Insurance Corporation (ESIC)"),
        ("EPFO", "Employees' Provident Fund Organisation (EPFO)"),
        ("AIIMS", "All India Institute of Medical Sciences (AIIMS)"),
        ("KSFES", "Karnataka State Fire & Emergency Services (KSFES)"),
        ("KMF", "Karnataka Milk Federation (KMF)"),
        ("BMRCL", "Bengaluru Metro Rail Corporation (BMRCL)"),
        ("BDA", "Bangalore Development Authority (BDA)"),
        ("BWSSB", "Bangalore Water Supply & Sewerage Board (BWSSB)"),
        ("KPCL", "Karnataka Power Corporation Limited (KPCL)"),
        ("KIADB", "Karnataka Industrial Areas Development Board (KIADB)"),
        ("BBMP", "Bruhat Bengaluru Mahanagara Palike (BBMP)"),
        ("NHM", "National Health Mission (NHM) Karnataka"),
        ("DHFWS", "Health & Family Welfare Services, Karnataka"),
        ("HEALTH", "Karnataka Health & Family Welfare Department"),
        ("FOREST", "Karnataka Forest Department"),
        ("RDPR", "Karnataka RDPR / Panchayat Raj Department"),
        ("PDO", "Karnataka RDPR / Panchayat Raj Department"),
        ("ANGANWADI", "Women & Child Development (WCD) Karnataka"),
        ("WCD", "Women & Child Development (WCD) Karnataka"),
        ("REVENUE", "Karnataka Revenue Department"),
        ("VILLAGE ACCOUNTANT", "Karnataka Revenue Department"),
        ("PWD", "Public Works Department (PWD), Karnataka"),
        ("RRB", "Railway Recruitment Board (RRB)"),
        ("RRC", "Railway Recruitment Cell (RRC)"),
        ("SOUTH WESTERN RAILWAY", "South Western Railway (SWR)"),
        ("SSC", "Staff Selection Commission (SSC)"),
        ("UPSC", "Union Public Service Commission (UPSC)"),
        ("DRDO", "Defence Research & Development Org (DRDO)"),
        ("ISRO", "Indian Space Research Organisation (ISRO)"),
        ("IBPS", "Institute of Banking Personnel Selection (IBPS)"),
        ("SBI", "State Bank of India (SBI)"),
        ("RBI", "Reserve Bank of India (RBI)"),
        ("POST", "India Post"),
        ("GDS", "India Post (GDS)"),
        ("EDUCATION", "Karnataka Education Department"),
    ]
    for key, val in mapping:
        # Whole-word match prevents false hits like "POST" inside "POSTS" or "SSC" inside "UPESSC"
        if re.search(rf"\b{re.escape(key)}\b", t):
            return val
    return "Government of Karnataka / Central Govt"


def infer_education(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ("10th", "sslc", "matric")):
        return "10th / SSLC"
    if any(k in t for k in ("12th", "puc", "inter")):
        return "12th / PUC"
    if "iti" in t:
        return "ITI"
    if "diploma" in t:
        return "Diploma"
    if any(k in t for k in ("b.tech", "b.e", "engineer")):
        return "B.E / B.Tech"
    if any(k in t for k in ("teacher", "b.ed", "kset", "professor", "lecturer")):
        return "Degree / PG / B.Ed"
    if any(k in t for k in ("graduate", "degree", "any degree")):
        return "Any Degree"
    return "As per official notification"


def clean_title(raw: str) -> str:
    # Remove trailing " - Source Name" from Google News RSS titles
    parts = raw.rsplit(" - ", 1)
    title = parts[0].strip() if len(parts) == 2 and len(parts[1]) < 40 else raw.strip()
    return re.sub(r"\s+", " ", title)


def generate_banner_svg(job: dict[str, Any]) -> str:
    """Generates a clean, original, royalty-free SVG thumbnail banner per job."""
    cat = job.get("category", "Karnataka Jobs")
    org = job.get("organization", "Government Recruitment Board")
    title = job.get("title", "Job Notification")
    state = job.get("state", "Karnataka")
    posted = job.get("posted_date", "")

    palettes = {
        "Upcoming Jobs": ("#0c4a6e", "#0284c7", "#facc15"),
        "Teacher": ("#0f172a", "#1d4ed8", "#f59e0b"),
        "KEA": ("#1e3a8a", "#0284c7", "#fbbf24"),
        "KPSC": ("#0f172a", "#0369a1", "#fb923c"),
        "Karnataka Jobs": ("#0f172a", "#047857", "#fcd34d"),
        "Railway": ("#1e293b", "#0f766e", "#fcd34d"),
        "Police": ("#0f172a", "#b91c1c", "#fbbf24"),
        "Admit Card": ("#1e1b4b", "#c2410c", "#fde047"),
        "Results": ("#1e1b4b", "#6d28d9", "#fb923c"),
        "Bank": ("#0f172a", "#15803d", "#fcd34d"),
        "Postal": ("#7f1d1d", "#dc2626", "#fde047"),
    }
    c1, c2, acc = palettes.get(cat, ("#0f172a", "#1d4ed8", "#fb923c"))

    # Simple 2-line wrap for title
    words = title.split()
    line1, line2 = "", ""
    for w in words:
        if len(line1) + len(w) + 1 <= 46:
            line1 = (line1 + " " + w).strip()
        else:
            line2 = (line2 + " " + w).strip()
    if len(line2) > 48:
        line2 = line2[:45].rstrip() + "..."

    t1 = html.escape(line1)
    t2 = html.escape(line2)
    cat_e = html.escape(cat.upper())
    org_e = html.escape(org[:55])
    meta_e = html.escape(f"{state}  •  Posted: {posted}")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 420" width="1200" height="420">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="100%" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="420" fill="url(#bg)"/>
  <circle cx="1080" cy="70" r="140" fill="{acc}" opacity="0.14"/>
  <circle cx="1140" cy="360" r="190" fill="#ffffff" opacity="0.06"/>
  <rect x="64" y="54" width="190" height="42" rx="21" fill="{acc}"/>
  <text x="159" y="82" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="20" font-weight="800" fill="#0f172a">{cat_e}</text>
  <text x="64" y="156" font-family="Segoe UI, Arial, sans-serif" font-size="40" font-weight="800" fill="#ffffff">{t1}</text>
  <text x="64" y="210" font-family="Segoe UI, Arial, sans-serif" font-size="38" font-weight="800" fill="#e2e8f0">{t2}</text>
  <text x="64" y="280" font-family="Segoe UI, Arial, sans-serif" font-size="24" font-weight="600" fill="#fcd34d">{org_e}</text>
  <line x1="64" y1="316" x2="1136" y2="316" stroke="#ffffff" stroke-opacity="0.22" stroke-width="2"/>
  <text x="64" y="362" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="700" fill="#f8fafc">Karnataka Jobs Hub  |  ಉದ್ಯೋಗ ಕೇಂದ್ರ</text>
  <text x="1136" y="362" text-anchor="end" font-family="Segoe UI, Arial, sans-serif" font-size="20" fill="#cbd5e1">{meta_e}</text>
</svg>
"""


def official_portal_url(org: str, category: str, title: str) -> str:
    """Returns the verified official recruitment portal for a board/department."""
    hay = f"{org} {category} {title}".lower()
    portals = [
        ("kea", "https://cetonline.karnataka.gov.in/kea/"),
        ("kset", "https://cetonline.karnataka.gov.in/kea/"),
        ("karnataka examinations authority", "https://cetonline.karnataka.gov.in/kea/"),
        ("kpsc", "https://kpsc.kar.nic.in/"),
        ("ksfes", "https://ksfes.karnataka.gov.in/"),
        ("ksp", "https://recruitment.ksp.gov.in/"),
        ("police", "https://recruitment.ksp.gov.in/"),
        ("school education", "https://schooleducation.karnataka.gov.in/"),
        ("teacher", "https://schooleducation.karnataka.gov.in/"),
        ("gpstr", "https://schooleducation.karnataka.gov.in/"),
        ("hstr", "https://schooleducation.karnataka.gov.in/"),
        ("nhm", "https://karunadu.karnataka.gov.in/hfw/nhm/"),
        ("dhfws", "https://karunadu.karnataka.gov.in/hfw/"),
        ("health", "https://karunadu.karnataka.gov.in/hfw/"),
        ("forest", "https://aranya.gov.in/"),
        ("kfd", "https://aranya.gov.in/"),
        ("rdpr", "https://rdpr.karnataka.gov.in/"),
        ("gram panchayat", "https://rdpr.karnataka.gov.in/"),
        ("zilla panchayat", "https://rdpr.karnataka.gov.in/"),
        ("taluk panchayat", "https://rdpr.karnataka.gov.in/"),
        ("anganwadi", "https://anganwadirecruit.kar.nic.in/"),
        ("wcd", "https://dwcd.karnataka.gov.in/"),
        ("kptcl", "https://kptcl.karnataka.gov.in/"),
        ("bescom", "https://bescom.karnataka.gov.in/"),
        ("hescom", "https://hescom.karnataka.gov.in/"),
        ("gescom", "https://gescom.karnataka.gov.in/"),
        ("mescom", "https://mescom.karnataka.gov.in/"),
        ("ksrtc", "https://ksrtc.in/"),
        ("bmtc", "https://mybmtc.karnataka.gov.in/"),
        ("bmrcl", "https://english.bmrc.co.in/"),
        ("namma metro", "https://english.bmrc.co.in/"),
        ("high court", "https://karnatakajudiciary.kar.nic.in/"),
        ("district court", "https://districts.ecourts.gov.in/karnataka"),
        ("bbmp", "https://bbmp.gov.in/"),
        ("bda", "https://bdabangalore.org/"),
        ("bwssb", "https://bwssb.karnataka.gov.in/"),
        ("kpcl", "https://kpcl.karnataka.gov.in/"),
        ("kmf", "https://www.kmfnandini.coop/"),
        ("revenue", "https://landrecords.karnataka.gov.in/"),
        ("rrb", "https://www.rrbbnc.gov.in/"),
        ("railway", "https://www.rrbbnc.gov.in/"),
        ("rrc", "https://www.rrchubli.in/"),
        ("ssc", "https://ssc.gov.in/"),
        ("upsc", "https://upsconline.nic.in/"),
        ("india post", "https://indiapostgdsonline.gov.in/"),
        ("gds", "https://indiapostgdsonline.gov.in/"),
        ("ibps", "https://www.ibps.in/"),
        ("sbi", "https://sbi.co.in/web/careers"),
        ("rbi", "https://opportunities.rbi.org.in/"),
        ("nabard", "https://www.nabard.org/careers-notices1.aspx"),
        ("canara bank", "https://canarabank.com/pages/Recruitment"),
        ("karnataka bank", "https://karnatakabank.com/careers"),
        ("hal", "https://hal-india.co.in/Career_Details"),
        ("bel", "https://bel-india.in/careers/"),
        ("beml", "https://www.bemlindia.in/current-recruitment/"),
        ("bhel", "https://careers.bhel.in/"),
        ("isro", "https://www.isro.gov.in/Careers.html"),
        ("drdo", "https://www.drdo.gov.in/drdo/careers"),
        ("esic", "https://www.esic.gov.in/recruitments"),
        ("epfo", "https://www.epfindia.gov.in/"),
        ("crpf", "https://rect.crpf.gov.in/"),
        ("bsf", "https://rectt.bsf.gov.in/"),
        ("cisf", "https://cisfrectt.cisf.gov.in/"),
    ]
    for key, url in portals:
        if key in hay:
            return url
    return "https://karnataka.gov.in/"


def build_article_html(job: dict[str, Any], site_url: str) -> str:
    title_esc = html.escape(job["title"])
    org_esc = html.escape(job.get("organization", "Government Recruitment Board"))
    cat_esc = html.escape(job.get("category", "Karnataka Jobs"))
    state_esc = html.escape(job.get("state", "Karnataka"))
    edu_esc = html.escape(job.get("education", "As per official notification"))
    vac_esc = html.escape(str(job.get("vacancies", "Check Notification")))
    posted_esc = html.escape(job.get("posted_date", ""))
    last_date_esc = html.escape(job.get("last_date", "Check Official Notice"))
    summary_esc = html.escape(job.get("summary", ""))
    kn_summary = (job.get("kannada_summary") or "").strip()
    kn_summary_block = (
        f'\n      <div style="background:#f0f7ff;border-left:4px solid #0b4f8c;padding:12px 14px;border-radius:8px;margin:10px 0 14px;">'
        f'<strong>ಕನ್ನಡ ಸಾರಾಂಶ (Quick Summary):</strong> {html.escape(kn_summary)}</div>'
        if kn_summary
        else ""
    )
    breakdown_rows = ""
    if isinstance(job.get("post_breakdown"), list) and job["post_breakdown"]:
        rows_html = "\n".join(
            f"            <tr><td>{html.escape(str(r[0]))}</td><td><strong>{html.escape(str(r[1]))}</strong></td><td>{html.escape(str(r[2]))}</td></tr>"
            for r in job["post_breakdown"]
            if isinstance(r, (list, tuple)) and len(r) >= 3
        )
        if rows_html:
            breakdown_rows = (
                '\n      <h2>Post-wise Vacancy Breakdown / ಹುದ್ದೆಗಳ ವಿವರ</h2>\n'
                '      <div class="table-wrap">\n'
                '        <table class="structured-table">\n'
                '          <thead><tr><th>Post Name</th><th>Vacancies</th><th>Qualification</th></tr></thead>\n'
                f'          <tbody>\n{rows_html}\n          </tbody>\n'
                '        </table>\n'
                '      </div>'
            )
    custom_steps = job.get("how_to_apply_steps")
    if isinstance(custom_steps, list) and custom_steps:
        how_to_apply_items = "\n".join(f"        <li>{html.escape(str(s))}</li>" for s in custom_steps)
    else:
        how_to_apply_items = (
            "        <li>Click <strong>Official Notification PDF / Notice</strong> below to check full eligibility, age limit, and syllabus details.</li>\n"
            "        <li>Click <strong>Apply Online</strong> to open the official recruitment portal.</li>\n"
            "        <li>Complete online registration, upload required documents, and pay the applicable fee before the last date.</li>\n"
            "        <li>Save or print a copy of your submitted application form for future reference.</li>"
        )
    pay_esc = html.escape(job.get("pay_scale", "As per official notification"))
    age_esc = html.escape(job.get("age_limit", "Check Official Notification"))
    sel_esc = html.escape(job.get("selection_process", "As per official board rules"))
    raw_official = (job.get("official_url") or "").strip()
    is_news_redirect = (not raw_official) or ("news.google.com" in raw_official) or (raw_official == "#")
    portal_url = official_portal_url(
        job.get("organization", ""),
        job.get("category", ""),
        job.get("title", ""),
    ) if is_news_redirect else raw_official

    raw_apply = (job.get("apply_url") or "").strip()
    apply_url = raw_apply if (raw_apply and "news.google.com" not in raw_apply and raw_apply != "#") else portal_url

    raw_pdf = (job.get("notification_pdf_url") or "").strip()
    has_direct_pdf = bool(raw_pdf and raw_pdf.lower().split("?")[0].endswith(".pdf") and "news.google.com" not in raw_pdf)
    pdf_url = raw_pdf if has_direct_pdf else portal_url

    link_esc = html.escape(portal_url)
    apply_esc = html.escape(apply_url)
    pdf_esc = html.escape(pdf_url)
    news_source_row = ""
    slug = job["slug"]
    canonical = f"{site_url}/jobs/{slug}.html"
    og_img_ext = "png" if (IMAGES_DIR / f"{slug}.png").exists() else "svg"
    upcoming_badge = '<span class="badge badge-upcoming">Upcoming</span>' if job.get("is_upcoming") else ""

    dates_list = job.get("important_dates") or [
        ["Notification Posted", posted_esc],
        ["Last Date to Apply", last_date_esc],
        ["Exam / Admit Card Date", "Check Official Notification"],
    ]
    dates_rows = "\n".join(
        f"            <tr><td>{html.escape(str(ev))}</td><td><strong>{html.escape(str(dt_val))}</strong></td></tr>"
        for ev, dt_val in dates_list
    )

    fees_list = job.get("application_fee") or [
        ["General / OBC", "Check Official Notification PDF"],
        ["SC / ST / Cat-1 / PwD", "Check Official Notification PDF"],
        ["Payment Mode", "Online / As specified in notice"],
    ]
    fee_rows = "\n".join(
        f"            <tr><td>{html.escape(str(cat_lbl))}</td><td>{html.escape(str(fee_val))}</td></tr>"
        for cat_lbl, fee_val in fees_list
    )

    notification_pdf_row = (
        f'\n            <tr>\n              <td><strong>Official Notification PDF</strong></td>\n'
        f'              <td><a class="link-pill link-pill-red" href="{pdf_esc}" target="_blank" rel="noopener noreferrer nofollow">Download Notification PDF &rarr;</a></td>\n            </tr>'
        if has_direct_pdf
        else f'\n            <tr>\n              <td><strong>Official Notification / Notice</strong></td>\n'
        f'              <td><a class="link-pill link-pill-red" href="{link_esc}" target="_blank" rel="noopener noreferrer nofollow">Check Official Notice &rarr;</a></td>\n            </tr>'
    )
    cat_low = job.get("category", "").lower()
    if cat_low == "admit card":
        primary_action_label = "Download Admit Card"
        primary_btn_text = "Download Admit Card &rarr;"
    elif cat_low == "results":
        primary_action_label = "Check Result / Merit List"
        primary_btn_text = "Check Result &rarr;"
    elif cat_low == "answer key":
        primary_action_label = "Download Answer Key"
        primary_btn_text = "Check Answer Key &rarr;"
    else:
        primary_action_label = "Apply Online"
        primary_btn_text = "Click Here &rarr;"

    if cat_low in ("railway", "central board", "central jobs", "bank", "postal"):
        mock_anchor = "rrb-ssc-maths-reasoning"
        mock_label = "Railway RRB / SSC Maths & Reasoning Mock"
    elif cat_low in ("police", "kea"):
        mock_anchor = "ksp-police-kea-gk"
        mock_label = "Karnataka Police & KEA GK Mock"
    else:
        mock_anchor = "kpsc-fda-sda-gs"
        mock_label = "KPSC FDA / SDA / KAS Mini Mock"

    study_pdf_item = (
        f'<li><a href="{pdf_esc}" target="_blank" rel="noopener noreferrer nofollow"><strong>Official Notification / Exam Details PDF</strong></a> (direct download)</li>'
        if has_direct_pdf
        else f'<li><a href="{link_esc}" target="_blank" rel="noopener noreferrer nofollow"><strong>Official Recruitment Portal / Notice</strong></a> (verify official PDF &amp; syllabus)</li>'
    )

    faq_items = [
        (
            f"What is the recruitment board for {job['title']}?",
            f"This notification is published by {job.get('organization', 'the concerned recruitment board')}. Always verify final corrigenda on the official portal.",
        ),
        (
            "What is the required educational qualification / ವಿದ್ಯಾರ್ಹತೆ?",
            f"Qualification listed: {job.get('education', 'Check Official Notification')}. Candidates should hold the degree/diploma/certificate from a recognized board or university as on the cutoff date.",
        ),
        (
            "How many total vacancies are announced / ಒಟ್ಟು ಹುದ್ದೆಗಳು ಎಷ್ಟು?",
            f"Vacancies mentioned: {job.get('vacancies', 'Check Notification')}. Category-wise and post-wise reservation breakups are detailed in the official notification PDF.",
        ),
        (
            "What is the age limit and age relaxation / ವಯೋಮಿತಿ ಮತ್ತು ಸಡಿಲಿಕೆ?",
            f"Age limit: {job.get('age_limit', 'Check Official Notification')}. Standard government relaxation applies (+5 years for SC/ST/Cat-1, +3 years for OBC/2A/2B/3A/3B, and +10 years for PwD candidates as per rules).",
        ),
        (
            "What is the salary / pay scale / ವೇತನ ಶ್ರೇಣಿ ಎಷ್ಟು?",
            f"Pay scale: {job.get('pay_scale', 'As per official notification')}, plus applicable allowances (DA, HRA, TA/medical) as per board norms.",
        ),
        (
            "What is the selection process / ಆಯ್ಕೆ ವಿಧಾನ ಹೇಗಿರುತ್ತದೆ?",
            f"Selection stages: {job.get('selection_process', 'As per official board rules')} (followed by document verification and medical fitness check where applicable).",
        ),
        (
            "What is the application fee and payment mode?",
            "Check the Application Fee table above for General/OBC vs SC/ST/Cat-1/PwD categories. Payment is accepted online via UPI, Debit/Credit Card, or Net Banking unless specified otherwise.",
        ),
        (
            "What documents are required while applying?",
            "Keep your SSLC/PUC/Degree marks cards, caste/income/371(J) certificate (if applicable), Aadhaar/Photo ID, passport-size photo, and scanned signature ready.",
        ),
        (
            "What is the last date to apply / ಕೊನೆಯ ದಿನಾಂಕ?",
            f"Last date shown: {job.get('last_date', 'Check Official Notice')}. Submit your application early to avoid last-day server congestion.",
        ),
        (
            "Where can I get free mock tests and previous papers for this exam?",
            "Use our free bilingual Daily Quiz, category-matched timed Mock Tests, and Previous Year Question Papers linked in the Study Materials section above.",
        ),
    ]
    faq_html = "\n".join(
        f'        <div class="card" style="padding:10px 12px;margin-bottom:8px;"><strong>Q: {html.escape(q)}</strong><p style="margin:4px 0 0;font-size:0.9rem;color:#334155;">{html.escape(a)}</p></div>'
        for q, a in faq_items
    )

    cat_url = f"{site_url}/category.html?cat={html.escape(job.get('category', 'Karnataka Jobs').replace(' ', '+'))}"
    img_url = f"{site_url}/images/{slug}.{og_img_ext}"
    ld_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "Article",
                    "headline": job["title"],
                    "description": job.get("summary", ""),
                    "image": [img_url],
                    "articleSection": job.get("category", "Karnataka Jobs"),
                    "inLanguage": "en-IN",
                    "datePublished": job.get("posted_date", ""),
                    "dateModified": job.get("posted_date", ""),
                    "author": {"@type": "Organization", "name": "Karnataka Jobs Hub", "url": f"{site_url}/"},
                    "publisher": {
                        "@type": "Organization",
                        "name": "Karnataka Jobs Hub",
                        "url": f"{site_url}/",
                        "logo": {
                            "@type": "ImageObject",
                            "url": f"{site_url}/images/kjh-icon.png",
                        },
                    },
                    "mainEntityOfPage": canonical,
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{site_url}/"},
                        {"@type": "ListItem", "position": 2, "name": job.get("category", "Karnataka Jobs"), "item": cat_url},
                        {"@type": "ListItem", "position": 3, "name": job["title"], "item": canonical},
                    ],
                },
                {
                    "@type": "FAQPage",
                    "mainEntity": [
                        {
                            "@type": "Question",
                            "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a},
                        }
                        for q, a in faq_items
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title_esc} | Karnataka Jobs Hub</title>
  <meta name="description" content="{summary_esc}" />
  <meta name="robots" content="index, follow, max-image-preview:large" />
  <link rel="canonical" href="{canonical}" />
  <meta property="og:site_name" content="Karnataka Jobs Hub (ಉದ್ಯೋಗ ಕೇಂದ್ರ)" />
  <meta property="og:title" content="{title_esc}" />
  <meta property="og:description" content="{summary_esc}" />
  <meta property="og:type" content="article" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:image" content="{img_url}" />
  <meta property="og:locale" content="en_IN" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{title_esc}" />
  <meta name="twitter:description" content="{summary_esc}" />
  <meta name="twitter:image" content="{img_url}" />
  <link rel="icon" type="image/png" href="../images/kjh-icon.png" />
  <link rel="apple-touch-icon" href="../images/kjh-icon.png" />
  <link rel="stylesheet" href="../css/style.css?v=20261231b" />
  <script type="application/ld+json">{ld_json}</script>
</head>
<body>
  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="/" aria-label="Karnataka Jobs Hub - ಉದ್ಯೋಗ ಕೇಂದ್ರ">
        <img class="brand-emblem" src="../images/kjh-icon.png" alt="Karnataka Jobs Hub logo" width="40" height="40" />
        <span class="brand-static">Karnataka</span>
        <span class="studio-scroller" aria-hidden="true">
          <span class="studio-track">
            <span>Jobs Hub</span>
            <span class="kn-text">ಉದ್ಯೋಗ ಕೇಂದ್ರ</span>
            <span aria-hidden="true">Jobs Hub</span>
          </span>
        </span>
      </a>
      <nav class="main-nav" aria-label="Main Navigation">
        <a href="/">Home</a>
        <a href="../category.html?cat=All">All Jobs</a>
        <a href="/karnataka-jobs">Karnataka Jobs</a>
        <a href="/kea">KEA</a>
        <a href="/kpsc">KPSC</a>
        <a href="/central-govt">Central Govt</a>
        <a href="/railway">Railway Jobs</a>
        <a href="/admit-cards">Admit Card</a>
        <a href="/results">Results</a>
        <a href="/upcoming-jobs">Upcoming Jobs</a>
        <a href="/daily-quiz">Daily Quiz</a>
        <a href="/mock-tests">Mock Tests</a>
        <a href="/current-affairs">Current Affairs</a>
      </nav>
    </div>
  </header>

  <main class="container page-grid">
    <article class="card article-card">
      <nav class="breadcrumb" aria-label="Breadcrumb">
        <a href="/">Home</a> &raquo;
        <a href="../category.html?cat={html.escape(job.get('category', 'Karnataka Jobs').replace(' ', '+'))}">{cat_esc}</a> &raquo;
        <span>Details</span>
      </nav>

      <div class="article-badges">
        <span class="badge badge-primary">{cat_esc}</span>
        {upcoming_badge}
        <span class="badge badge-state">{state_esc}</span>
        <span class="badge badge-date">Posted: {posted_esc}</span>
      </div>

      <h1>{title_esc}</h1>
      <img class="article-banner" src="../images/{slug}.svg" alt="{title_esc}" loading="lazy" />
      <p class="article-lead">{summary_esc}</p>{kn_summary_block}

      <div class="ad-slot" data-ad-slot="inArticleTop"></div>

      <nav class="pill-bar" style="justify-content:flex-start;margin:12px 0 14px;" aria-label="Jump to Section">
        <a class="pill" style="background:#0b4f8c;color:#fff;border-color:#0b4f8c;" href="#important-links">Important Links / PDF</a>
        <a class="pill" href="#overview">At a Glance</a>
        <a class="pill" href="#eligibility">Eligibility &amp; Age</a>
        <a class="pill" href="#pay-scale">Pay &amp; Allowances</a>
        <a class="pill" href="#dates">Dates</a>
        <a class="pill" href="#fee">Application Fee</a>
        <a class="pill" href="#how-to-apply">How to Apply</a>
        <a class="pill" href="#study-prep">Study Materials</a>
        <a class="pill" href="#faq">FAQs (10)</a>
      </nav>

      <h2 id="overview">{org_esc} Recruitment at a Glance / ಪ್ರಮುಖ ವಿವರಗಳು</h2>
      <div class="table-wrap">
        <table class="info-table">
          <tbody>
            <tr><th>Recruitment Board / Organization</th><td>{org_esc}</td></tr>
            <tr><th>Category</th><td>{cat_esc}</td></tr>
            <tr><th>Job Location</th><td>{state_esc}</td></tr>
            <tr><th>Qualification Required</th><td>{edu_esc}</td></tr>
            <tr><th>Total Vacancies</th><td>{vac_esc}</td></tr>
            <tr><th>Pay Scale / Salary</th><td>{pay_esc}</td></tr>
            <tr><th>Age Limit</th><td>{age_esc}</td></tr>
            <tr><th>Selection Process</th><td>{sel_esc}</td></tr>
            <tr><th>Posted Date</th><td>{posted_esc}</td></tr>
            <tr><th>Last Date to Apply</th><td><strong>{last_date_esc}</strong></td></tr>
          </tbody>
        </table>
      </div>

{breakdown_rows}

      <h2 id="eligibility">Who Can Apply? Eligibility &amp; Age Relaxation / ಅರ್ಹತೆ ಮತ್ತು ವಯೋಮಿತಿ</h2>
      <div class="table-wrap">
        <table class="structured-table">
          <thead>
            <tr><th>Criterion</th><th>Requirement / Details</th></tr>
          </thead>
          <tbody>
            <tr><td><strong>Nationality</strong></td><td>Indian Citizen (Karnataka domicile / 371(J) rules apply for state reservation posts)</td></tr>
            <tr><td><strong>Educational Qualification</strong></td><td>{edu_esc} from a recognized Board / University</td></tr>
            <tr><td><strong>Age Limit</strong></td><td>{age_esc}</td></tr>
            <tr><td><strong>SC / ST / Cat-1 Relaxation</strong></td><td>Up to +5 years upper age relaxation as per Government norms</td></tr>
            <tr><td><strong>OBC / 2A / 2B / 3A / 3B Relaxation</strong></td><td>Up to +3 years upper age relaxation as per Government norms</td></tr>
            <tr><td><strong>PwD / Ex-Servicemen</strong></td><td>Up to +10 years (PwD) / service period + 3 years (Ex-Servicemen)</td></tr>
          </tbody>
        </table>
      </div>

      <h2 id="pay-scale">Pay Scale &amp; Allowances / ವೇತನ ಶ್ರೇಣಿ ಮತ್ತು ಭತ್ಯೆಗಳು</h2>
      <div class="table-wrap">
        <table class="structured-table">
          <thead>
            <tr><th>Pay Component</th><th>Details</th></tr>
          </thead>
          <tbody>
            <tr><td><strong>Basic Pay / Pay Matrix</strong></td><td>{pay_esc}</td></tr>
            <tr><td><strong>Government Allowances</strong></td><td>Dearness Allowance (DA), House Rent Allowance (HRA), Medical &amp; Travel Allowances as per board norms</td></tr>
            <tr><td><strong>Probation &amp; Service</strong></td><td>Standard probation / training period as specified in the recruitment rules</td></tr>
          </tbody>
        </table>
      </div>

      <h2 id="dates">Important Dates / ಪ್ರಮುಖ ದಿನಾಂಕಗಳು</h2>
      <div class="table-wrap">
        <table class="structured-table">
          <thead>
            <tr><th>Events</th><th>Dates</th></tr>
          </thead>
          <tbody>
{dates_rows}
          </tbody>
        </table>
      </div>

      <h2 id="fee">Application Fee / ಅರ್ಜಿ ಶುಲ್ಕ</h2>
      <div class="table-wrap">
        <table class="structured-table">
          <thead>
            <tr><th>Category</th><th>Application Fee</th></tr>
          </thead>
          <tbody>
{fee_rows}
          </tbody>
        </table>
      </div>

      <h2>Selection Process &amp; Preparation Tips / ಆಯ್ಕೆ ಪ್ರಕ್ರಿಯೆ ಮತ್ತು ಸಿದ್ಧತೆ</h2>
      <ul class="steps-list">
        <li><strong>Selection Stages:</strong> {sel_esc} (check the official notice for exact OMR/CBT paper weightage and negative marking).</li>
        <li><strong>Eligibility &amp; Age Relaxation:</strong> Review post-wise qualification ({edu_esc}), age limit ({age_esc}), and Karnataka reservation rules (SC/ST/Cat-1/2A/2B/3A/3B/PwD/Ex-Servicemen/Kalyana-Karnataka) in the official PDF.</li>
        <li><strong>Salary &amp; Allowances:</strong> {pay_esc} (plus applicable DA, HRA, and government allowances as notified).</li>
      </ul>

      <h2>Documents Checklist / ಬೇಕಾಗುವ ದಾಖಲೆಗಳು</h2>
      <ul class="steps-list">
        <li>SSLC / 10th, PUC / 12th, Diploma or Degree marks cards &amp; passing certificates.</li>
        <li>Valid Caste / Income / Rural / Kannada Medium / 371(J) Kalyana-Karnataka certificate (if claiming reservation).</li>
        <li>Recent passport-size photograph, scanned signature, and government photo ID (Aadhaar / Voter ID / PAN).</li>
      </ul>

      <h2>Important Instructions / ಅಭ್ಯರ್ಥಿಗಳಿಗೆ ಪ್ರಮುಖ ಸೂಚನೆಗಳು</h2>
      <ul class="steps-list">
        <li>Verify that your email ID and mobile number remain active until final selection and document verification.</li>
        <li>Ensure scanned photographs, signatures, and category certificates meet the exact KB/pixel limits specified on the portal.</li>
        <li>Applications submitted after the closing date or with incomplete fee payment are rejected automatically.</li>
        <li>Keep checking the official website for corrigenda, exam date changes, hall tickets, and merit lists.</li>
      </ul>

      <h2 id="how-to-apply">How to Apply / ಅರ್ಜಿ ಸಲ್ಲಿಸುವ ವಿಧಾನ</h2>
      <ol class="steps-list">
{how_to_apply_items}
      </ol>

      <div class="ad-slot" data-ad-slot="inArticleMid"></div>

      <section class="cta-box" id="study-prep" aria-label="Study Materials and Practice">
        <h3>Study Materials, PYQs &amp; Free Practice / ಅಧ್ಯಯನ ಸಾಮಗ್ರಿ ಮತ್ತು ಅಭ್ಯಾಸ</h3>
        <ul class="steps-list" style="margin-bottom:12px;">
          {study_pdf_item}
          <li><a href="/source#previous-papers"><strong>Previous Year Question Papers / ಹಿಂದಿನ ಪ್ರಶ್ನೆ ಪತ್ರಿಕೆಗಳು</strong></a> &mdash; official KPSC, KEA, KSP, RRB, SSC &amp; UPSC archives</li>
          <li><a href="/source"><strong>Free Syllabus &amp; Study Material PDFs</strong></a> &mdash; official KTBS, NCERT, DIKSHA &amp; SWAYAM portals</li>
          <li><a href="../mock-tests.html#{mock_anchor}"><strong>{mock_label}</strong></a> &mdash; timed bilingual EN/KN practice</li>
          <li><a href="/daily-quiz"><strong>Today's Daily Quiz (10 Qs)</strong></a> &mdash; Karnataka GK, Current Affairs, Polity &amp; Maths</li>
          <li><a href="/current-affairs"><strong>Current Affairs &amp; Study Guides</strong></a> &mdash; quick revision notes</li>
        </ul>
        <div class="cta-buttons">
          <a class="btn btn-primary" href="../mock-tests.html#{mock_anchor}">Start Mock Test &rarr;</a>
          <a class="btn btn-secondary" href="/source#previous-papers">PYQ Papers</a>
          <a class="btn btn-secondary" href="/daily-quiz">Daily Quiz</a>
          <a class="btn btn-secondary" href="/current-affairs">Current Affairs</a>
        </div>
      </section>

      <h2 id="important-links">Important Links / ಪ್ರಮುಖ ಲಿಂಕ್‌ಗಳು</h2>
      <div class="table-wrap">
        <table class="structured-table">
          <thead>
            <tr><th>Link Description</th><th>Action</th></tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>{primary_action_label}</strong></td>
              <td><a class="link-pill link-pill-blue" href="{apply_esc}" target="_blank" rel="noopener noreferrer nofollow">{primary_btn_text}</a></td>
            </tr>{notification_pdf_row}
            <tr>
              <td><strong>Official Website</strong></td>
              <td><a class="link-pill link-pill-green" href="{link_esc}" target="_blank" rel="noopener noreferrer nofollow">Visit Official Site</a></td>
            </tr>{news_source_row}
            <tr>
              <td><strong>Join WhatsApp Channel</strong></td>
              <td><a class="link-pill link-pill-green" href="https://whatsapp.com/channel/0029VbCE3UF4o7qNvf3mBLOB" target="_blank" rel="noopener noreferrer">Follow for Instant Alerts &rarr;</a></td>
            </tr>
            <tr>
              <td><strong>Share Job Alert</strong></td>
              <td>
                <a class="link-pill link-pill-green" href="https://api.whatsapp.com/send?text={html.escape(job['title'])}%20-%20{canonical}" target="_blank" rel="noopener noreferrer">WhatsApp</a>
                <a class="link-pill link-pill-blue" href="https://t.me/share/url?url={canonical}&amp;text={html.escape(job['title'])}" target="_blank" rel="noopener noreferrer">Telegram</a>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h2 id="faq">Frequently Asked Questions / ಸಾಮಾನ್ಯ ಪ್ರಶ್ನೆಗಳು (FAQ)</h2>
      <div>
{faq_html}
      </div>

      <p class="cta-buttons" style="margin-top:12px;">
        <a class="btn btn-secondary" href="/">&larr; Back to All Jobs</a>
      </p>

      <p class="disclaimer-inline">
        <strong>Note:</strong> Karnataka Jobs Hub publishes independent summaries for informational purposes only. Always confirm dates, vacancies, and eligibility on the official recruitment board website before applying.
      </p>
    </article>

    <aside class="sidebar">
      <div class="ad-slot" data-ad-slot="sidebarRect"></div>
      <div class="card sidebar-card">
        <h3>Job Categories</h3>
        <ul class="sidebar-links">
          <li><a href="../category.html?cat=Upcoming+Jobs">Upcoming Jobs / ಮುಂಬರುವ ಉದ್ಯೋಗಗಳು</a></li>
          <li><a href="../category.html?cat=Karnataka+Jobs">Karnataka State Govt Jobs</a></li>
          <li><a href="../category.html?cat=KEA">KEA Notifications</a></li>
          <li><a href="../category.html?cat=KPSC">KPSC Notifications</a></li>
          <li><a href="../category.html?cat=Central+Board">Central Board Jobs (SSC / UPSC)</a></li>
          <li><a href="../category.html?cat=Railway">Railway Jobs (RRB / RRC)</a></li>
          <li><a href="../category.html?cat=Bank">Banking Jobs (IBPS / SBI)</a></li>
          <li><a href="../category.html?cat=Postal">India Post / GDS Jobs</a></li>
          <li><a href="../category.html?cat=Police">Police Department (KSP)</a></li>
          <li><a href="../category.html?cat=Teacher">Teaching &amp; KSET Jobs</a></li>
          <li><a href="../category.html?cat=Admit+Card">Admit Cards / Hall Tickets</a></li>
          <li><a href="../category.html?cat=Results">Exam Results &amp; Merit Lists</a></li>
        </ul>
      </div>
    </aside>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <p>&copy; 2026 Karnataka Jobs Hub (ಉದ್ಯೋಗ ಕೇಂದ್ರ Jobs Hub). Independent Job Information Portal.</p>
      <div class="footer-links">
        <a href="/">Home</a>
        <a href="/source">Study Materials &amp; PDFs</a>
        <a href="/source#previous-papers">Previous Year Papers</a>
        <a href="../about.html">About Us</a>
        <a href="../contact.html">Contact Us</a>
        <a href="../privacy.html">Privacy Policy</a>
        <a href="../disclaimer.html">Disclaimer</a>
      </div>
    </div>
  </footer>

  <script src="../js/ads-config.js?v=20261235"></script>
  <script src="../js/ads-loader.js?v=20261235"></script>
</body>
</html>
"""


def generate_banner_png(job: dict[str, Any], out_path: Path) -> bool:
    """Generates a Telegram/WhatsApp-ready 1200x630 PNG thumbnail using Pillow if available."""
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return False

    cat = job.get("category", "Karnataka Jobs")
    org = job.get("organization", "Government Recruitment Board")
    title = job.get("title", "Job Notification")
    state = job.get("state", "Karnataka")
    posted = job.get("posted_date", "")

    img = Image.new("RGB", (1200, 630), color=(15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Top accent bar + subtle gradient band
    draw.rectangle([(0, 0), (1200, 14)], fill=(234, 88, 12))
    draw.rectangle([(0, 520), (1200, 630)], fill=(11, 79, 140))

    try:
        font_badge = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
        font_title = ImageFont.truetype("DejaVuSans-Bold.ttf", 44)
        font_sub = ImageFont.truetype("DejaVuSans.ttf", 30)
        font_foot = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
    except Exception:
        font_badge = font_title = font_sub = font_foot = ImageFont.load_default()

    # Category pill
    draw.rounded_rectangle([(60, 56), (340, 112)], radius=24, fill=(251, 146, 60))
    draw.text((88, 69), cat.upper()[:16], font=font_badge, fill=(15, 23, 42))

    # Wrapped title (max 3 lines)
    words = title.split()
    lines, cur = [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= 36:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    y = 158
    for line in lines[:3]:
        draw.text((60, y), line, font=font_title, fill=(255, 255, 255))
        y += 62

    draw.text((60, 415), org[:52], font=font_sub, fill=(252, 211, 77))
    draw.text((60, 558), "Karnataka Jobs Hub", font=font_foot, fill=(255, 255, 255))
    draw.text((1140, 558), f"{state} | {posted}", font=font_sub, fill=(226, 232, 240), anchor="ra")

    img.save(out_path, format="PNG", optimize=True)
    return True


def post_to_telegram(job: dict[str, Any], site_url: str, png_path: Path | None = None) -> None:
    """Optional free auto-post to a Telegram channel WITH image using GitHub Secrets."""
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print(f"[INFO] Telegram skipped (TELEGRAM_BOT_TOKEN/CHAT_ID not set) for {job['slug']}")
        return
    if requests is None:
        return

    article_url = f"{site_url}/jobs/{job['slug']}"
    pdf_url = (job.get("notification_pdf_url") or "").strip()
    pdf_line = (
        f"\n📄 <a href=\"{html.escape(pdf_url)}\">Official Notification PDF</a>"
        if pdf_url.lower().split("?")[0].endswith(".pdf")
        else ""
    )
    caption = (
        f"🆕 <b>{html.escape(job['title'])}</b>\n\n"
        f"🏢 {html.escape(job.get('organization', 'Govt Board'))}\n"
        f"📂 {html.escape(job.get('category', 'Karnataka Jobs'))} | 📍 {html.escape(job.get('state', 'Karnataka'))}\n"
        f"🎓 {html.escape(job.get('education', 'Check Notification'))}\n"
        f"📅 Posted: {html.escape(job.get('posted_date', ''))}\n\n"
        f"👉 <a href=\"{article_url}\">Read Full Details &amp; Apply</a>"
        f"{pdf_line}"
    )
    try:
        if png_path and png_path.exists():
            with png_path.open("rb") as f:
                resp = requests.post(
                    f"https://api.telegram.org/bot{bot_token}/sendPhoto",
                    data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"},
                    files={"photo": (png_path.name, f, "image/png")},
                    timeout=20,
                )
        else:
            resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": caption,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
                timeout=15,
            )
        if resp.ok:
            print(f"[OK] Telegram posted: {job['slug']}")
        else:
            # Never print bot_token or full URL; log status & Telegram description only
            print(f"[WARN] Telegram HTTP {resp.status_code} for {job['slug']}: {resp.text[:200]}", file=sys.stderr)
    except Exception as exc:
        print(f"[WARN] Telegram post failed for {job['slug']}: {exc}", file=sys.stderr)


def post_daily_quiz_to_telegram(site_url: str) -> None:
    """Posts today's Daily Quiz & Mock Tests alert to Telegram once per day."""
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id or requests is None:
        return
    today = dt.date.today().isoformat()
    marker = DATA_DIR / ".last_quiz_tg_date"
    if marker.exists() and marker.read_text(encoding="utf-8").strip() == today:
        return
    quiz_path = DATA_DIR / "daily-quiz.json"
    title = "Daily Current Affairs & Karnataka GK Quiz"
    if quiz_path.exists():
        try:
            sets = json.loads(quiz_path.read_text(encoding="utf-8")).get("sets", [])
            if sets:
                title = sets[0].get("title", title)
        except Exception:
            pass
    text = (
        f"🧠 <b>{html.escape(title)}</b>\n\n"
        f"📝 Bilingual EN/KN Mock Tests, Current Affairs, Aptitude, English &amp; GA!\n"
        f"👉 <a href=\"{site_url}/daily-quiz\">Attempt Daily Quiz (10 Qs)</a>\n"
        f"🎯 <a href=\"{site_url}/mock-tests\">Free Mock Tests (KPSC / RRB / Police)</a>\n"
        f"📰 <a href=\"{site_url}/current-affairs\">Current Affairs &amp; Study Guides</a>\n"
        f"📚 <a href=\"{site_url}/source#previous-papers\">Previous Year Question Papers &amp; PDFs</a>"
    )
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": False},
            timeout=15,
        )
        if resp.ok:
            marker.write_text(today + "\n", encoding="utf-8")
            print(f"[OK] Telegram daily quiz posted for {today}")
        else:
            print(f"[WARN] Telegram daily quiz HTTP {resp.status_code}: {resp.text[:200]}", file=sys.stderr)
    except Exception as exc:
        print(f"[WARN] Telegram daily quiz post failed: {exc}", file=sys.stderr)


def rebuild_sitemap(jobs: list[dict[str, Any]], site_url: str) -> None:
    today = dt.date.today().isoformat()
    static_pages = [
        f"{site_url}/",
        f"{site_url}/category.html",
        f"{site_url}/archive.html",
        f"{site_url}/current-affairs.html",
        f"{site_url}/mock-tests.html",
        f"{site_url}/daily-quiz.html",
        f"{site_url}/source.html",
        f"{site_url}/practice.html",
        f"{site_url}/about.html",
        f"{site_url}/contact.html",
        f"{site_url}/privacy.html",
        f"{site_url}/disclaimer.html",
    ]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for url in static_pages:
        lines.append(
            f"  <url><loc>{html.escape(url)}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>"
        )
    for job in jobs:
        loc = f"{site_url}/jobs/{job['slug']}.html"
        lastmod = job.get("posted_date") or today
        lines.append(
            f"  <url><loc>{html.escape(loc)}</loc><lastmod>{html.escape(lastmod)}</lastmod><changefreq>weekly</changefreq></url>"
        )
    lines.append("</urlset>")
    SITEMAP_XML.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    sources = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    site_url = sources.get("site_url", "https://karnatakajobshub.pages.dev").rstrip("/")
    max_per_feed = int(sources.get("max_items_per_feed", 6))
    max_total = int(sources.get("max_total_jobs", 120))

    existing_jobs: list[dict[str, Any]] = []
    if JOBS_JSON.exists():
        existing_jobs = json.loads(JOBS_JSON.read_text(encoding="utf-8"))

    seen_slugs = {j["slug"] for j in existing_jobs}
    seen_titles = {j["title"].lower().strip() for j in existing_jobs}
    new_count = 0

    scout = ScoutAgent()
    analyzer = AnalyzerAgent()
    creator = CreatorAgent()
    publisher = PublisherAgent()
    pdf_hunter = PdfHunterAgent()
    verifier = VerifierAgent()
    syllabus_agent = SyllabusAffiliateAgent()
    monitor_agent = MonitorAgent()
    scout_checked = 0
    scout_rejected = 0
    analyzed_count = 0
    ai_count = 0
    hunted_count = 0
    pdfs_recovered = 0
    reanalyzed_count = 0
    providers_used: set[str] = set()

    if feedparser is not None and requests is not None:
        # 1. Direct official Karnataka & Central govt PDF notification scan
        existing_pdfs = {
            (j.get("notification_pdf_url") or "").strip()
            for j in existing_jobs
            if (j.get("notification_pdf_url") or "").strip()
        }
        official_pdf_jobs = fetch_official_pdf_jobs(seen_slugs, existing_pdfs, max_per_site=4)
        for job in official_pdf_jobs:
            analysis, provider = analyzer.analyze(job, job.get("summary", ""))
            analyzed_count += 1
            providers_used.add(provider)
            if provider != "heuristic":
                ai_count += 1
            job = creator.enrich_job(job, analysis, provider)
            if not publisher.validate_job(job):
                continue
            IMAGES_DIR.mkdir(parents=True, exist_ok=True)
            png_file = IMAGES_DIR / f"{job['slug']}.png"
            has_png = generate_banner_png(job, png_file)
            existing_jobs.insert(0, job)
            seen_titles.add(job["title"].lower())
            post_to_telegram(job, site_url, png_file if has_png else None)
            new_count += 1
        if official_pdf_jobs:
            print(f"[INFO] Added {len(official_pdf_jobs)} direct official .gov.in PDF notifications.")

        # 2. RSS feeds (with Google News URL decoding for direct PDF discovery)
        headers = {"User-Agent": "KarnatakaJobsHubBot/1.0 (+https://karnatakajobshub.pages.dev/)"}
        for feed in sources.get("feeds", []):
            url = feed["url"]
            try:
                time.sleep(1.4)
                resp = requests.get(url, timeout=20, headers=headers)
                if resp.status_code == 429:
                    time.sleep(4)
                    resp = requests.get(url, timeout=20, headers=headers)
                resp.raise_for_status()
                parsed = feedparser.parse(resp.content)
            except Exception as exc:
                print(f"[WARN] Could not fetch {feed['name']}: {exc}", file=sys.stderr)
                continue

            for entry in parsed.entries[:max_per_feed]:
                title = clean_title(entry.get("title", ""))
                if not title or title.lower() in seen_titles:
                    continue
                scout_checked += 1
                is_rel, _reason = scout.is_relevant_candidate(title, entry.get("link", ""))
                if not is_rel:
                    scout_rejected += 1
                    continue
                slug = slugify(title)
                if slug in seen_slugs:
                    continue

                pub_date = dt.date.today().isoformat()
                if getattr(entry, "published_parsed", None):
                    p = entry.published_parsed
                    pub_date = f"{p.tm_year:04d}-{p.tm_mon:02d}-{p.tm_mday:02d}"

                cat = infer_category(title, feed.get("category", "Karnataka Jobs"))
                org = infer_org(title)
                edu = infer_education(title)
                state = feed.get("state", "Karnataka")
                link = entry.get("link", "#")

                summary = (
                    f"{org} has published an update regarding {title}. "
                    f"Candidates looking for {cat} opportunities in {state} can review key highlights, "
                    f"qualification requirements ({edu}), and access the official notification link below."
                )

                job = {
                    "id": slug,
                    "slug": slug,
                    "title": title,
                    "organization": org,
                    "category": cat,
                    "state": state,
                    "education": edu,
                    "vacancies": "Check Notification",
                    "posted_date": pub_date,
                    "last_date": "Check Official Notice",
                    "summary": summary,
                    "official_url": link,
                    "is_new": True,
                    "is_upcoming": infer_is_upcoming(title, summary, "", "", cat) or cat == "Upcoming Jobs",
                    "source": feed.get("name", "Official Feed"),
                }
                extracted = extract_pdf_and_official_links(link, title=title)
                if extracted["notification_pdf_url"]:
                    job["notification_pdf_url"] = extracted["notification_pdf_url"]
                if extracted["apply_url"]:
                    job["apply_url"] = extracted["apply_url"]
                if extracted.get("decoded_url"):
                    job["source_article_url"] = extracted["decoded_url"]
                for k, v in (extracted.get("fields") or {}).items():
                    job[k] = v
                raw_txt = extracted.get("raw_text", "")
                if not job.get("notification_pdf_url"):
                    hunted_count += 1
                    fallback_portal = official_portal_url(org, cat, title)
                    h_pdf, h_txt = pdf_hunter.hunt_pdf(job, fallback_portal, requests, BeautifulSoup, PdfReader)
                    if h_pdf:
                        job["notification_pdf_url"] = h_pdf
                        pdfs_recovered += 1
                        if h_txt:
                            raw_txt = (h_txt + "\n" + raw_txt)[:8000]
                analysis, provider = analyzer.analyze(job, raw_txt)
                analyzed_count += 1
                providers_used.add(provider)
                if provider != "heuristic":
                    ai_count += 1
                if analysis.get("is_valid_job") is False:
                    scout_rejected += 1
                    continue
                job = creator.enrich_job(job, analysis, provider)
                if verifier.needs_reanalysis(job) and raw_txt.strip():
                    re_analysis, re_prov = analyzer.analyze(job, raw_txt)
                    job = creator.enrich_job(job, re_analysis, re_prov)
                    reanalyzed_count += 1
                job = verifier.verify_and_score(job)
                job = syllabus_agent.enrich_study_and_books(job)
                if not (job.get("notification_pdf_url") or "").lower().split("?")[0].endswith(".pdf"):
                    gen_pdf_path = IMAGES_DIR / "pdfs" / f"{slug}.pdf"
                    src_page = job.get("source_article_url") or job.get("apply_url") or job.get("official_url", "")
                    if pdf_hunter.hunt_notice_image_as_pdf(job, src_page, gen_pdf_path, requests, BeautifulSoup) or pdf_hunter.generate_fallback_pdf(job, gen_pdf_path):
                        job["notification_pdf_url"] = f"{site_url}/images/pdfs/{slug}.pdf"
                        pdfs_recovered += 1
                if not publisher.validate_job(job):
                    continue
                job["pdf_v2_checked"] = True
                job["details_v3_checked"] = True
                IMAGES_DIR.mkdir(parents=True, exist_ok=True)
                png_file = IMAGES_DIR / f"{slug}.png"
                has_png = generate_banner_png(job, png_file)
                existing_jobs.insert(0, job)
                seen_slugs.add(slug)
                seen_titles.add(title.lower())
                post_to_telegram(job, site_url, png_file if has_png else None)
                new_count += 1

        # Backfill real direct PDF / official links for up to 25 missing-PDF existing jobs per run (Agent 5 + Agent 6)
        backfilled = 0
        pdfs_found = 0
        decoded_ok = 0
        for job in existing_jobs:
            if backfilled >= 25:
                break
            has_real_pdf = bool((job.get("notification_pdf_url") or "").lower().split("?")[0].endswith(".pdf"))
            if has_real_pdf and job.get("details_v3_checked") and job.get("kannada_summary"):
                continue
            if job.get("pdf_hunted_v4") and has_real_pdf:
                continue
            src_url = job.get("source_article_url") or job.get("official_url", "")
            raw_txt = ""
            if src_url and src_url != "#":
                extracted = extract_pdf_and_official_links(src_url, title=job.get("title", ""))
                if extracted.get("decoded_url"):
                    job["source_article_url"] = extracted["decoded_url"]
                    decoded_ok += 1
                if extracted["notification_pdf_url"]:
                    job["notification_pdf_url"] = extracted["notification_pdf_url"]
                    pdfs_found += 1
                if extracted["apply_url"] and not job.get("apply_url"):
                    job["apply_url"] = extracted["apply_url"]
                for k, v in (extracted.get("fields") or {}).items():
                    if not job.get(k) or str(job.get(k, "")).startswith(("Check ", "As per ")):
                        job[k] = v
                raw_txt = extracted.get("raw_text", "")
            if not (job.get("notification_pdf_url") or "").lower().split("?")[0].endswith(".pdf"):
                hunted_count += 1
                fb_portal = official_portal_url(job.get("organization", ""), job.get("category", ""), job.get("title", ""))
                h_pdf, h_txt = pdf_hunter.hunt_pdf(job, fb_portal, requests, BeautifulSoup, PdfReader)
                if h_pdf:
                    job["notification_pdf_url"] = h_pdf
                    pdfs_recovered += 1
                    pdfs_found += 1
                    if h_txt:
                        raw_txt = (h_txt + "\n" + raw_txt)[:8000]
            if not job.get("kannada_summary") or verifier.needs_reanalysis(job):
                an_b, prov_b = analyzer.analyze(job, raw_txt)
                job.update(creator.enrich_job(job, an_b, prov_b))
            job.update(verifier.verify_and_score(job))
            if not (job.get("notification_pdf_url") or "").lower().split("?")[0].endswith(".pdf"):
                gen_pdf_path = IMAGES_DIR / "pdfs" / f"{job['slug']}.pdf"
                src_page = job.get("source_article_url") or job.get("apply_url") or job.get("official_url", "")
                if pdf_hunter.hunt_notice_image_as_pdf(job, src_page, gen_pdf_path, requests, BeautifulSoup) or pdf_hunter.generate_fallback_pdf(job, gen_pdf_path):
                    job["notification_pdf_url"] = f"{site_url}/images/pdfs/{job['slug']}.pdf"
                    pdfs_recovered += 1
                    pdfs_found += 1
            job["pdf_v2_checked"] = True
            job["details_v3_checked"] = True
            job["pdf_hunted_v4"] = True
            backfilled += 1
            time.sleep(0.2)
        if backfilled:
            print(f"[INFO] Backfilled {backfilled} jobs (decoded {decoded_ok} Google News URLs, found {pdfs_found} direct PDFs).")
    else:
        print("[INFO] feedparser/requests not installed; regenerating HTML pages & sitemap only.")

    # Sort newest first, archive older overflow by month, and cap active list
    existing_jobs.sort(key=lambda j: j.get("posted_date", ""), reverse=True)
    overflow_jobs = existing_jobs[max_total:]
    existing_jobs = existing_jobs[:max_total]

    archive_dir = DATA_DIR / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    if overflow_jobs:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for job in overflow_jobs:
            ym = str(job.get("posted_date") or dt.date.today().isoformat())[:7]
            if not re.match(r"^\d{4}-\d{2}$", ym):
                ym = dt.date.today().isoformat()[:7]
            grouped.setdefault(ym, []).append(job)
        for ym, items in grouped.items():
            af = archive_dir / f"{ym}.json"
            old_rows: list[dict[str, Any]] = json.loads(af.read_text(encoding="utf-8")) if af.exists() else []
            seen_a = {r.get("slug") for r in old_rows}
            for it in items:
                if it.get("slug") not in seen_a:
                    old_rows.append(it)
                    seen_a.add(it.get("slug"))
            old_rows.sort(key=lambda r: r.get("posted_date", ""), reverse=True)
            af.write_text(json.dumps(old_rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    months_meta = []
    for af in sorted(archive_dir.glob("*.json"), reverse=True):
        try:
            rows = json.loads(af.read_text(encoding="utf-8"))
            months_meta.append({"month": af.stem, "count": len(rows)})
        except Exception:
            continue
    (DATA_DIR / "archive-index.json").write_text(
        json.dumps(
            {"updated": dt.date.today().isoformat(), "active_count": len(existing_jobs), "months": months_meta},
            indent=2,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )

    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    for job in existing_jobs:
        if job.get("last_date") in ("", "Check Official Notice", None):
            lbl = extract_date_label(job.get("title", ""))
            if lbl:
                job["last_date"] = lbl
        job["is_upcoming"] = infer_is_upcoming(
            job.get("title", ""),
            job.get("summary", ""),
            str(job.get("vacancies", "")),
            str(job.get("last_date", "")),
            str(job.get("category", "")),
        )
        png_file = IMAGES_DIR / f"{job['slug']}.png"
        if not png_file.exists():
            generate_banner_png(job, png_file)
        (IMAGES_DIR / f"{job['slug']}.svg").write_text(
            generate_banner_svg(job), encoding="utf-8"
        )
        (JOBS_DIR / f"{job['slug']}.html").write_text(
            build_article_html(job, site_url), encoding="utf-8"
        )

    study_count = syllabus_agent.refresh_study_materials(DATA_DIR / "study_materials.json")
    monitor_summary = monitor_agent.audit_and_repair(
        existing_jobs, JOBS_DIR, IMAGES_DIR, site_url, pdf_hunter, syllabus_agent
    )

    JOBS_JSON.write_text(json.dumps(existing_jobs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    report = publisher.build_report(
        scout_checked=scout_checked,
        scout_rejected=scout_rejected,
        analyzed_count=analyzed_count,
        ai_count=ai_count,
        published_count=new_count,
        providers_used=providers_used,
    )
    report["agents_count"] = 8
    report["agents"]["5_pdf_hunter"] = {"hunted": hunted_count, "pdfs_recovered": pdfs_recovered}
    report["agents"]["6_verifier"] = {"verified": analyzed_count, "reanalyzed": reanalyzed_count}
    report["agents"]["7_syllabus_affiliate"] = {"study_materials_updated": study_count, "amazon_tag": syllabus_agent.AMAZON_TAG}
    report["agents"]["8_monitor"] = monitor_summary
    (DATA_DIR / "agent-report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    rebuild_sitemap(existing_jobs, site_url)
    post_daily_quiz_to_telegram(site_url)
    print(f"[OK] Added {new_count} new jobs. Total jobs: {len(existing_jobs)}. Rebuilt HTML pages & sitemap.xml.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
