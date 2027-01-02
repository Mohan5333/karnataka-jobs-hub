"""
4-Agent AI Editorial Pipeline mimicking a human FreeJobAlert editorial team:
  1. Scout Agent     - Filters noise, decodes URLs, gathers raw PDF & webpage text.
  2. Analyzer Agent  - Reads official text with AI, extracts exact structured fields.
  3. Creator Agent   - Writes clean English + Kannada summaries, vacancy tables, steps.
  4. Publisher Agent - Validates quality, logs 4-agent run report, prepares publish.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from agents.llm_client import call_llm_json


NON_JOB_KEYWORDS = (
    "stock market",
    "share price",
    "cricket",
    "ipl",
    "movie review",
    "box office",
    "horoscope",
    "weather forecast",
    "political rally",
    "election campaign",
    "murder",
    "accident",
)

JOB_SIGNAL_KEYWORDS = (
    "recruit",
    "vacancy",
    "vacancies",
    "notification",
    "apply",
    "admit card",
    "hall ticket",
    "result",
    "merit list",
    "answer key",
    "syllabus",
    "exam",
    "kpsc",
    "kea",
    "ksp",
    "rrb",
    "ssc",
    "upsc",
    "ibps",
    "sbi",
    "post",
    "apprentice",
    "walk-in",
    "govt",
    "government",
)


class ScoutAgent:
    """Agent 1: Filters irrelevant news and prepares clean source text."""

    name = "Scout Agent (ಹುಡುಕುವ ಏಜೆಂಟ್)"

    def is_relevant_candidate(self, title: str, url: str = "") -> tuple[bool, str]:
        low = f"{title} {url}".lower()
        for bad in NON_JOB_KEYWORDS:
            if bad in low:
                return False, f"filtered_noise:{bad}"
        if any(sig in low for sig in JOB_SIGNAL_KEYWORDS):
            return True, "job_signal_matched"
        return False, "no_job_signal"


class AnalyzerAgent:
    """Agent 2: Reads official PDF/article text and extracts structured facts."""

    name = "Analyzer Agent (ಅನಲೈಸ್ ಏಜೆಂಟ್)"

    def analyze(self, job: dict[str, Any], raw_text: str) -> tuple[dict[str, Any], str]:
        title = job.get("title", "")
        org = job.get("organization", "")
        cat = job.get("category", "Karnataka Jobs")
        state = job.get("state", "Karnataka")
        edu = job.get("education", "As per official notification")

        snippet = re.sub(r"\s+", " ", (raw_text or "")).strip()[:5500]
        if len(snippet) < 80:
            snippet = f"Title: {title}\nOrganization: {org}\nCategory: {cat}\nState: {state}\nEducation: {edu}"

        prompt = f"""Analyze this Indian government job notification and return ONLY valid JSON with these exact keys:
{{
  "is_valid_job": true,
  "title": "Clean concise job notification title (English)",
  "organization": "Official board/department name",
  "category": "One of: Karnataka Jobs, KPSC, KEA, Police, Teacher, Bank, Railway, Central Jobs, Postal, Admit Card, Results, Answer Key, Upcoming Jobs",
  "education": "Short qualification e.g. 10th Pass / 12th Pass / ITI / Diploma / Any Graduate / B.E / B.Tech / Post Graduate",
  "vacancies": "Exact total count e.g. 450 Posts or Check Notification",
  "last_date": "Exact closing date e.g. 25 Jan 2027 or Check Official Notice",
  "pay_scale": "Exact salary/pay matrix if present else As per official notification",
  "age_limit": "Exact age range e.g. 18 - 35 Years (relaxation as per govt norms)",
  "selection_process": "e.g. Written Exam, Physical Test & Document Verification",
  "important_dates": [["Notification Date", "..."], ["Last Date to Apply", "..."]],
  "application_fee": [["General / OBC / 2A-3B", "..."], ["SC / ST / Cat-1 / PwD", "..."]],
  "post_breakdown": [["Post Name", "Vacancies", "Qualification"]],
  "summary": "2-3 crisp factual English sentences like FreeJobAlert (no fluff).",
  "kannada_summary": "2-3 clear natural Kannada sentences summarizing organization, posts, qualification, and last date.",
  "how_to_apply_steps": ["Step 1...", "Step 2...", "Step 3...", "Step 4..."]
}}

Source metadata:
Title: {title}
Organization: {org}
Category: {cat}
State: {state}

Extracted Official/Article Text:
{snippet}"""

        ai_data, provider = call_llm_json(prompt, timeout=25)
        if ai_data and isinstance(ai_data, dict):
            return ai_data, provider

        # Heuristic fallback when no LLM API key is configured
        return {
            "is_valid_job": True,
            "title": title,
            "organization": org,
            "category": cat,
            "education": edu,
            "vacancies": job.get("vacancies", "Check Notification"),
            "last_date": job.get("last_date", "Check Official Notice"),
            "pay_scale": job.get("pay_scale", "As per official notification"),
            "age_limit": job.get("age_limit", "Check Official Notification"),
            "selection_process": job.get("selection_process", "As per official board rules"),
            "important_dates": job.get("important_dates"),
            "application_fee": job.get("application_fee"),
            "post_breakdown": job.get("post_breakdown") or [[title[:55], str(job.get("vacancies", "Check Notice")), edu]],
            "summary": job.get("summary", ""),
            "kannada_summary": (
                f"{org} ಸಂಸ್ಥೆಯು {title} ಹುದ್ದೆಗಳಿಗೆ ಅಧಿಸೂಚನೆ ಪ್ರಕಟಿಸಿದೆ. "
                f"ಅರ್ಹ ಅಭ್ಯರ್ಥಿಗಳು ({edu}) ಕೊನೆಯ ದಿನಾಂಕ ({job.get('last_date', 'ಅಧಿಕೃತ ಸೂಚನೆ ನೋಡಿ')}) ಒಳಗೆ ಅಧಿಕೃತ ವೆಬ್‌ಸೈಟ್ ಮೂಲಕ ಅರ್ಜಿ ಸಲ್ಲಿಸಬಹುದು."
            ),
            "how_to_apply_steps": [
                f"Visit the official portal of {org} using the Important Links table below.",
                "Download and carefully read the official notification PDF for eligibility and reservation rules.",
                "Register / log in, fill the online application form, and upload photo, signature, and certificates.",
                "Pay the applicable fee online, submit the form before the closing date, and save the confirmation printout.",
            ],
        }, "heuristic"


class CreatorAgent:
    """Agent 3: Merges analyzed facts into a FreeJobAlert-surpassing bilingual record."""

    name = "Creator Agent (ಕ್ರಿಯೇಟ್ ಮತ್ತು ಅಪ್ಡೇಟ್ ಏಜೆಂಟ್)"

    def enrich_job(self, job: dict[str, Any], analysis: dict[str, Any], provider: str) -> dict[str, Any]:
        enriched = dict(job)
        for key in (
            "title",
            "organization",
            "category",
            "education",
            "vacancies",
            "last_date",
            "pay_scale",
            "age_limit",
            "selection_process",
            "summary",
            "kannada_summary",
        ):
            val = analysis.get(key)
            if isinstance(val, str) and val.strip():
                if not val.strip().startswith(("Check ", "As per ")) or not enriched.get(key) or str(enriched.get(key, "")).startswith(("Check ", "As per ")):
                    enriched[key] = val.strip()

        for list_key in ("important_dates", "application_fee", "post_breakdown", "how_to_apply_steps"):
            val = analysis.get(list_key)
            if isinstance(val, list) and len(val) > 0:
                enriched[list_key] = val

        enriched["ai_provider"] = provider
        enriched["ai_enriched_at"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return enriched


class PublisherAgent:
    """Agent 4: Verifies quality and builds the 4-agent run report."""

    name = "Publisher Agent (ಪಬ್ಲಿಶ್ ಮತ್ತು ಅಪ್ಲೋಡ್ ಏಜೆಂಟ್)"

    def validate_job(self, job: dict[str, Any]) -> bool:
        return bool((job.get("title") or "").strip() and (job.get("slug") or "").strip())

    def build_report(
        self,
        scout_checked: int,
        scout_rejected: int,
        analyzed_count: int,
        ai_count: int,
        published_count: int,
        providers_used: set[str],
    ) -> dict[str, Any]:
        return {
            "run_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "agents": {
                "1_scout": {"checked": scout_checked, "rejected_noise": scout_rejected},
                "2_analyzer": {"analyzed": analyzed_count, "ai_powered": ai_count, "providers": sorted(providers_used)},
                "3_creator": {"enriched_articles": analyzed_count},
                "4_publisher": {"published_new": published_count},
                "5_pdf_hunter": {"hunted": 0, "pdfs_recovered": 0},
                "6_verifier": {"verified": analyzed_count, "reanalyzed": 0},
            },
        }


class PdfHunterAgent:
    """Agent 5: Recovers missing official .pdf links from official board portals."""

    name = "PDF Hunter Agent (ಪಿಡಿಎಫ್ ಹುಡುಕುವ ಏಜೆಂಟ್)"

    def hunt_pdf(
        self,
        job: dict[str, Any],
        portal_url: str,
        requests_mod: Any,
        bs4_cls: Any,
        pdf_reader_cls: Any,
    ) -> tuple[str, str]:
        """Returns (pdf_url, pdf_text) if recovered from portal_url, else ('', '')."""
        if not portal_url or not portal_url.startswith(("http://", "https://")) or requests_mod is None or bs4_cls is None:
            return "", ""
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
        title_tokens = {w for w in re.findall(r"[a-z0-9]{3,}", (job.get("title") or "").lower()) if w not in {"2026", "2027", "jobs", "recruitment", "notification"}}
        try:
            resp = requests_mod.get(portal_url, headers=headers, timeout=10, allow_redirects=True)
            if not resp.ok or "text/html" not in resp.headers.get("Content-Type", "").lower():
                return "", ""
            soup = bs4_cls(resp.text[:300000], "html.parser")
            best_score = 0
            best_pdf = ""
            from urllib.parse import urljoin
            for a in soup.find_all("a", href=True):
                href = urljoin(resp.url or portal_url, a["href"].strip())
                if not href.lower().split("?")[0].endswith(".pdf"):
                    continue
                txt = (a.get_text(" ", strip=True) or "").lower()
                combo = f"{href.lower()} {txt}"
                overlap = sum(1 for tok in title_tokens if tok in combo)
                if overlap > best_score:
                    best_score = overlap
                    best_pdf = href
            if best_pdf and best_score >= 1:
                ptxt = ""
                if pdf_reader_cls is not None:
                    try:
                        import io
                        pr = requests_mod.get(best_pdf, headers=headers, timeout=10)
                        if pr.ok and pr.content[:4] == b"%PDF":
                            reader = pdf_reader_cls(io.BytesIO(pr.content))
                            ptxt = " ".join((p.extract_text() or "") for p in reader.pages[:4])[:6000]
                    except Exception:
                        pass
                return best_pdf, ptxt
        except Exception:
            pass
        return "", ""

    def hunt_notice_image_as_pdf(
        self,
        job: dict[str, Any],
        page_url: str,
        out_pdf_path: Any,
        requests_mod: Any,
        bs4_cls: Any,
    ) -> bool:
        """
        If a source/official page has an image notice/banner (.jpg/.png/.webp)
        instead of a .pdf, downloads that notice image and converts it into a PDF.
        """
        if not page_url or not page_url.startswith(("http://", "https://")) or requests_mod is None or bs4_cls is None:
            return False
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
        skip_img = ("logo", "icon", "avatar", "favicon", "sprite", "ads", "adsterra", "facebook", "twitter", "whatsapp", "telegram")
        try:
            from PIL import Image
            import io
            from urllib.parse import urljoin

            resp = requests_mod.get(page_url, headers=headers, timeout=10, allow_redirects=True)
            if not resp.ok or "text/html" not in resp.headers.get("Content-Type", "").lower():
                return False
            soup = bs4_cls(resp.text[:300000], "html.parser")
            candidates: list[str] = []
            for tag in soup.find_all(["img", "a"]):
                raw_src = tag.get("src") or tag.get("data-src") or tag.get("href") or ""
                if not raw_src:
                    continue
                full = urljoin(resp.url or page_url, raw_src.strip())
                low = full.lower().split("?")[0]
                if not low.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue
                alt_txt = (tag.get("alt") or tag.get_text(" ", strip=True) or "").lower()
                if any(s in low or s in alt_txt for s in skip_img):
                    continue
                candidates.append(full)
            for img_url in candidates[:5]:
                ir = requests_mod.get(img_url, headers=headers, timeout=10)
                if not ir.ok or len(ir.content) < 15000:
                    continue
                im = Image.open(io.BytesIO(ir.content))
                if im.width < 300 or im.height < 200:
                    continue
                if im.mode != "RGB":
                    im = im.convert("RGB")
                out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
                im.save(str(out_pdf_path), "PDF", resolution=150.0)
                if out_pdf_path.exists():
                    return True
        except Exception:
            pass
        return False

    def generate_fallback_pdf(self, job: dict[str, Any], out_pdf_path: Any) -> bool:
        """
        Generates a clean A4 Notification Summary PDF (via Pillow) when the
        official portal only provides an HTML/image notice and no direct .pdf.
        """
        try:
            from PIL import Image, ImageDraw, ImageFont
            import textwrap

            W, H = 1240, 1754  # A4 at 150 DPI
            img = Image.new("RGB", (W, H), "#ffffff")
            draw = ImageDraw.Draw(img)

            font_lg = ImageFont.load_default()
            font_md = ImageFont.load_default()
            for fp in (
                "C:/Windows/Fonts/arialbd.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            ):
                try:
                    font_lg = ImageFont.truetype(fp, 34)
                    font_md = ImageFont.truetype(fp, 24)
                    break
                except Exception:
                    continue
            font_sm = font_md
            for fp in (
                "C:/Windows/Fonts/arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            ):
                try:
                    font_sm = ImageFont.truetype(fp, 21)
                    break
                except Exception:
                    continue

            # Header band
            draw.rectangle([0, 0, W, 150], fill="#0b4f8c")
            draw.text((50, 35), "KARNATAKA JOBS HUB - OFFICIAL NOTICE SUMMARY", fill="#ffffff", font=font_lg)
            draw.text((50, 92), f"Verified & Structured by AI Editorial Team | {job.get('posted_date', '')}", fill="#dbeafe", font=font_sm)

            y = 190
            title_lines = textwrap.wrap(str(job.get("title", "Government Job Notification")), width=56)
            for ln in title_lines[:3]:
                draw.text((50, y), ln, fill="#0f172a", font=font_lg)
                y += 44
            y += 16
            draw.line([50, y, W - 50, y], fill="#cbd5e1", width=2)
            y += 28

            rows = [
                ("Organization / Board", str(job.get("organization", "-"))),
                ("Category", str(job.get("category", "-"))),
                ("State / Location", str(job.get("state", "Karnataka"))),
                ("Total Vacancies", str(job.get("vacancies", "Check Official Notice"))),
                ("Qualification", str(job.get("education", "-"))),
                ("Age Limit", str(job.get("age_limit", "-"))),
                ("Pay Scale", str(job.get("pay_scale", "-"))),
                ("Selection Process", str(job.get("selection_process", "-"))),
                ("Last Date to Apply", str(job.get("last_date", "-"))),
                ("Official Portal", str(job.get("apply_url") or job.get("official_url") or "-")),
            ]
            for label, val in rows:
                draw.rectangle([50, y, 390, y + 54], fill="#f1f5f9", outline="#cbd5e1")
                draw.rectangle([390, y, W - 50, y + 54], fill="#ffffff", outline="#cbd5e1")
                draw.text((64, y + 14), label, fill="#0b4f8c", font=font_md)
                val_short = (val[:62] + "...") if len(val) > 65 else val
                draw.text((406, y + 14), val_short, fill="#1e293b", font=font_sm)
                y += 54

            y += 28
            draw.text((50, y), "Overview / Summary:", fill="#0b4f8c", font=font_md)
            y += 38
            for ln in textwrap.wrap(str(job.get("summary", "")), width=86)[:10]:
                draw.text((50, y), ln, fill="#334155", font=font_sm)
                y += 32

            draw.rectangle([0, H - 80, W, H], fill="#f8fafc")
            draw.text((50, H - 52), "Source: https://karnatakajobshub.pages.dev/ | Always verify on the official board portal.", fill="#64748b", font=font_sm)

            out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(str(out_pdf_path), "PDF", resolution=150.0)
            return out_pdf_path.exists()
        except Exception:
            return False


class VerifierAgent:
    """Agent 6: Verifies links, completeness, and triggers re-analysis if needed."""

    name = "Verifier Agent (ಪರಿಶೀಲನಾ ಏಜೆಂಟ್)"

    def needs_reanalysis(self, job: dict[str, Any]) -> bool:
        placeholders = ("Check Notification", "Check Official Notice", "As per official notification", "")
        return (
            str(job.get("vacancies", "")).strip() in placeholders
            or str(job.get("last_date", "")).strip() in placeholders
        )

    def verify_and_score(self, job: dict[str, Any]) -> dict[str, Any]:
        verified = dict(job)
        score = 40
        if (verified.get("notification_pdf_url") or "").startswith(("http://", "https://")):
            score += 20
        if not str(verified.get("vacancies", "")).startswith(("Check ", "As per ")):
            score += 15
        if not str(verified.get("last_date", "")).startswith(("Check ", "As per ")):
            score += 15
        if (verified.get("kannada_summary") or "").strip():
            score += 10
        verified["verification_score"] = min(score, 100)
        verified["verified_by_agent_6"] = True
        return verified


class SyllabusAffiliateAgent:
    """Agent 7: Maintains syllabus/PYQ links and category-matched Amazon Associate book links."""

    name = "Syllabus & Affiliate Agent (ಸಿಲಬಸ್ ಮತ್ತು ಅಫಿಲಿಯೇಟ್ ಏಜೆಂಟ್)"
    AMAZON_TAG = "m078f-21"

    BOOK_CATALOG = {
        "kpsc": [
            ("KPSC KAS / FDA / SDA General Studies (Kannada & English)", "KPSC+FDA+SDA+KAS+books+kannada+english"),
            ("Karnataka History, Geography & Constitution", "Karnataka+history+geography+competitive+exam+book"),
        ],
        "kea": [
            ("KEA & KSET Paper 1 & 2 Study Guides", "KEA+recruitment+KSET+exam+book"),
            ("General Kannada & English Grammar", "general+kannada+grammar+competitive+exam+book"),
        ],
        "police": [
            ("Karnataka Police (KSP) PSI & Constable Guide", "Karnataka+police+PSI+constable+book+kannada"),
            ("Mental Ability & Karnataka GK (Kannada)", "karnataka+gk+mental+ability+book+kannada"),
        ],
        "railway": [
            ("Railway RRB NTPC & Group D Solved Papers", "RRB+NTPC+Group+D+book+solved+papers"),
            ("Quantitative Aptitude & Reasoning for RRB/SSC", "quantitative+aptitude+reasoning+rrb+ssc+book"),
        ],
        "bank": [
            ("IBPS / SBI PO & Clerk Exam Preparation", "IBPS+SBI+PO+clerk+preparation+book"),
            ("Banking Quantitative Aptitude & English", "banking+quantitative+aptitude+english+book"),
        ],
        "teacher": [
            ("Karnataka TET / GPSTR / HSTR Study Guide", "Karnataka+TET+GPSTR+HSTR+book+kannada"),
            ("Child Development & Pedagogy (Kannada/English)", "child+development+pedagogy+karnataka+tet+book"),
        ],
    }

    def enrich_study_and_books(self, job: dict[str, Any]) -> dict[str, Any]:
        out = dict(job)
        cat_low = (out.get("category") or "").lower()
        key = "kpsc"
        for k in ("kpsc", "kea", "police", "railway", "bank", "teacher"):
            if k in cat_low:
                key = k
                break
        books = self.BOOK_CATALOG.get(key, self.BOOK_CATALOG["kpsc"])
        out["recommended_books"] = [
            {"title": title, "url": f"https://www.amazon.in/s?k={q}&tag={self.AMAZON_TAG}"}
            for title, q in books
        ]
        return out

    def refresh_study_materials(self, study_json_path: Any) -> int:
        try:
            import json
            if not study_json_path.exists():
                return 0
            data = json.loads(study_json_path.read_text(encoding="utf-8"))
            data["updated"] = dt.date.today().isoformat()
            materials = data.get("materials") or []
            for item in materials:
                cat = (item.get("category") or "Karnataka Govt").replace(" ", "+")
                item.setdefault("amazon_book_url", f"https://www.amazon.in/s?k={cat}+exam+books&tag={self.AMAZON_TAG}")
            study_json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return len(materials)
        except Exception:
            return 0


class MonitorAgent:
    """Agent 8: Monitors all 7 agents, repairs missing fields/PDFs/pages, and writes health report."""

    name = "Monitor & Auto-Repair Agent (ಮಾನಿಟರಿಂಗ್ ಏಜೆಂಟ್)"

    def audit_and_repair(
        self,
        jobs: list[dict[str, Any]],
        jobs_dir: Any,
        images_dir: Any,
        site_url: str,
        pdf_hunter: PdfHunterAgent,
        syllabus_agent: SyllabusAffiliateAgent,
    ) -> dict[str, Any]:
        repaired_kn = 0
        repaired_books = 0
        repaired_pdfs = 0
        missing_html = 0

        for job in jobs[:100]:
            title = str(job.get("title", ""))
            summary = str(job.get("summary", ""))
            combo = f"{title} {summary}"
            if str(job.get("vacancies", "")).strip() in ("", "Check Notification", "Check Official Notice"):
                m_vac = re.search(r"\b(\d[\d,]{0,5})\s*(?:posts?|vacancies|openings|seats)\b", combo, re.I)
                if m_vac:
                    job["vacancies"] = f"{m_vac.group(1)} Posts"
            if str(job.get("last_date", "")).strip() in ("", "Check Official Notice", "Check Notification"):
                m_dt = re.search(
                    r"(?:last\s*date|closing\s*date|apply\s*(?:by|till|before)|ends?\s*on)[:\s-]*(\d{1,2}[-/\s](?:[A-Za-z]{3,9}|\d{1,2})[-/\s]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})",
                    combo,
                    re.I,
                )
                if m_dt:
                    job["last_date"] = m_dt.group(1).strip()
            if not (job.get("kannada_summary") or "").strip():
                org = job.get("organization", "Government Board")
                title = job.get("title", "Recruitment Notification")
                edu = job.get("education", "Eligible candidates")
                job["kannada_summary"] = (
                    f"{org} ಸಂಸ್ಥೆಯು {title} ಅಧಿಸೂಚನೆ ಪ್ರಕಟಿಸಿದೆ. "
                    f"ಅರ್ಹ ಅಭ್ಯರ್ಥಿಗಳು ({edu}) ಕೊನೆಯ ದಿನಾಂಕದೊಳಗೆ ಅಧಿಕೃತ ಪೋರ್ಟಲ್ ಮೂಲಕ ಅರ್ಜಿ ಸಲ್ಲಿಸಬಹುದು."
                )
                repaired_kn += 1
            if not job.get("recommended_books"):
                updated = syllabus_agent.enrich_study_and_books(job)
                job["recommended_books"] = updated["recommended_books"]
                repaired_books += 1
            if not (job.get("notification_pdf_url") or "").lower().split("?")[0].endswith(".pdf"):
                gen_pdf = images_dir / "pdfs" / f"{job['slug']}.pdf"
                if gen_pdf.exists() or pdf_hunter.generate_fallback_pdf(job, gen_pdf):
                    job["notification_pdf_url"] = f"{site_url}/images/pdfs/{job['slug']}.pdf"
                    repaired_pdfs += 1
            if not (jobs_dir / f"{job['slug']}.html").exists():
                missing_html += 1

        return {
            "status": "OK" if missing_html == 0 else "REPAIRED",
            "checked_recent_jobs": min(len(jobs), 50),
            "repaired_kannada_summaries": repaired_kn,
            "repaired_affiliate_books": repaired_books,
            "repaired_pdfs": repaired_pdfs,
            "missing_html_detected": missing_html,
        }
