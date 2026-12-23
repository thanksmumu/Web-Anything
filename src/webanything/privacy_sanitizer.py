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
import xml.etree.ElementTree as ET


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

# Mobile capture PII patterns (XML + JSON + PNG bounding-box redaction)
_MOBILE_BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")
_CN_PHONE_11_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_CN_PHONE_MASKED_RE = re.compile(r"(?<!\d)1[3-9]\d\*{3,4}\d{4}(?!\d)")
_MOBILE_ORDER_ID_RE = re.compile(r"(?<!\d)\d{14,24}(?!\d)")
_GENERATED_HANDLE_RE = re.compile(
    r"(?:\b(?:lucky|user|member|guest|wx|uid|bili|meituan|tb)_[A-Za-z0-9_-]{2,32}\b"
    r"|(?:手机用户|微信用户|匿名用户|瑞幸用户|咖啡用户)[A-Za-z0-9_\u4e00-\u9fff*]{1,24}"
    r"|(?<![A-Za-z0-9_./:-])[a-z]{3,6}\d{5,8}(?![A-Za-z0-9_]))",
    re.IGNORECASE,
)
_WALLET_BALANCE_INLINE_RE = re.compile(
    r"(?P<lbl>余额|可用余额|账户余额|钱包余额|咖啡钱包|储值卡|卡包余额|优惠券|咖啡卡券|代金券|好运卡|零钱|红包|积分)"
    r"(?P<sep>\s*[:：]?\s*[¥￥$£€]?\s*)(?P<num>\d+(?:\.\d+)?)(?P<unit>\s*(?:元|张|个|分)?)",
    re.IGNORECASE,
)
_PII_BALANCE_LABELS = frozenset(
    {
        "余额",
        "可用余额",
        "账户余额",
        "钱包余额",
        "咖啡钱包",
        "优惠券",
        "咖啡卡券",
        "好运卡",
        "零钱",
        "红包",
        "储值余额",
        "balance",
        "wallet",
        "coupons",
    }
)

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


def _parse_mobile_bounds(raw: str) -> tuple[int, int, int, int] | None:
    m = _MOBILE_BOUNDS_RE.match(raw or "")
    if not m:
        return None
    x1, y1, x2, y2 = map(int, m.groups())
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def _redact_mobile_string(
    raw: str,
    *,
    synthetic_user: str,
    extra_patterns: list[re.Pattern[str]],
    allow_numeric_order_id: bool = True,
) -> tuple[str, list[str]]:
    """Apply mobile PII rules to a single string and return `(redacted, hit_categories)`."""
    if not raw:
        return raw, []
    out = raw
    cats: list[str] = []

    out, n = _CN_PHONE_11_RE.subn("13800000000", out)
    if n:
        cats.append("cn_phone_11digit")

    out, n = _CN_PHONE_MASKED_RE.subn("138****0000", out)
    if n:
        cats.append("masked_cn_phone")

    out, n = _EMAIL_RE.subn("demo@example.local", out)
    if n:
        cats.append("email")

    out, n = _GENERATED_HANDLE_RE.subn(synthetic_user, out)
    if n:
        cats.append("generated_handle")

    out, n = _WALLET_BALANCE_INLINE_RE.subn(r"\g<lbl>\g<sep>0\g<unit>", out)
    if n:
        cats.append("wallet_coupon_balance")

    if allow_numeric_order_id:
        out, n = _MOBILE_ORDER_ID_RE.subn("2026010100000000", out)
        if n:
            cats.append("order_id")

    for pat in extra_patterns:
        out, n = pat.subn(synthetic_user, out)
        if n and "extra_term" not in cats:
            cats.append("extra_term")

    return out, cats


def _redact_json_obj(
    obj: Any,
    *,
    synthetic_user: str,
    extra_patterns: list[re.Pattern[str]],
    counts: dict[str, int],
    parent_key: str = "",
) -> tuple[Any, int]:
    if isinstance(obj, str):
        # Avoid corrupting file paths / timestamps / hashes in JSON metadata
        if parent_key.lower() in {"png", "xml", "path", "screenshot", "capture_dir", "sha256", "timestamp", "generated_at"}:
            return obj, 0
        allow_oid = parent_key.lower() not in {"png_bytes", "bytes", "size", "mtime", "epoch"}
        redacted, cats = _redact_mobile_string(
            obj,
            synthetic_user=synthetic_user,
            extra_patterns=extra_patterns,
            allow_numeric_order_id=allow_oid,
        )
        if redacted != obj:
            for c in cats:
                counts[c] = counts.get(c, 0) + 1
            return redacted, 1
        return obj, 0
    if isinstance(obj, list):
        total = 0
        out_list = []
        for item in obj:
            v, c = _redact_json_obj(
                item,
                synthetic_user=synthetic_user,
                extra_patterns=extra_patterns,
                counts=counts,
                parent_key=parent_key,
            )
            out_list.append(v)
            total += c
        return out_list, total
    if isinstance(obj, dict):
        total = 0
        out_dict = {}
        for k, v in obj.items():
            nv, c = _redact_json_obj(
                v,
                synthetic_user=synthetic_user,
                extra_patterns=extra_patterns,
                counts=counts,
                parent_key=str(k),
            )
            out_dict[k] = nv
            total += c
        return out_dict, total
    return obj, 0


def _redact_png_boxes(
    png_path: Path,
    boxes: list[tuple[int, int, int, int]],
    *,
    xml_max_w: int = 0,
    xml_max_h: int = 0,
) -> int:
    """Paint clean frosted + neutral solid redaction boxes over PII XML node coordinates on `png_path`."""
    if not boxes or not png_path.is_file():
        return 0
    from PIL import Image, ImageDraw, ImageFilter

    with Image.open(png_path).convert("RGB") as im:
        iw, ih = im.size
        sx = (iw / float(xml_max_w)) if (xml_max_w > 0 and abs(xml_max_w - iw) > 12) else 1.0
        sy = (ih / float(xml_max_h)) if (xml_max_h > 0 and abs(xml_max_h - ih) > 12) else 1.0
        out = im.copy()
        draw = ImageDraw.Draw(out)
        painted = 0
        for x1, y1, x2, y2 in boxes:
            rx1 = max(0, min(iw - 1, int(round(x1 * sx)) - 2))
            ry1 = max(0, min(ih - 1, int(round(y1 * sy)) - 2))
            rx2 = max(rx1 + 1, min(iw, int(round(x2 * sx)) + 2))
            ry2 = max(ry1 + 1, min(ih, int(round(y2 * sy)) + 2))
            # Skip full-screen wrappers if a malformed box ever slips through
            if (rx2 - rx1) >= int(iw * 0.96) and (ry2 - ry1) >= int(ih * 0.60):
                continue
            # Frosted blur + clean neutral opaque cover so zero original PII pixels survive
            region = out.crop((rx1, ry1, rx2, ry2)).filter(ImageFilter.GaussianBlur(radius=10))
            out.paste(region, (rx1, ry1))
            draw.rectangle([rx1, ry1, rx2, ry2], fill=(238, 240, 244), outline=(214, 218, 224), width=1)
            painted += 1
        if painted:
            out.save(png_path, format="PNG")
    return painted


def sanitize_mobile_capture_dir(
    capture_dir: Path,
    *,
    redact_images: bool = True,
    extra_terms: list[str] | tuple[str, ...] | None = None,
    synthetic_user: str = "Demo User",
) -> dict[str, Any]:
    """Scan Android `*.xml` & `*.json` captures for user PII, redact text in-place, and paint clean
    neutral redaction boxes over the exact XML `bounds` on corresponding `.png` screenshots so Builder
    and Verifier VLMs NEVER see raw user PII.
    """
    capture_dir = Path(capture_dir).resolve()
    extra_patterns = [
        re.compile(re.escape(t.strip()), re.IGNORECASE)
        for t in (extra_terms or ())
        if isinstance(t, str) and len(t.strip()) >= 2
    ]

    category_counts: dict[str, int] = {}
    xml_files_scanned = 0
    xml_files_redacted = 0
    json_files_scanned = 0
    json_files_redacted = 0
    png_files_redacted = 0
    total_text_replacements = 0
    total_image_boxes = 0
    redacted_regions_by_file: dict[str, list[list[int]]] = {}

    # 1. Scan & redact Android uiautomator XML files (+ collect exact bounding boxes for paired PNGs)
    for xml_path in sorted(capture_dir.rglob("*.xml")):
        if not xml_path.is_file() or xml_path.name.startswith("."):
            continue
        xml_files_scanned += 1
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception:
            continue

        xml_changed = False
        pii_boxes: list[tuple[int, int, int, int]] = []
        max_x, max_y = 0, 0
        seen_box: set[tuple[int, int, int, int]] = set()

        def _record_box(b: tuple[int, int, int, int] | None) -> None:
            if b and b not in seen_box:
                seen_box.add(b)
                pii_boxes.append(b)

        for node in root.iter("node"):
            b = _parse_mobile_bounds(node.attrib.get("bounds", ""))
            if b:
                max_x = max(max_x, b[2])
                max_y = max(max_y, b[3])
            for attr in ("text", "content-desc"):
                val = node.attrib.get(attr) or ""
                if not val.strip():
                    continue
                redacted, cats = _redact_mobile_string(
                    val,
                    synthetic_user=synthetic_user,
                    extra_patterns=extra_patterns,
                    allow_numeric_order_id=True,
                )
                if redacted != val:
                    node.attrib[attr] = redacted
                    xml_changed = True
                    total_text_replacements += 1
                    for c in cats:
                        category_counts[c] = category_counts.get(c, 0) + 1
                    _record_box(b)

        # Sibling wallet/coupon numeric balance detection inside same parent container
        # (e.g. Luckin mine_tab.xml: <TextView text="2"/><TextView text="张"/><TextView text="优惠券"/>)
        for parent in root.iter("node"):
            children = [c for c in list(parent) if c.tag == "node"]
            if len(children) < 2:
                continue
            has_balance_label = any(
                (c.attrib.get("text") or "").strip().lower() in _PII_BALANCE_LABELS
                for c in children
            )
            if not has_balance_label:
                continue
            for c in children:
                t = (c.attrib.get("text") or "").strip()
                if re.fullmatch(r"[¥￥$£€]?\s*\d+(?:\.\d+)?", t) and t not in ("0", "0.0", "0.00", "¥0", "¥0.00"):
                    c.attrib["text"] = re.sub(r"\d+(?:\.\d+)?", "0", t)
                    xml_changed = True
                    total_text_replacements += 1
                    category_counts["wallet_coupon_balance"] = category_counts.get("wallet_coupon_balance", 0) + 1
                    _record_box(_parse_mobile_bounds(c.attrib.get("bounds", "")))

        if xml_changed:
            xml_files_redacted += 1
            tree.write(xml_path, encoding="utf-8", xml_declaration=True)

        if redact_images and pii_boxes:
            png_candidates = [
                xml_path.with_suffix(".png"),
                capture_dir / "screenshots" / f"{xml_path.stem}.png",
            ]
            png_path = next((p for p in png_candidates if p.is_file()), None)
            if png_path is not None:
                painted = _redact_png_boxes(png_path, pii_boxes, xml_max_w=max_x, xml_max_h=max_y)
                if painted > 0:
                    png_files_redacted += 1
                    total_image_boxes += painted
                    rel_png = png_path.relative_to(capture_dir).as_posix()
                    redacted_regions_by_file[rel_png] = [list(b) for b in pii_boxes]

    # 2. Scan & redact JSON artifacts under capture_dir (skipping privacy reports themselves)
    for json_path in sorted(capture_dir.rglob("*.json")):
        if not json_path.is_file() or json_path.name.startswith("."):
            continue
        if json_path.name in {"privacy_denylist.json", "privacy_sanitization_report.json", "pii_audit_redacted.json"}:
            continue
        json_files_scanned += 1
        try:
            raw_obj = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        new_obj, reps = _redact_json_obj(
            raw_obj,
            synthetic_user=synthetic_user,
            extra_patterns=extra_patterns,
            counts=category_counts,
        )
        if reps > 0:
            json_files_redacted += 1
            total_text_replacements += reps
            json_path.write_text(json.dumps(new_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "status": "sanitized" if (xml_files_redacted or json_files_redacted or png_files_redacted) else "clean",
        "capture_dir": str(capture_dir),
        "synthetic_user": synthetic_user,
        "xml_files_scanned": xml_files_scanned,
        "xml_files_redacted": xml_files_redacted,
        "json_files_scanned": json_files_scanned,
        "json_files_redacted": json_files_redacted,
        "png_files_redacted": png_files_redacted,
        "total_text_replacements": total_text_replacements,
        "total_image_boxes_redacted": total_image_boxes,
        "findings_by_category": category_counts,
        "redacted_regions_by_file": redacted_regions_by_file,
    }
