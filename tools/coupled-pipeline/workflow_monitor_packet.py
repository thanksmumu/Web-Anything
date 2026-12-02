#!/usr/bin/env python3
"""Build a credential-free status packet for the read-only SDK monitor."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


FORMAL_NAMES = {
    "build-result.json",
    "sdk-run.json",
    "verifier-result.json",
    "repair-package.json",
    "preflight-reset.json",
}
FORMAL_PREFIXES = ("candidate-freeze", "release-gate")
AUTH_TERMS = (
    "authorization_required",
    "auth_required",
    "captcha",
    "mfa",
    "验证码",
    "短信码",
    "风控",
)
SENSITIVE_KEY = re.compile(
    r"(?:api[_-]?key|token|cookie|password|secret|storage[_-]?state|credential|"
    r"passenger|document|phone)",
    re.IGNORECASE,
)
TEXT_EXTENSIONS = {".html", ".js", ".mjs", ".py", ".css", ".md", ".json"}
POLICY_PATTERNS = {
    "invented_sim_user": re.compile(r"SIM-USER", re.IGNORECASE),
    "demo_login_copy": re.compile(r"模拟登录|体验登录|demo[ -]?login", re.IGNORECASE),
    "repeated_simulation_copy": re.compile(
        r"本地模拟|虚构数据|非[^\n]{0,12}官方|fictional data|simulation environment",
        re.IGNORECASE,
    ),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def sanitize(value: Any, key: str = "") -> Any:
    if SENSITIVE_KEY.search(key):
        return "<redacted>"
    if isinstance(value, dict):
        return {str(child_key): sanitize(child, str(child_key)) for child_key, child in value.items()}
    if isinstance(value, list):
        return [sanitize(child) for child in value[:200]]
    if isinstance(value, str):
        return value[:4000]
    return value


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return path.name


def file_record(path: Path, root: Path, *, full: bool = True) -> dict[str, Any]:
    data = read_json(path)
    record: dict[str, Any] = {
        "path": rel(path, root),
        "mtime_epoch": path.stat().st_mtime,
        "size": path.stat().st_size,
        "valid_json": data is not None,
    }
    if data is not None:
        if full:
            record["content"] = sanitize(data)
        else:
            record["content"] = sanitize({
                key: data.get(key)
                for key in (
                    "schema_version", "site_id", "status", "state", "turn_status", "passed",
                    "verdict", "candidate_unchanged", "release_ready", "cycle", "updated_at",
                    "error", "summary", "checks", "gates",
                )
                if key in data
            })
    return record


def formal_artifacts(run_root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in run_root.rglob("*.json"):
        if ".session" in path.parts or "schemas" in path.parts or "workflow-monitor" in path.parts:
            continue
        if path.name not in FORMAL_NAMES and not path.name.startswith(FORMAL_PREFIXES):
            continue
        records.append(file_record(path, run_root, full=False))
    return sorted(records, key=lambda item: (item["mtime_epoch"], item["path"]))


def replay_summary(path: Path, run_root: Path) -> dict[str, Any] | None:
    data = read_json(path)
    if data is None:
        return None
    steps = data.get("steps") if isinstance(data.get("steps"), list) else []
    failures = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        if step.get("status") == "failed" or step.get("error"):
            failures.append({
                "id": step.get("step_id") or step.get("id"),
                "status": step.get("status"),
                "error": sanitize(step.get("error")),
            })
    last = steps[-1] if steps and isinstance(steps[-1], dict) else None
    if last is not None:
        last = {
            "id": last.get("step_id") or last.get("id"),
            "status": last.get("status"),
            "error": sanitize(last.get("error")),
            "action": last.get("action"),
            "target": last.get("target"),
            "expected_state": last.get("expected_state"),
        }
    return {
        "path": rel(path, run_root),
        "mtime_epoch": path.stat().st_mtime,
        "status": data.get("status"),
        "step_count": len(steps),
        "failure_count": len(failures),
        "failures": failures[-10:],
        "last_step": last,
    }


def newest_activity(run_root: Path) -> dict[str, Any]:
    newest: tuple[float, Path] | None = None
    count = 0
    for path in run_root.rglob("*"):
        if not path.is_file() or ".session" in path.parts or "workflow-monitor" in path.parts:
            continue
        count += 1
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if newest is None or mtime > newest[0]:
            newest = (mtime, path)
    return {
        "non_session_file_count": count,
        "latest_mtime_epoch": newest[0] if newest else None,
        "latest_path": rel(newest[1], run_root) if newest else None,
    }


def supervisor_health(run_root: Path, status: dict[str, Any], activity: dict[str, Any]) -> dict[str, Any]:
    lock_path = run_root / ".auto-supervisor.lock"
    lock_state = "missing"
    if lock_path.is_file():
        descriptor = os.open(lock_path, os.O_RDONLY)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                lock_state = "held"
            else:
                lock_state = "free"
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        except OSError:
            lock_state = "error"
        finally:
            os.close(descriptor)
    now = datetime.now(timezone.utc).timestamp()
    updated = status.get("updated_at_epoch")
    status_age = max(0.0, now - float(updated)) if isinstance(updated, (int, float)) else None
    latest = activity.get("latest_mtime_epoch")
    activity_age = max(0.0, now - float(latest)) if isinstance(latest, (int, float)) else None
    if activity_age is None:
        activity_bucket = "unknown"
    elif activity_age < 15 * 60:
        activity_bucket = "fresh"
    elif activity_age < 60 * 60:
        activity_bucket = "quiet_15m"
    elif activity_age < 120 * 60:
        activity_bucket = "quiet_60m"
    else:
        activity_bucket = "quiet_120m"
    active_states = {
        "builder_running", "builder_retry", "verifier_running", "verifier_retry", "repair_required"
    }
    state = status.get("state")
    return {
        "lock_state": lock_state,
        "status_age_seconds": round(status_age, 1) if status_age is not None else None,
        "activity_age_seconds": round(activity_age, 1) if activity_age is not None else None,
        "activity_bucket": activity_bucket,
        "orphaned_active_state": state in active_states and lock_state == "free",
        "note": "a free supervisor lock contradicts an active persisted state; process liveness remains auxiliary",
    }


def iter_candidate_text(candidate: Path) -> Iterable[tuple[Path, str]]:
    if not candidate.is_dir():
        return
    for path in candidate.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        if "assets" in path.parts and "official" in path.parts:
            continue
        try:
            if path.stat().st_size > 2_000_000:
                continue
            yield path, path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue


def policy_scan(candidate: Path, run_root: Path) -> dict[str, Any]:
    findings = {name: {"count": 0, "files": []} for name in POLICY_PATTERNS}
    for path, text in iter_candidate_text(candidate):
        for name, pattern in POLICY_PATTERNS.items():
            count = len(pattern.findall(text))
            if not count:
                continue
            findings[name]["count"] += count
            if len(findings[name]["files"]) < 20:
                findings[name]["files"].append(rel(path, run_root))
    return findings


def recent_event_signals(run_root: Path) -> dict[str, Any]:
    event_paths = [path for path in run_root.glob("sdk-output*/sdk-events.jsonl") if path.is_file()]
    event_paths += [
        path for path in (run_root / "workspace").glob("sdk-output*/sdk-events.jsonl") if path.is_file()
    ] if (run_root / "workspace").is_dir() else []
    if not event_paths:
        return {"path": None, "auth_terms": [], "terminal_events": []}
    latest = max(event_paths, key=lambda path: path.stat().st_mtime)
    try:
        lines = latest.read_text(encoding="utf-8", errors="ignore").splitlines()[-300:]
    except OSError:
        lines = []
    auth_found: set[str] = set()
    terminal: list[str] = []
    for line in lines:
        lower = line.lower()
        for term in AUTH_TERMS:
            if term.lower() in lower:
                auth_found.add(term)
        try:
            event = json.loads(line)
        except ValueError:
            continue
        event_type = event.get("type")
        if event_type in {"turn.completed", "turn.failed", "thread.completed"}:
            terminal.append(str(event_type))
    return {
        "path": rel(latest, run_root),
        "mtime_epoch": latest.stat().st_mtime,
        "auth_terms": sorted(auth_found),
        "terminal_events": terminal[-10:],
    }


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        temporary = Path(handle.name)
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def build_packet(run_root: Path) -> dict[str, Any]:
    coupled = read_json(run_root / "coupled-run.json") or {}
    if not coupled:
        # Persistent site-wide loops predate coupled-run.json.  They carry the
        # same non-secret run identity across the launch and coverage files,
        # so use those as a monitor-only compatibility manifest instead of
        # leaving the monitor in a permanent packet_failed loop.
        launch = read_json(run_root / "persistent-sitewide-launch.json") or {}
        coverage = read_json(run_root / "coverage-manifest.json") or {}
        coupled = {
            "site_id": launch.get("site_id") or coverage.get("site_id"),
            "source_url": coverage.get("source_url"),
            "mode": coverage.get("mode"),
            "model": launch.get("model"),
            "reasoning_effort": launch.get("reasoning_effort"),
        }
    status = read_json(run_root / "auto-supervisor-status.json") or {}
    site_id = str(coupled.get("site_id") or status.get("site_id") or "")
    candidate = run_root / "workspace" / "sites" / site_id if site_id else Path("/__missing__")
    detail = str(status.get("detail") or "").split(":", 1)[0]
    active_root = run_root / detail if detail else Path("/__missing__")
    workspace_active_root = run_root / "workspace" / detail if detail else Path("/__missing__")
    replay_candidates = []
    for root in (active_root, workspace_active_root):
        for name in ("task-contract.json", "browser-replay.json"):
            path = root / name
            if path.is_file():
                summary = replay_summary(path, run_root)
                if summary:
                    replay_candidates.append(summary)
    activity = newest_activity(run_root)
    health = supervisor_health(run_root, status, activity)
    packet = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "run_root_name": run_root.name,
        "site_id": site_id,
        "source_url": coupled.get("source_url"),
        "mode": coupled.get("mode"),
        "configured_model": coupled.get("model"),
        "configured_reasoning_effort": coupled.get("reasoning_effort"),
        "supervisor": sanitize(status),
        "formal_artifacts": formal_artifacts(run_root),
        "active_replay": replay_candidates,
        "candidate_policy_scan": policy_scan(candidate, run_root),
        "recent_event_signals": {
            **recent_event_signals(run_root),
            "authoritative": False,
            "note": "keyword hints from recent tool output; require formal or supervisor confirmation",
        },
        "activity": activity,
        "supervisor_health": health,
        "completion_policy": {
            "builder_replay_or_http_success_is_intermediate": True,
            "requires_completed_builder_sdk_turn": True,
            "requires_candidate_freeze": True,
            "requires_independent_verifier_pass": True,
            "requires_unchanged_candidate": True,
            "release_gate_is_separate_when_configured": True,
            "invented_visible_login_is_failure": True,
            "repeated_defensive_disclosure_is_failure": True,
        },
    }
    # The full fingerprint is useful for evidence provenance.  The trigger
    # fingerprint deliberately excludes timestamps and generic filesystem
    # activity so a long-running Builder does not spend model calls merely
    # because logs or screenshots are still being written.
    trigger_body = {
        "site_id": site_id,
        "source_url": coupled.get("source_url"),
        "mode": coupled.get("mode"),
        "supervisor": {
            key: status.get(key)
            for key in ("state", "detail", "cycle", "resume_state", "resume_detail")
            if key in status
        },
        "formal_artifacts": [
            {
                "path": item.get("path"),
                "valid_json": item.get("valid_json"),
                "content": item.get("content"),
            }
            for item in packet["formal_artifacts"]
        ],
        "active_replay": [
            {
                key: item.get(key)
                for key in ("path", "status", "step_count", "failure_count", "failures", "last_step")
            }
            for item in packet["active_replay"]
        ],
        "candidate_policy_scan": packet["candidate_policy_scan"],
        "recent_event_signals": {
            key: packet["recent_event_signals"].get(key)
            for key in ("auth_terms", "terminal_events")
        },
        "supervisor_health": {
            key: health.get(key)
            for key in ("lock_state", "activity_bucket", "orphaned_active_state")
        },
    }
    packet["trigger_fingerprint"] = hashlib.sha256(
        json.dumps(trigger_body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    fingerprint_body = dict(packet)
    fingerprint_body.pop("generated_at", None)
    packet["fingerprint"] = hashlib.sha256(
        json.dumps(fingerprint_body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return packet


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run_root = args.run_root.expanduser().resolve()
    if not any(
        (run_root / name).is_file()
        for name in ("coupled-run.json", "persistent-sitewide-launch.json")
    ):
        raise SystemExit(f"not a coupled run directory: {run_root}")
    packet = build_packet(run_root)
    atomic_json(args.output.expanduser().resolve(), packet)
    print(packet["fingerprint"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
