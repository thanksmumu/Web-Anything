#!/usr/bin/env bash
set -uo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: $0 RUN_ROOT [POLL_SECONDS]" >&2
  exit 64
fi

run_root=$(cd "$1" && pwd)
poll_seconds=${2:-${WEBANYTHING_MONITOR_POLL_SECONDS:-120}}
min_sdk_interval=${WEBANYTHING_MONITOR_MIN_SDK_INTERVAL_SECONDS:-600}
model=${WEBANYTHING_MONITOR_MODEL:-gpt-6.1-sol}
reasoning_effort=${WEBANYTHING_MONITOR_REASONING_EFFORT:-medium}
timeout_minutes=${WEBANYTHING_MONITOR_TIMEOUT_MINUTES:-15}
persist_terminal=${WEBANYTHING_MONITOR_PERSIST_TERMINAL:-0}
node_bin=${WEBANYTHING_NODE:-node}
script_dir=$(cd "$(dirname "$0")" && pwd)
monitor_root="$run_root/workflow-monitor"
state_file="$monitor_root/loop-status.json"
packet_file="$monitor_root/current-input.json"

for value in "$poll_seconds" "$min_sdk_interval"; do
  if [[ ! "$value" =~ ^[1-9][0-9]*$ ]]; then
    echo "poll and minimum interval must be positive integers" >&2
    exit 64
  fi
done
mkdir -p "$monitor_root"
chmod 700 "$monitor_root"

exec 9>"$monitor_root/.loop.lock"
if command -v flock >/dev/null 2>&1; then
  lock_acquired=$(flock -n 9 && echo yes)
else
  lock_acquired=$(python3 -c 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)' 9>&9 && echo yes)
fi
if [[ "$lock_acquired" != yes ]]; then
  echo "another SDK monitor already owns $run_root" >&2
  exit 73
fi

if [[ -n ${WEBANYTHING_ENV_FILE:-} ]]; then
  # shellcheck disable=SC1090
  source "$WEBANYTHING_ENV_FILE"
fi
if [[ -z ${WEBANYTHING_RESPONSES_BASE_URL:-} && -n ${NORTHCUA_OPENAI_RESPONSES_BASE_URL:-} ]]; then
  export WEBANYTHING_RESPONSES_BASE_URL="$NORTHCUA_OPENAI_RESPONSES_BASE_URL"
fi
if [[ -z ${WEBANYTHING_RESPONSES_API_KEY:-} && -n ${NORTHCUA_OPENAI_RESPONSES_API_KEY:-} ]]; then
  export WEBANYTHING_RESPONSES_API_KEY="$NORTHCUA_OPENAI_RESPONSES_API_KEY"
fi
if [[ -z ${WEBANYTHING_RESPONSES_BASE_URL:-} || -z ${WEBANYTHING_RESPONSES_API_KEY:-} ]]; then
  echo "WEBANYTHING_RESPONSES_BASE_URL and WEBANYTHING_RESPONSES_API_KEY are required" >&2
  exit 66
fi
unset NORTHCUA_OPENAI_RESPONSES_API_KEY OPENAI_API_KEY

write_loop_status() {
  python3 - "$state_file" "$@" <<'PY'
from pathlib import Path
import json, os, sys, time
path=Path(sys.argv[1]); state=sys.argv[2]; detail=sys.argv[3] if len(sys.argv)>3 else ""
value={"schema_version":1,"state":state,"detail":detail,"pid":os.getppid(),"updated_at_epoch":time.time()}
tmp=path.with_name(f".{path.name}.{os.getpid()}.tmp")
tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2)+"\n")
os.replace(tmp, path)
PY
}

last_trigger=""
last_sdk_epoch=0
write_loop_status watching "waiting for a meaningful persisted state change"

while :; do
  if ! python3 -B "$script_dir/workflow_monitor_packet.py" "$run_root" "$packet_file" >/dev/null; then
    write_loop_status packet_failed "could not build sanitized monitor packet"
    sleep "$poll_seconds"
    continue
  fi
  status_line=$(python3 - "$packet_file" <<'PY'
from pathlib import Path
import json, sys
p=json.loads(Path(sys.argv[1]).read_text())
state=p.get("supervisor", {}).get("state", "unknown")
print(p.get("trigger_fingerprint", ""), state,
      "yes" if state in {"auth_required", "authorization_required"} else "no")
PY
  )
  trigger=""
  supervisor_state="unknown"
  has_auth="no"
  read -r trigger supervisor_state has_auth <<< "$status_line"
  now=$(date +%s)
  age=$((now-last_sdk_epoch))
  terminal=0
  case "$supervisor_state" in
    complete|failed|source_blocked|auth_required|authorization_required|candidate_changed|blocked_retry_limit|provider_unavailable|runtime_unavailable|browser_worker_unavailable)
      terminal=1 ;;
  esac
  should_run=0
  if [[ "$trigger" != "$last_trigger" ]]; then
    if [[ $last_sdk_epoch -eq 0 || $age -ge $min_sdk_interval || $terminal -eq 1 || "$has_auth" == yes ]]; then
      should_run=1
    fi
  fi
  if [[ $should_run -eq 1 ]]; then
    output="$monitor_root/monitor-output-$(date +%s)"
    write_loop_status sdk_running "$(basename "$output")"
    "$node_bin" "$script_dir/run_workflow_monitor.mjs" \
      --run-root "$run_root" \
      --output "$output" \
      --model "$model" \
      --reasoning-effort "$reasoning_effort" \
      --timeout-minutes "$timeout_minutes"
    rc=$?
    last_sdk_epoch=$(date +%s)
    if [[ $rc -eq 0 ]]; then
      last_trigger="$trigger"
      write_loop_status watching "latest structured assessment persisted"
    else
      write_loop_status sdk_failed "$(basename "$output"):rc=$rc"
    fi
    if [[ $terminal -eq 1 && $persist_terminal != 1 ]]; then
      write_loop_status stopped_terminal "$supervisor_state"
      exit 0
    fi
  else
    write_loop_status watching "no notification-worthy persisted state change"
  fi
  sleep "$poll_seconds"
done
