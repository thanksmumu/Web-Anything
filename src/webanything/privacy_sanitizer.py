"""Front-loaded privacy anonymizer, capture locale resolver, and cookie banner dismisser.

Eliminates three recurring capture-stage defects before Builder ever reads `evidence/`:
1. Real-user PII leakage: extracts user-facing identifiers (email, local-part, username,
   display_name, JWT profile claims) from Playwright `storage_state.json` + env denylist,
   writes `evidence/privacy_denylist.json` for `preflight_reset.py`, and redacts captured
   evidence files in place using a deterministic synthetic persona.
2. Host-locale drift: pins overseas sites to `en-US` and Chinese sites to `zh-CN`
   (overridable via `WEBANYTHING_CAPTURE_LOCALE`) instead of inheriting the operator's OS locale.
3. First-screen cookie banner pollution: dismisses non-auth cookie consent banners during
   source capture settle without clicking login/signup/anti-bot controls.
"""

from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


CHINESE_SITE_HOSTS = frozenset(
    {
        "bilibili.com",
        "ctrip.com",
        "feishu.cn",
        "taobao.com",
        "tmall.com",
        "jd.com",
        "meituan.com",
        "dianping.com",
        "douyin.com",
        "kuaishou.com",
        "xiaohongshu.com",
        "weibo.com",
        "zhihu.com",
        "baidu.com",
        "163.com",
        "qq.com",
        "alipay.com",
        "cmbchina.com",
        "boc.cn",
        "10jqka.com.cn",
        "wps.cn",
        "modelscope.cn",
        "csdn.net",
        "gitee.com",
    }
)

_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]{2,64})@([A-Za-z0-9.-]+\.[A-Za-z]{2,16})\b")
_JWT_RE = re.compile(r"\b(eyJ[A-Za-z0-9_-]{8,})\.([A-Za-z0-9_-]{8,})\.[A-Za-z0-9_-]{8,}\b")

_IDENTITY_KEYS = frozenset(
    {
        "email",
        "user_email",
        "useremail",
        "username",
        "user_name",
        "handle",
        "display_name",
        "displayname",
        "full_name",
        "fullname",
        "screen_name",
        "screenname",
        "nickname",
        "uname",
        "login",
        "preferred_username",
        "given_name",
        "family_name",
        "account_name",
    }
)

_STOPWORD_TERMS = frozenset(
    {
        "admin",
        "anonymous",
        "apple",
        "auth",
        "default",
        "demo",
        "email",
        "example",
        "false",
        "github",
        "gmail",
        "google",
        "guest",
        "hello",
        "home",
        "info",
        "kaggle",
        "local",
        "localhost",
        "login",
        "member",
        "noreply",
        "no-reply",
        "null",
        "owner",
        "privacy",
        "reddit",
        "root",
        "support",
        "system",
        "test",
        "tradingview",
        "true",
        "uber",
        "ubereats",
        "undefined",
        "unknown",
        "user",
        "username",
        "zoom",
    }
)

_SANITIZABLE_SUFFIXES = frozenset({".json", ".html", ".htm", ".txt", ".md", ".xml", ".svg"})


def resolve_capture_locale(seed_url: str, explicit_locale: str | None = None) -> str | None:
    """Resolve deterministic Playwright browser locale for *seed_url*.

    Priority:
      1. *explicit_locale* or `WEBANYTHING_CAPTURE_LOCALE` env var
         (`"inherit"` returns None to keep OS default; `"auto"` infers by host).
      2. Known Chinese domains / `.cn` TLDs -> `"zh-CN"`.
      3. All other international domains -> `"en-US"`.
    """
    raw = (explicit_locale if explicit_locale is not None else os.environ.get("WEBANYTHING_CAPTURE_LOCALE", "")).strip()
    if raw:
        if raw.lower() == "inherit":
            return None
        if raw.lower() != "auto":
            return raw

    host = (urlparse(seed_url or "").hostname or "").lower().rstrip(".")
    if not host:
        return "en-US"
    if host.endswith(".cn"):
        return "zh-CN"
    for cn_host in CHINESE_SITE_HOSTS:
        if host == cn_host or host.endswith("." + cn_host):
            return "zh-CN"
    return "en-US"


def dismiss_cookie_banners(page: Any, *, timeout_ms: int = 180) -> int:
    """Safely dismiss first-screen cookie/consent banners on live source captures.

    Never clicks login/signup/CAPTCHA controls; only clicks explicit consent buttons
    inside cookie/consent containers (e.g., OneTrust, Google/Kaggle bottom cookie bar,
    Zoom cookie popup). Returns the number of dismissed banners.
    """
    if os.environ.get("WEBANYTHING_DISMISS_COOKIES", "1").strip() == "0":
        return 0
    try:
        clicked = page.evaluate(
            """() => {
              const safeLabelRe = /^(ok,?\\s*got\\s*it\\.?|got\\s*it\\.?|accept\\s+all(\\s+cookies)?|accept\\s+cookies|allow\\s+all|agree|reject\\s+all|decline\\s+all|dismiss|close|我知道了|同意|接受全部)$/i;
              const forbiddenRe = /(log\\s*in|sign\\s*in|sign\\s*up|register|captcha|verify|human|security|checkout|pay|buy)/i;
              const containerSel = [
                '#onetrust-banner-sdk',
                '[id*="cookie" i]',
                '[class*="cookie" i]',
                '[id*="consent" i]',
                '[class*="consent" i]',
                '[aria-label*="cookie" i]',
                '[aria-label*="consent" i]',
                '[role="dialog"]',
                '[role="region"]'
              ].join(',');
              let count = 0;
              const containers = Array.from(document.querySelectorAll(containerSel));
              for (const box of containers) {
                const style = window.getComputedStyle(box);
                if (!style || style.display === 'none' || style.visibility === 'hidden') continue;
                const rect = box.getBoundingClientRect();
                if (rect.width < 120 || rect.height < 28) continue;
                const boxText = (box.innerText || '').slice(0, 800);
                if (!/(cookie|cookies|privacy|consent|偏好|隐私)/i.test(boxText)) continue;
                if (forbiddenRe.test(boxText) && /(password|email|phone|captcha|security\\s+check)/i.test(boxText)) continue;
                const btns = Array.from(box.querySelectorAll('button, a[role="button"], [role="button"], input[type="button"]'));
                let hit = null;
                for (const b of btns) {
                  const br = b.getBoundingClientRect();
                  if (br.width < 16 || br.height < 16) continue;
                  const lbl = ((b.innerText || b.value || b.getAttribute('aria-label') || '') + '').trim();
                  if (!lbl || forbiddenRe.test(lbl)) continue;
                  if (safeLabelRe.test(lbl)) {
                    hit = b;
                    break;
                  }
                }
                if (hit) {
                  try { hit.click(); count += 1; } catch (_) {}
                }
              }
              return count;
            }"""
        )
        if clicked:
            try:
                page.wait_for_timeout(timeout_ms)
            except Exception:
                pass
        return int(clicked or 0)
    except Exception:
        return 0


def build_synthetic_persona(site_id: str) -> dict[str, str]:
    """Return a clean, deterministic synthetic persona for *site_id*."""
    slug = re.sub(r"[^a-z0-9]+", "_", (site_id or "user").lower()).strip("_") or "user"
    return {
        "handle": f"demo_{slug}",
        "display_name": "Alex Rivera",
        "email": f"demo.{slug}@example.local",
    }


def _is_valid_pii_term(term: str) -> bool:
    t = term.strip()
    if len(t) < 4 or len(t) > 96:
        return False
    low = t.lower()
    if low in _STOPWORD_TERMS:
        return False
    if low.startswith("demo_"):
        return False
    # Ignore pure hex/base64/numeric tokens & URLs so we never corrupt static hashes or IDs
    if re.fullmatch(r"[0-9a-f]{12,}", low):
        return False
    if re.fullmatch(r"[0-9._+-]+", t):
        return False
    if "://" in t or "/" in t or "\\" in t:
        return False
    return True


def _decode_jwt_payload(b64_payload: str) -> dict[str, Any] | None:
    try:
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        obj = json.loads(raw.decode("utf-8", errors="ignore"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _harvest_identity_fields(
    obj: Any,
    out_terms: set[str],
    depth: int = 0,
    *,
    include_generic_name: bool = False,
) -> None:
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower().strip()
            if isinstance(v, str):
                vs = v.strip()
                if kl in _IDENTITY_KEYS or (include_generic_name and kl == "name"):
                    if _is_valid_pii_term(vs):
                        out_terms.add(vs)
                    for m in _EMAIL_RE.finditer(vs):
                        full_email = m.group(0)
                        local_part = m.group(1)
                        if _is_valid_pii_term(full_email):
                            out_terms.add(full_email)
                        if len(local_part) >= 5 and _is_valid_pii_term(local_part):
                            out_terms.add(local_part)
                else:
                    for m in _EMAIL_RE.finditer(vs):
                        full_email = m.group(0)
                        local_part = m.group(1)
                        if _is_valid_pii_term(full_email):
                            out_terms.add(full_email)
                        if len(local_part) >= 5 and _is_valid_pii_term(local_part):
                            out_terms.add(local_part)
            elif isinstance(v, (dict, list)):
                _harvest_identity_fields(v, out_terms, depth + 1, include_generic_name=include_generic_name)
    elif isinstance(obj, list):
        for item in obj[:64]:
            _harvest_identity_fields(item, out_terms, depth + 1, include_generic_name=include_generic_name)


def extract_privacy_terms_from_storage_state(
    storage_state_path: Path | None,
    *,
    extra_terms: list[str] | tuple[str, ...] | None = None,
) -> list[str]:
    """Extract human-facing PII terms (emails, usernames, display names) from storage_state + env.

    Never returns raw secrets, session cookies, or hex tokens.
    """
    terms: set[str] = set()

    env_raw = os.environ.get("WEBANYTHING_PRIVACY_DENYLIST", "").strip()
    if env_raw:
        env_p = Path(env_raw)
        if env_p.is_file():
            try:
                data = json.loads(env_p.read_text(encoding="utf-8"))
                for t in data if isinstance(data, list) else (data.get("terms") or []):
                    if isinstance(t, str) and _is_valid_pii_term(t):
                        terms.add(t.strip())
            except Exception:
                pass
        else:
            for tok in re.split(r"[,;\n]+", env_raw):
                if _is_valid_pii_term(tok):
                    terms.add(tok.strip())

    for tok in extra_terms or ():
        if isinstance(tok, str) and _is_valid_pii_term(tok):
            terms.add(tok.strip())

    if storage_state_path and storage_state_path.is_file():
        try:
            ss = json.loads(storage_state_path.read_text(encoding="utf-8"))
        except Exception:
            ss = None
        if isinstance(ss, dict):
            # Scan cookies for emails, embedded JSON user info, and JWT profile claims
            for ck in ss.get("cookies") or []:
                if not isinstance(ck, dict):
                    continue
                val = str(ck.get("value") or "")
                name = str(ck.get("name") or "").lower()
                if not val:
                    continue
                if name in _IDENTITY_KEYS and _is_valid_pii_term(val):
                    terms.add(val.strip())
                for m in _EMAIL_RE.finditer(val):
                    if _is_valid_pii_term(m.group(0)):
                        terms.add(m.group(0))
                    if len(m.group(1)) >= 5 and _is_valid_pii_term(m.group(1)):
                        terms.add(m.group(1))
                for jm in _JWT_RE.finditer(val):
                    payload = _decode_jwt_payload(jm.group(2))
                    if payload:
                        _harvest_identity_fields(payload, terms, include_generic_name=True)
                if val.startswith("{") and val.endswith("}"):
                    try:
                        _harvest_identity_fields(json.loads(val), terms)
                    except Exception:
                        pass
            # Scan localStorage entries
            for origin in ss.get("origins") or []:
                if not isinstance(origin, dict):
                    continue
                for ls in origin.get("localStorage") or []:
                    if not isinstance(ls, dict):
                        continue
                    k = str(ls.get("name") or "")
                    v = str(ls.get("value") or "")
                    if not v:
                        continue
                    if k.lower() in _IDENTITY_KEYS and _is_valid_pii_term(v):
                        terms.add(v.strip())
                    for m in _EMAIL_RE.finditer(v):
                        if _is_valid_pii_term(m.group(0)):
                            terms.add(m.group(0))
                        if len(m.group(1)) >= 5 and _is_valid_pii_term(m.group(1)):
                            terms.add(m.group(1))
                    for jm in _JWT_RE.finditer(v):
                        payload = _decode_jwt_payload(jm.group(2))
                        if payload:
                            _harvest_identity_fields(payload, terms, include_generic_name=True)
                    if (v.startswith("{") and v.endswith("}")) or (v.startswith("[") and v.endswith("]")):
                        try:
                            _harvest_identity_fields(json.loads(v), terms)
                        except Exception:
                            pass

    # Longest-first deterministic ordering so full emails replace before local-parts
    return sorted(terms, key=lambda s: (-len(s), s.lower()))


def build_redaction_rules(
    terms: list[str],
    site_id: str,
    persona: dict[str, str] | None = None,
) -> list[tuple[re.Pattern[str], str]]:
    """Build case-insensitive regex replacement pairs `(pattern, replacement)` longest-first."""
    syn = persona or build_synthetic_persona(site_id)
    rules: list[tuple[re.Pattern[str], str]] = []
    for term in sorted(set(terms), key=lambda s: (-len(s), s.lower())):
        if not _is_valid_pii_term(term):
            continue
        if "@" in term:
            repl = syn["email"]
        elif " " in term:
            repl = syn["display_name"]
        else:
            repl = syn["handle"]
        # Use word-ish boundaries for short alphanumeric handles so substrings of English words aren't hit
        if re.fullmatch(r"[A-Za-z0-9_.-]+", term) and "@" not in term and len(term) < 8:
            pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.I)
        else:
            pat = re.compile(re.escape(term), re.I)
        rules.append((pat, repl))
    return rules


def redact_text(text: str, rules: list[tuple[re.Pattern[str], str]]) -> tuple[str, int]:
    """Apply *rules* to *text* and return `(redacted_text, replacement_count)`."""
    if not text or not rules:
        return text, 0
    total = 0
    out = text
    for pat, repl in rules:
        out, n = pat.subn(repl, out)
        total += n
    return out, total


def sanitize_evidence_dir(
    evidence_dir: Path,
    *,
    site_id: str,
    storage_state_path: Path | None = None,
    extra_terms: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Discover real-user PII terms, persist `evidence/privacy_denylist.json`, and scrub evidence files in place."""
    evidence_dir = Path(evidence_dir)
    denylist_path = evidence_dir / "privacy_denylist.json"

    existing_terms: list[str] = []
    if denylist_path.is_file():
        try:
            d = json.loads(denylist_path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                existing_terms = [str(x) for x in (d.get("terms") or []) if isinstance(x, str)]
        except Exception:
            pass

    discovered = extract_privacy_terms_from_storage_state(
        storage_state_path,
        extra_terms=[*existing_terms, *(extra_terms or ())],
    )
    persona = build_synthetic_persona(site_id)
    rules = build_redaction_rules(discovered, site_id, persona=persona)

    evidence_dir.mkdir(parents=True, exist_ok=True)
    denylist_payload = {
        "schema_version": 1,
        "site_id": site_id,
        "auto_extracted_from_storage_state": bool(storage_state_path and storage_state_path.is_file()),
        "persona": persona,
        "terms": discovered,
    }
    denylist_path.write_text(json.dumps(denylist_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    files_scanned = 0
    files_redacted = 0
    replacements_total = 0

    if rules:
        for p in sorted(evidence_dir.rglob("*")):
            if not p.is_file():
                continue
            if p.resolve() == denylist_path.resolve():
                continue
            if p.name.startswith(".") or "storage-state" in p.name or "storage_state" in p.name:
                continue
            if p.suffix.lower() not in _SANITIZABLE_SUFFIXES:
                continue
            # Skip huge >8MB single files if any
            try:
                if p.stat().st_size > 8 * 1024 * 1024:
                    continue
                raw = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            files_scanned += 1
            redacted, count = redact_text(raw, rules)
            if count > 0 and redacted != raw:
                p.write_text(redacted, encoding="utf-8")
                files_redacted += 1
                replacements_total += count

    return {
        "status": "sanitized" if discovered else "no_terms_detected",
        "site_id": site_id,
        "terms_count": len(discovered),
        "denylist_path": str(denylist_path),
        "files_scanned": files_scanned,
        "files_redacted": files_redacted,
        "replacements_total": replacements_total,
    }
