#!/usr/bin/env python3
"""Deterministic DSW World-Readiness & Multi-Resident Isolation Preflight Gate.

Audits a standalone Web-Anything Flask + SQLite site against the official Digital Society World
standards synced under ``docs/dsw-standards/``:
  1. Default signed-in entry (no blocking login wall)
  2. Multi-resident request header isolation (``X-DSW-Resident`` / ``X-DSW-World`` / ``X-DSW-Device``),
     unseen-resident graceful first-use defaults, and strictly read-only passive ``GET``
  3. ``dsw_manifest.json`` / ``manifest.json`` validation against ``app_bundle.schema.json``
  4. SQLite schema & determinism hygiene (zero raw ``BLOB`` columns, no ``uuid4()``, ``DSW_SITE_INSTANCE``)
  5. Cookie / ``localStorage`` / ``sessionStorage`` / module-global cross-resident bleed scan
  6. OS Shell & a11y hygiene (no root/content ``user-select: none``, no ``setInterval`` backend writes,
     no engine jargon leaks, accessible icon-only buttons)

By default runs in advisory mode (exits 0 while writing full structured findings + repair candidates
for the Builder/Verifier loop). Pass ``--strict`` to fail non-zero when core blockers are detected.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from typing import Any


SCHEMA_REQUIRED_KEYS = (
    "bundle_id",
    "name",
    "version",
    "domain",
    "surfaces",
    "world_sdk_hooks",
    "schema_file",
    "api_contract_file",
)
BUNDLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-_]{1,63}$")
SHARE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
VALID_ORIGINS = {"handcrafted", "factory_mobile", "factory_web", "factory_pc"}
VALID_SURFACES = {"mobile", "pc", "web"}
VALID_SDK_HOOKS = {"auth", "clock", "vfs", "objects", "wallet", "notify", "calendar", "share", "location"}
VALID_PERMISSIONS = {"photos", "contacts", "location"}
VALID_ROUTE_OBJ = {"required", "optional", "none"}
VALID_SHARE_ACCEPTS = {"text", "link", "file"}

SKIP_DIR_NAMES = {
    "__pycache__",
    ".git",
    "vendor",
    "node_modules",
    "instance",
    "instance_seed",
    "sdk-output",
}

LOCAL_STORAGE_AUTH_RE = re.compile(
    r"\b(?:localStorage|sessionStorage)\.(?:setItem|getItem)\s*\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
SENSITIVE_STORAGE_KEY_RE = re.compile(
    r"(?:auth|token|session|user|resident|account|login|profile|cart|fav|favorite|bookmark|order|draft|uid|persona)",
    re.IGNORECASE,
)
UUID4_RE = re.compile(r"\buuid4\s*\(")
FLASK_SESSION_WRITE_RE = re.compile(r"\bsession\s*\[\s*['\"][^'\"]+['\"]\s*\]\s*=")
MODULE_GLOBAL_USER_RE = re.compile(
    r"^(?:CURRENT_USER|ACTIVE_USER|LOGGED_IN_USER|CURRENT_RESIDENT)\s*=",
    re.MULTILINE,
)
USER_SELECT_NONE_RULE_RE = re.compile(
    r"([^{};@]+)\{[^}]*user-select\s*:\s*none\b[^}]*\}",
    re.IGNORECASE | re.DOTALL,
)
FORBIDDEN_USER_SELECT_SEL_RE = re.compile(
    r"(?:^|[\s,>+~])(?:html|body|main|article|p|\.chat|\.message|\.msg-bubble|\.bubble|\.doc-body|\.content)(?:$|[\s,.:#\[>+~])",
    re.IGNORECASE,
)
SET_INTERVAL_WRITE_RE = re.compile(
    r"\bsetInterval\s*\([\s\S]{0,600}?\bfetch\s*\([\s\S]{0,250}?method\s*:\s*['\"](?:POST|PUT|DELETE|PATCH)['\"]",
    re.IGNORECASE,
)
ENGINE_JARGON_RE = re.compile(
    r"\b(?:WorldVFS|WorldObjects|WorldLedger|SIM-USER|Local Simulation|mock\s+sqlite)\b",
    re.IGNORECASE,
)
ICON_BUTTON_RE = re.compile(r"<button\b([^>]*)>([\s\S]*?)</button>", re.IGNORECASE)


def _iter_site_files(site_dir: Path, suffixes: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    for p in sorted(site_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in suffixes:
            continue
        rel_parts = p.relative_to(site_dir).parts
        if any(part in SKIP_DIR_NAMES or part.startswith("sdk-output") for part in rel_parts):
            continue
        out.append(p)
    return out


def validate_dsw_manifest(site_dir: Path) -> dict[str, Any]:
    """Validate dsw_manifest.json or manifest.json against contracts/schemas/app_bundle.schema.json."""
    cand = site_dir / "dsw_manifest.json"
    if not cand.is_file():
        alt = site_dir / "manifest.json"
        if alt.is_file():
            cand = alt
        else:
            return {
                "status": "missing",
                "file": None,
                "errors": ["Missing dsw_manifest.json (or manifest.json) conforming to app_bundle.schema.json"],
            }
    try:
        doc = json.loads(cand.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"status": "failed", "file": cand.name, "errors": [f"Invalid JSON in {cand.name}: {exc}"]}

    if not isinstance(doc, dict):
        return {"status": "failed", "file": cand.name, "errors": ["Manifest root must be a JSON object"]}

    errors: list[str] = []
    for req in SCHEMA_REQUIRED_KEYS:
        if req not in doc or doc[req] is None:
            errors.append(f"Missing required field '{req}'")

    bid = doc.get("bundle_id")
    if isinstance(bid, str) and not BUNDLE_ID_RE.fullmatch(bid):
        errors.append(f"Invalid bundle_id '{bid}' (must match ^[a-z0-9][a-z0-9-_]{{1,63}}$)")
    elif bid is not None and not isinstance(bid, str):
        errors.append("bundle_id must be a string")

    origin = doc.get("origin")
    if origin is not None and origin not in VALID_ORIGINS:
        errors.append(f"Invalid origin '{origin}' (allowed: {sorted(VALID_ORIGINS)})")

    surfaces = doc.get("surfaces")
    if not isinstance(surfaces, list) or not surfaces:
        errors.append("surfaces must be a non-empty array")
    else:
        bad_surf = [s for s in surfaces if s not in VALID_SURFACES]
        if bad_surf:
            errors.append(f"Invalid surfaces entries: {bad_surf}")

    hooks = doc.get("world_sdk_hooks")
    if not isinstance(hooks, list):
        errors.append("world_sdk_hooks must be an array")
    else:
        bad_hooks = [h for h in hooks if h not in VALID_SDK_HOOKS]
        if bad_hooks:
            errors.append(f"Invalid world_sdk_hooks entries: {bad_hooks}")

    perms = doc.get("permissions")
    if perms is not None:
        if not isinstance(perms, list):
            errors.append("permissions must be an array")
        else:
            for idx, item in enumerate(perms):
                if not isinstance(item, dict):
                    errors.append(f"permissions[{idx}] must be an object")
                    continue
                if item.get("name") not in VALID_PERMISSIONS:
                    errors.append(f"permissions[{idx}].name invalid: {item.get('name')!r}")
                purpose = item.get("purpose")
                if not isinstance(purpose, str) or not (2 <= len(purpose) <= 160):
                    errors.append(f"permissions[{idx}].purpose must be 2..160 chars")

    routes = doc.get("routes")
    if routes is not None:
        if not isinstance(routes, dict):
            errors.append("routes must be an object")
        else:
            for rname, rcfg in routes.items():
                if not isinstance(rcfg, dict):
                    errors.append(f"routes.{rname} must be an object")
                    continue
                if "object_id" in rcfg and rcfg["object_id"] not in VALID_ROUTE_OBJ:
                    errors.append(f"routes.{rname}.object_id invalid: {rcfg['object_id']!r}")

    targets = doc.get("share_targets")
    if targets is not None:
        if not isinstance(targets, list):
            errors.append("share_targets must be an array")
        else:
            for idx, st in enumerate(targets):
                if not isinstance(st, dict):
                    errors.append(f"share_targets[{idx}] must be an object")
                    continue
                sid = st.get("id")
                if not isinstance(sid, str) or not SHARE_ID_RE.fullmatch(sid):
                    errors.append(f"share_targets[{idx}].id invalid: {sid!r}")
                accepts = st.get("accepts")
                if not isinstance(accepts, list) or not accepts or any(a not in VALID_SHARE_ACCEPTS for a in accepts):
                    errors.append(f"share_targets[{idx}].accepts invalid: {accepts!r}")
                if not isinstance(st.get("label"), str) or not st["label"]:
                    errors.append(f"share_targets[{idx}].label required")
                if not isinstance(st.get("route"), str) or not st["route"]:
                    errors.append(f"share_targets[{idx}].route required")

    return {
        "status": "passed" if not errors else "failed",
        "file": cand.name,
        "bundle_id": doc.get("bundle_id"),
        "surfaces": doc.get("surfaces"),
        "world_sdk_hooks": doc.get("world_sdk_hooks"),
        "errors": errors,
    }


def _find_seed_db(site_dir: Path) -> Path | None:
    for rel in ("instance_seed/seed.db", "seed.db", "instance/app.db"):
        p = site_dir / rel
        if p.is_file() and p.stat().st_size > 0:
            return p
    return None


def audit_database_schema_and_code(site_dir: Path) -> dict[str, Any]:
    """Inspect SQLite schema for BLOBs / resident scoping and Python code for determinism & DSW hooks."""
    blob_columns: list[str] = []
    tables_checked: list[str] = []
    resident_scoped_tables: list[str] = []

    db_path = _find_seed_db(site_dir)
    if db_path is not None:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            for tbl in tables:
                tables_checked.append(tbl)
                cols = conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()
                col_names = [str(c[1]).lower() for c in cols]
                for c in cols:
                    ctype = str(c[2] or "").upper()
                    if "BLOB" in ctype:
                        blob_columns.append(f"{tbl}.{c[1]}")
                if any(cn in {"resident_id", "owner_resident_id", "actor_id", "user_id", "uid"} for cn in col_names):
                    resident_scoped_tables.append(tbl)
        finally:
            conn.close()

    py_files = [
        p
        for p in _iter_site_files(site_dir, (".py",))
        if not any(part in {"tests", "tools"} for part in p.relative_to(site_dir).parts)
        and not p.name.startswith("test_")
    ]
    uuid4_hits: list[str] = []
    flask_session_write_hits: list[str] = []
    module_global_user_hits: list[str] = []
    reads_dsw_resident_header = False
    reads_dsw_world_header = False
    honors_dsw_instance_env = False

    for pf in py_files:
        rel = str(pf.relative_to(site_dir))
        txt = pf.read_text(encoding="utf-8", errors="ignore")
        if "X-DSW-Resident" in txt or "x-dsw-resident" in txt.lower():
            reads_dsw_resident_header = True
        if "X-DSW-World" in txt or "x-dsw-world" in txt.lower():
            reads_dsw_world_header = True
        if "DSW_SITE_INSTANCE" in txt:
            honors_dsw_instance_env = True
        try:
            tree = ast.parse(txt, filename=rel)
        except SyntaxError:
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    is_uuid4 = (isinstance(fn, ast.Name) and fn.id == "uuid4") or (
                        isinstance(fn, ast.Attribute) and fn.attr == "uuid4"
                    )
                    if is_uuid4:
                        uuid4_hits.append(f"{rel}:{node.lineno}")
                elif isinstance(node, ast.Assign):
                    for tgt in node.targets:
                        if (
                            isinstance(tgt, ast.Subscript)
                            and isinstance(tgt.value, ast.Name)
                            and tgt.value.id == "session"
                        ):
                            flask_session_write_hits.append(f"{rel}:{node.lineno}")
            for top in tree.body:
                if isinstance(top, ast.Assign):
                    for tgt in top.targets:
                        if isinstance(tgt, ast.Name) and tgt.id in {
                            "CURRENT_USER",
                            "ACTIVE_USER",
                            "LOGGED_IN_USER",
                            "CURRENT_RESIDENT",
                        }:
                            module_global_user_hits.append(f"{rel}:{top.lineno}")
        else:
            for m in UUID4_RE.finditer(txt):
                line_no = txt[: m.start()].count("\n") + 1
                uuid4_hits.append(f"{rel}:{line_no}")
            for m in FLASK_SESSION_WRITE_RE.finditer(txt):
                line_no = txt[: m.start()].count("\n") + 1
                flask_session_write_hits.append(f"{rel}:{line_no}")
            for m in MODULE_GLOBAL_USER_RE.finditer(txt):
                line_no = txt[: m.start()].count("\n") + 1
                module_global_user_hits.append(f"{rel}:{line_no}")

    return {
        "seed_db": str(db_path.relative_to(site_dir)) if db_path else None,
        "table_count": len(tables_checked),
        "blob_columns": blob_columns,
        "resident_scoped_tables": resident_scoped_tables,
        "uuid4_hits": uuid4_hits[:15],
        "flask_session_write_hits": flask_session_write_hits[:15],
        "module_global_user_hits": module_global_user_hits[:10],
        "reads_dsw_resident_header": reads_dsw_resident_header,
        "reads_dsw_world_header": reads_dsw_world_header,
        "honors_dsw_instance_env": honors_dsw_instance_env,
    }


def audit_client_and_shell_hygiene(site_dir: Path) -> dict[str, Any]:
    """Scan JS, CSS, and HTML templates for client-storage bleed, clipboard blocks, timer writes, and a11y."""
    storage_leaks: list[dict[str, str]] = []
    interval_write_hits: list[str] = []
    user_select_blocks: list[dict[str, str]] = []
    jargon_hits: list[dict[str, str]] = []
    unlabeled_icon_buttons: list[str] = []

    js_and_html = _iter_site_files(site_dir, (".js", ".html"))
    for fp in js_and_html:
        rel = str(fp.relative_to(site_dir))
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        for m in LOCAL_STORAGE_AUTH_RE.finditer(txt):
            key = m.group(1)
            if SENSITIVE_STORAGE_KEY_RE.search(key):
                line_no = txt[: m.start()].count("\n") + 1
                storage_leaks.append({"file": f"{rel}:{line_no}", "key": key})
        for m in SET_INTERVAL_WRITE_RE.finditer(txt):
            line_no = txt[: m.start()].count("\n") + 1
            interval_write_hits.append(f"{rel}:{line_no}")

    css_and_html = _iter_site_files(site_dir, (".css", ".html"))
    for fp in css_and_html:
        rel = str(fp.relative_to(site_dir))
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        if "user-select" not in txt.lower():
            continue
        blocks = [txt] if fp.suffix.lower() == ".css" else re.findall(r"<style[^>]*>([\s\S]*?)</style>", txt, re.I)
        for css_text in blocks:
            low = css_text.lower()
            pos = 0
            while True:
                idx = low.find("user-select", pos)
                if idx == -1:
                    break
                pos = idx + 11
                tail = low[pos : pos + 24]
                if not re.match(r"\s*:\s*none\b", tail):
                    continue
                open_brace = css_text.rfind("{", max(0, idx - 600), idx)
                if open_brace == -1:
                    continue
                prev_end = max(
                    css_text.rfind("}", max(0, open_brace - 300), open_brace),
                    css_text.rfind(";", max(0, open_brace - 300), open_brace),
                )
                sel = " ".join(css_text[prev_end + 1 : open_brace].split())
                if sel and not sel.startswith("@") and FORBIDDEN_USER_SELECT_SEL_RE.search(sel):
                    user_select_blocks.append({"file": rel, "selector": sel[:100]})
                    if len(user_select_blocks) >= 15:
                        break

    html_files = _iter_site_files(site_dir, (".html",))
    for fp in html_files:
        rel = str(fp.relative_to(site_dir))
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        # Strip <script> and <style> before checking visible text leaks
        stripped = re.sub(r"<(?:script|style)[^>]*>[\s\S]*?</(?:script|style)>", "", txt, flags=re.I)
        for m in ENGINE_JARGON_RE.finditer(stripped):
            jargon_hits.append({"file": rel, "token": m.group(0)})
            if len(jargon_hits) >= 15:
                break
        for m in ICON_BUTTON_RE.finditer(stripped):
            attrs, inner = m.group(1), m.group(2)
            if re.search(r"\b(?:aria-label|title)\s*=", attrs, re.I):
                continue
            plain = re.sub(r"<[^>]+>", "", inner)
            plain = re.sub(r"\{\{[^}]*\}\}|\{%[^%]*%\}", "x", plain)
            plain = re.sub(r"[\s&nbsp;×✕✕✕✕✕✓✕✕‹›←→▲▼▶⏸⛶⋮☰]+", "", plain)
            if not plain and "<svg" in inner.lower():
                line_no = stripped[: m.start()].count("\n") + 1
                unlabeled_icon_buttons.append(f"{rel}:{line_no}")
                if len(unlabeled_icon_buttons) >= 20:
                    break

    return {
        "sensitive_client_storage_hits": storage_leaks[:20],
        "set_interval_write_hits": interval_write_hits[:10],
        "root_or_content_user_select_none": user_select_blocks[:15],
        "engine_jargon_hits": jargon_hits[:15],
        "unlabeled_icon_buttons": unlabeled_icon_buttons[:20],
    }


_LIVE_PROBE_SCRIPT = r"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

site_dir = Path(sys.argv[1]).resolve()
surface_mode = sys.argv[2]
sys.path.insert(0, str(site_dir))

import app as mod
flask_app = mod.create_app() if hasattr(mod, "create_app") else mod.app
client = flask_app.test_client()

def snapshot_dbs():
    out = {}
    roots = [site_dir / "instance"]
    inst_env = os.environ.get("DSW_SITE_INSTANCE", "").strip()
    if inst_env:
        roots.append(Path(inst_env))
    for r in roots:
        if r.is_dir():
            for p in sorted(r.glob("*.db")):
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(site_dir.glob("*.db")):
        if p.name != "seed.db":
            out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out

rules = {r.rule for r in flask_app.url_map.iter_rules()}
entry_route = "/m" if (surface_mode == "mobile-only" and "/m" in rules) else "/"

# 1. Default signed-in entry check (no login wall redirect)
r0 = client.get(entry_route, follow_redirects=False)
loc0 = (r0.headers.get("Location") or "").lower()
redirected_to_login = (300 <= r0.status_code < 400) and any(k in loc0 for k in ("/login", "/signin", "/auth"))
r_entry = client.get(entry_route, follow_redirects=True)
entry_html = r_entry.get_data(as_text=True)
has_password_input = bool(re.search(r'<input[^>]+type=["\']password["\']', entry_html, re.I))
text_only = re.sub(r"<(?:script|style)[^>]*>[\s\S]*?</(?:script|style)>", "", entry_html, flags=re.I)
text_only = re.sub(r"<[^>]+>", " ", text_only)
text_len = len(re.sub(r"\s+", " ", text_only).strip())
login_wall_detected = redirected_to_login or r_entry.status_code in (401, 403) or (has_password_input and text_len < 240)

# 2. Multi-resident header probe + passive GET read-only DB invariant
db_before_get = snapshot_dbs()
alice_hdrs = {
    "X-DSW-Resident": "__dsw_probe_alice__",
    "X-DSW-World": "w_dsw_probe",
    "X-DSW-Device": "mobile" if surface_mode == "mobile-only" else "web",
}
bob_hdrs = {
    "X-DSW-Resident": "__dsw_probe_bob__",
    "X-DSW-World": "w_dsw_probe",
    "X-DSW-Device": "mobile" if surface_mode == "mobile-only" else "web",
}
r_alice = client.get(entry_route, headers=alice_hdrs, follow_redirects=True)
r_bob = client.get(entry_route, headers=bob_hdrs, follow_redirects=True)
me_alice = client.get("/api/me", headers=alice_hdrs) if "/api/me" in rules else None
me_bob = client.get("/api/me", headers=bob_hdrs) if "/api/me" in rules else None
db_after_get = snapshot_dbs()
readonly_get_ok = (db_before_get == db_after_get)

# 3. Live cross-resident private state isolation test when /api/preferences is exposed
pref_isolation = {"tested": False, "passed": None, "detail": "no /api/preferences endpoint"}
if "/api/preferences" in rules:
    sentinel = "alice_private_sentinel_9917"
    w_res = client.post("/api/preferences", json={"__dsw_probe_key": sentinel}, headers=alice_hdrs)
    if w_res.status_code < 300:
        g_alice = client.get("/api/preferences", headers=alice_hdrs).get_data(as_text=True)
        g_bob = client.get("/api/preferences", headers=bob_hdrs).get_data(as_text=True)
        alice_sees = sentinel in g_alice
        bob_leaks = sentinel in g_bob
        pref_isolation = {
            "tested": True,
            "passed": bool(alice_sees and not bob_leaks),
            "alice_sees_own_write": alice_sees,
            "bob_sees_alice_write": bob_leaks,
        }
        # Clean reset after write probe
        if "/_reset" in rules:
            client.post("/_reset")
        elif "/api/reset" in rules:
            client.post("/api/reset")
        after_reset = client.get("/api/preferences", headers=alice_hdrs).get_data(as_text=True)
        pref_isolation["cleared_after_reset"] = sentinel not in after_reset

me_distinguishes = None
if me_alice is not None and me_bob is not None and me_alice.status_code == 200 and me_bob.status_code == 200:
    a_txt = me_alice.get_data(as_text=True)
    b_txt = me_bob.get_data(as_text=True)
    me_distinguishes = ("__dsw_probe_alice__" in a_txt) and ("__dsw_probe_bob__" in b_txt) and (a_txt != b_txt)

print(json.dumps({
    "entry_route": entry_route,
    "entry_status": r_entry.status_code,
    "entry_text_len": text_len,
    "login_wall_detected": login_wall_detected,
    "alice_status": r_alice.status_code,
    "bob_status": r_bob.status_code,
    "readonly_get_ok": readonly_get_ok,
    "api_me_distinguishes_residents": me_distinguishes,
    "pref_isolation": pref_isolation,
}, ensure_ascii=False))
"""


def run_live_http_probe(site_dir: Path, *, surface_mode: str = "web") -> dict[str, Any]:
    """Run live Flask test_client probes inside an isolated subprocess with a temp DSW_SITE_INSTANCE."""
    with tempfile.TemporaryDirectory(prefix="dsw_readiness_") as tmp_inst:
        env = os.environ.copy()
        env["DSW_SITE_INSTANCE"] = tmp_inst
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            proc = subprocess.run(
                [sys.executable, "-B", "-c", _LIVE_PROBE_SCRIPT, str(site_dir), surface_mode],
                cwd=str(site_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except Exception as exc:
            return {"ok": False, "error": f"probe execution failed: {exc}"}
        if proc.returncode != 0:
            return {
                "ok": False,
                "error": (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[-500:],
            }
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        for ln in reversed(lines):
            if ln.startswith("{") and ln.endswith("}"):
                try:
                    data = json.loads(ln)
                    data["ok"] = True
                    return data
                except Exception:
                    continue
        return {"ok": False, "error": f"unparseable probe output: {proc.stdout[-300:]}"}


def run_dsw_readiness_preflight(
    site_dir: Path,
    *,
    surface_mode: str = "web",
    strict: bool = False,
) -> dict[str, Any]:
    t0 = time.time()
    site_dir = site_dir.expanduser().resolve()

    manifest_res = validate_dsw_manifest(site_dir)
    db_code_res = audit_database_schema_and_code(site_dir)
    client_res = audit_client_and_shell_hygiene(site_dir)
    live_res = run_live_http_probe(site_dir, surface_mode=surface_mode)

    p0_blockers: list[str] = []
    advisory_warnings: list[str] = []
    repair_candidates: list[dict[str, Any]] = []

    def _add_issue(code: str, gate: str, route: str, expected: str, observed: str, *, blocking: bool) -> None:
        if blocking:
            p0_blockers.append(f"{code}: {observed}")
        else:
            advisory_warnings.append(f"{code}: {observed}")
        repair_candidates.append(
            {
                "id": code,
                "priority": "P0" if blocking else "P1",
                "gate": gate,
                "severity": "critical" if blocking else "minor",
                "routing_action": "local_repair",
                "route": route,
                "expected": expected,
                "observed": observed,
                "evidence_paths": ["preflight-dsw-readiness.json"],
            }
        )

    # 1. Default signed-in entry & live probe
    if not live_res.get("ok"):
        _add_issue(
            "DSW-01-probe-error",
            "dsw_live_probe",
            "/",
            "App boots cleanly in isolated Flask test_client under DSW_SITE_INSTANCE",
            str(live_res.get("error") or "live probe failed"),
            blocking=True,
        )
    else:
        if live_res.get("login_wall_detected"):
            _add_issue(
                "DSW-02-login-wall",
                "default_signed_in_entry",
                str(live_res.get("entry_route") or "/"),
                "App opens directly in default signed-in state without a blocking login wall (REFERENCE_DEMO_STANDARD Rule 6)",
                f"Entry route {live_res.get('entry_route')} triggered login wall / auth gate (status={live_res.get('entry_status')})",
                blocking=True,
            )
        if live_res.get("alice_status") != 200 or live_res.get("bob_status") != 200:
            _add_issue(
                "DSW-03-unseen-resident-crash",
                "multi_resident_isolation",
                str(live_res.get("entry_route") or "/"),
                "Unseen X-DSW-Resident headers render normal first-use HTTP 200 (never 500/404)",
                f"alice={live_res.get('alice_status')}, bob={live_res.get('bob_status')}",
                blocking=True,
            )
        if live_res.get("readonly_get_ok") is False:
            _add_issue(
                "DSW-04-mutating-get",
                "readonly_get_invariant",
                str(live_res.get("entry_route") or "/"),
                "Passive GET requests must be strictly read-only and never mutate SQLite (REFERENCE_DEMO_STANDARD Rule 3)",
                "Runtime SQLite file hash changed during passive GET requests",
                blocking=strict,
            )
        pi = live_res.get("pref_isolation") or {}
        if pi.get("tested") and not pi.get("passed"):
            _add_issue(
                "DSW-05-cross-resident-bleed",
                "multi_resident_isolation",
                "/api/preferences",
                "Private state written by resident A must be visible to A and invisible to resident B",
                json.dumps(pi, ensure_ascii=False),
                blocking=True,
            )
        if live_res.get("api_me_distinguishes_residents") is False:
            _add_issue(
                "DSW-05b-actor-not-distinguished",
                "multi_resident_isolation",
                "/api/me",
                "/api/me must reflect distinct X-DSW-Resident identities",
                "Responses for alice and bob did not distinguish X-DSW-Resident headers",
                blocking=True,
            )

    # 2. Multi-resident header & DSW_SITE_INSTANCE readiness
    if not db_code_res["reads_dsw_resident_header"]:
        _add_issue(
            "DSW-06-no-resident-header",
            "multi_resident_header_support",
            "/",
            "App reads X-DSW-Resident request header (cookie-free WorldAuth) instead of hardcoding a single user",
            "No X-DSW-Resident header lookup found in site Python modules",
            blocking=strict,
        )
    if not db_code_res["honors_dsw_instance_env"]:
        _add_issue(
            "DSW-07-no-instance-env",
            "dsw_site_instance_support",
            "/",
            "App honors DSW_SITE_INSTANCE env var for isolated per-world/per-resident runtime SQLite DB",
            "DSW_SITE_INSTANCE not referenced in site Python modules",
            blocking=strict,
        )

    # 3. Manifest schema validation
    if manifest_res["status"] != "passed":
        _add_issue(
            "DSW-08-manifest-invalid",
            "dsw_manifest_contract",
            "dsw_manifest.json",
            "Site provides schema-valid dsw_manifest.json matching docs/dsw-standards/app_bundle.schema.json",
            "; ".join(manifest_res["errors"]),
            blocking=strict,
        )

    # 4. SQLite schema & determinism hygiene
    if db_code_res["blob_columns"]:
        _add_issue(
            "DSW-09-blob-column",
            "json_safe_sqlite",
            "instance_seed/seed.db",
            "Zero raw BLOB columns in SQLite tables (REFERENCE_DEMO_STANDARD Rule 2)",
            f"Found BLOB columns: {db_code_res['blob_columns']}",
            blocking=True,
        )
    if db_code_res["uuid4_hits"]:
        _add_issue(
            "DSW-10-nondeterministic-uuid4",
            "deterministic_ids",
            "/",
            "Use deterministic sequence IDs (next_id / AUTOINCREMENT), never uuid4() (REFERENCE_DEMO_STANDARD Rule 6)",
            f"uuid4() calls found at: {', '.join(db_code_res['uuid4_hits'][:5])}",
            blocking=strict,
        )
    if db_code_res["module_global_user_hits"]:
        _add_issue(
            "DSW-11-global-user-state",
            "multi_resident_isolation",
            "/",
            "Never store active user identity in module-level mutable globals",
            f"Module-level user globals found at: {', '.join(db_code_res['module_global_user_hits'])}",
            blocking=True,
        )

    # 5. Client storage / cookie auth bleed
    if client_res["sensitive_client_storage_hits"]:
        sample = [f"{h['file']}({h['key']})" for h in client_res["sensitive_client_storage_hits"][:5]]
        _add_issue(
            "DSW-12-client-storage-bleed",
            "cookie_free_multi_resident",
            "/",
            "Never persist auth/cart/favorites/orders/profile in localStorage or sessionStorage (causes cross-resident bleed)",
            f"Sensitive client storage keys: {', '.join(sample)}",
            blocking=strict,
        )
    if db_code_res["flask_session_write_hits"] and not db_code_res["reads_dsw_resident_header"]:
        _add_issue(
            "DSW-13-cookie-session-auth",
            "cookie_free_multi_resident",
            "/",
            "Use request-scoped X-DSW-Resident headers rather than browser cookie Flask session[...] writes",
            f"Flask session writes without X-DSW-Resident support at: {', '.join(db_code_res['flask_session_write_hits'][:5])}",
            blocking=strict,
        )

    # 6. OS Shell cooperation, timer determinism & a11y
    if client_res["set_interval_write_hits"]:
        _add_issue(
            "DSW-14-timer-backend-write",
            "deterministic_timers",
            "/",
            "Frontend setInterval must never trigger backend write APIs (REFERENCE_DEMO_STANDARD Rule 7)",
            f"setInterval + write fetch detected at: {', '.join(client_res['set_interval_write_hits'][:5])}",
            blocking=True,
        )
    if client_res["root_or_content_user_select_none"]:
        sample = [f"{h['file']}[{h['selector']}]" for h in client_res["root_or_content_user_select_none"][:5]]
        _add_issue(
            "DSW-15-user-select-none",
            "os_clipboard_cooperation",
            "/",
            "Do not apply user-select: none on root or readable content containers (blocks DSW WorldClipboard)",
            f"Blocking user-select: none rules: {', '.join(sample)}",
            blocking=strict,
        )
    if client_res["engine_jargon_hits"]:
        sample = [f"{h['file']}({h['token']})" for h in client_res["engine_jargon_hits"][:5]]
        _add_issue(
            "DSW-16-engine-jargon",
            "ui_craft_hygiene",
            "/",
            "Zero engine/developer jargon in visible UI templates (REFERENCE_DEMO_STANDARD Rule 10)",
            f"Found jargon tokens: {', '.join(sample)}",
            blocking=True,
        )
    if client_res["unlabeled_icon_buttons"]:
        _add_issue(
            "DSW-17-unlabeled-icon-buttons",
            "a11y_observable_controls",
            "/",
            "Icon-only <button> elements should carry aria-label or title (REFERENCE_DEMO_STANDARD Rule 10)",
            f"{len(client_res['unlabeled_icon_buttons'])} unlabeled icon buttons (e.g. {', '.join(client_res['unlabeled_icon_buttons'][:4])})",
            blocking=False,
        )

    status = "failed" if p0_blockers else ("passed_with_warnings" if advisory_warnings else "passed")
    return {
        "schema_version": 1,
        "site_id": site_dir.name,
        "surface_mode": surface_mode,
        "strict": strict,
        "status": status,
        "elapsed_ms": int((time.time() - t0) * 1000),
        "summary": {
            "p0_blocker_count": len(p0_blockers),
            "advisory_warning_count": len(advisory_warnings),
            "reads_dsw_resident_header": db_code_res["reads_dsw_resident_header"],
            "honors_dsw_instance_env": db_code_res["honors_dsw_instance_env"],
            "manifest_status": manifest_res["status"],
            "readonly_get_ok": live_res.get("readonly_get_ok"),
            "login_wall_detected": live_res.get("login_wall_detected"),
        },
        "p0_blockers": p0_blockers,
        "advisory_warnings": advisory_warnings,
        "checks": {
            "dsw_manifest_contract": manifest_res,
            "database_schema_and_code": db_code_res,
            "client_and_shell_hygiene": client_res,
            "live_http_probe": live_res,
        },
        "repair_candidates": repair_candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit a Web-Anything site for DSW world-readiness & multi-resident isolation")
    parser.add_argument("candidate_root", type=Path)
    parser.add_argument("output_json", type=Path)
    parser.add_argument("--surface-mode", choices=("web", "mobile-only"), default="web")
    parser.add_argument("--strict", action="store_true", help="Promote DSW readiness warnings to blocking P0 failures")
    args = parser.parse_args()

    report = run_dsw_readiness_preflight(
        args.candidate_root,
        surface_mode=args.surface_mode,
        strict=args.strict,
    )
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"DSW_READINESS site={report['site_id']} status={report['status']} "
        f"p0={report['summary']['p0_blocker_count']} warnings={report['summary']['advisory_warning_count']} "
        f"resident_hdr={report['summary']['reads_dsw_resident_header']} "
        f"manifest={report['summary']['manifest_status']}"
    )
    return 1 if report["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
