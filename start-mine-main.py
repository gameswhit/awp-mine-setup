#!/usr/bin/env python3
"""
Start AWP Mine WorkNet — Main Wallet Only

Stops all predict services, kills extra mine workers,
cleans zombie crawlers, and starts only default wallet mine.
"""

import json
import os
import subprocess
import sys
import time

# ── Config ──────────────────────────────────────────────────────────
MINE_SKILL = "/root/mine-skill"
SCRIPTS_DIR = "/root/scripts/awp-mining"

# Services to stop
PREDICT_SERVICES = [
    "direct-predict.service",
    "predict-dashboard.service",
    "llm-proxy.service",
]

EXTRA_MINE_SERVICES = [
    "awp-miner-w1.service",
    "awp-miner-w2.service",
    "awp-miner-w3.service",
    "awp-miner-w4.service",
    "awp-miner.service",
]

MAIN_MINE_SERVICE = "awp-miner-default.service"

# Processes to kill
KILL_PATTERNS = [
    "direct-predict",
    "awp-submit-proxy",
    "llm-proxy",
    "custom-predict",
    "predict_standalone",
    "standalone-predict",
]

DATASETS = os.environ.get("MINE_DATASETS", "ds_arxiv,ds_wikipedia,ds_linkedin_company")


def run(cmd, timeout=15, shell=False):
    """Run a command and return (stdout, stderr, rc)."""
    if isinstance(cmd, str):
        shell = True
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=shell)
    return r.stdout, r.stderr, r.returncode


def log(msg):
    print(f"[MINE-MAIN] {msg}", flush=True)


def stop_service(svc):
    """Stop and disable a systemd service."""
    run(f"systemctl stop {svc}", timeout=10)
    run(f"systemctl disable {svc} 2>/dev/null", timeout=10)
    log(f"Stopped service: {svc}")


def stop_all_predict():
    """Stop all predict-related services and processes."""
    log("=== Stopping Predict Services ===")
    for svc in PREDICT_SERVICES:
        stop_service(svc)

    log("Killing predict processes...")
    for pattern in KILL_PATTERNS:
        run(f"pkill -9 -f '{pattern}' 2>/dev/null", timeout=5)

    # Double-check no predict reporter running from cron
    run("pkill -9 -f 'predict-telegram-reporter' 2>/dev/null", timeout=5)
    log("Predict side cleaned.")


def stop_extra_mine():
    """Stop all mine services except main."""
    log("=== Stopping Extra Mine Services ===")
    for svc in EXTRA_MINE_SERVICES:
        stop_service(svc)
    log("Extra mine services stopped.")


def kill_zombies():
    """Kill leftover crawler and chrome processes."""
    log("=== Killing Zombie Crawlers ===")
    run("pkill -9 -f 'discover-crawl' 2>/dev/null", timeout=5)
    run("pkill -9 -f 'chrome-headless' 2>/dev/null", timeout=5)
    time.sleep(2)

    # Verify
    out, _, _ = run("ps aux | grep -E 'discover-crawl|chrome-headless' | grep -v grep | wc -l", timeout=5)
    count = int(out.strip()) if out.strip().isdigit() else 0
    log(f"Remaining crawlers/chrome: {count}")


def clear_stale_cache():
    """Remove stale session.json to force fresh auth."""
    session_file = f"{MINE_SKILL}/output/agent-runs/_worker_state/session.json"
    if os.path.exists(session_file):
        os.remove(session_file)
        log(f"Cleared stale session: {session_file}")


def set_datasets(datasets_str):
    """Set active datasets by creating session state."""
    state_dir = f"{MINE_SKILL}/output/agent-runs/_worker_state"
    os.makedirs(state_dir, exist_ok=True)
    session_file = f"{state_dir}/session.json"

    datasets = [d.strip() for d in datasets_str.split(",") if d.strip()]

    session_data = {
        "selected_dataset_ids": datasets,
        "session_type": "worker",
        "initialized": True,
    }

    with open(session_file, "w") as f:
        json.dump(session_data, f, indent=2)

    log(f"Datasets set: {', '.join(datasets)}")


def check_token():
    """Quick check that .env has a token."""
    env_file = f"{MINE_SKILL}/.env"
    if not os.path.exists(env_file):
        log(f"⚠️  {env_file} not found!")
        return False

    with open(env_file) as f:
        content = f.read()

    if "AWP_WALLET_TOKEN=" not in content:
        log("⚠️  AWP_WALLET_TOKEN not found in .env")
        return False

    token_line = [l for l in content.splitlines() if l.startswith("AWP_WALLET_TOKEN=")]
    if token_line:
        token = token_line[0].split("=", 1)[1].strip()
        if len(token) < 10:
            log("⚠️  Token looks truncated/invalid")
            return False
        log(f"Token OK: {token[:6]}...{token[-4:]} ({len(token)} chars)")

    return True


def start_main_mine():
    """Start the main wallet mine service."""
    log("=== Starting Main Mine Worker ===")

    # Enable and start
    run(f"systemctl daemon-reload", timeout=10)
    run(f"systemctl enable {MAIN_MINE_SERVICE}", timeout=10)
    run(f"systemctl start {MAIN_MINE_SERVICE}", timeout=10)

    time.sleep(3)

    # Verify
    stdout, _, rc = run(f"systemctl is-active {MAIN_MINE_SERVICE}", timeout=5)
    status = stdout.strip()
    if status == "active":
        log(f"✅ {MAIN_MINE_SERVICE} is ACTIVE")
    else:
        log(f"❌ {MAIN_MINE_SERVICE} status: {status}")
        return False

    # Get PID and memory
    stdout, _, _ = run(f"systemctl status {MAIN_MINE_SERVICE} --no-pager", timeout=5)
    pid_match = __import__('re').search(r"Main PID: (\d+)", stdout)
    mem_match = __import__('re').search(r"Memory: ([\d.]+\w+)", stdout)

    if pid_match:
        log(f"PID: {pid_match.group(1)}")
    if mem_match:
        log(f"Memory: {mem_match.group(1)}")

    return True


def show_status():
    """Show final status."""
    log("\n=== Final Status ===")

    # Services
    stdout, _, _ = run("systemctl list-units --type=service --state=running | grep -E 'awp|predict|llm' || true", timeout=5)
    if stdout.strip():
        log("Active services:")
        for line in stdout.strip().split("\n"):
            line = line.strip()
            if line:
                log(f"  {line}")
    else:
        log("No AWP/predict services running.")

    # Mine worker
    stdout, _, _ = run("ps aux | grep -E 'run-worker|agent_runtime' | grep -v grep | grep -v axon || true", timeout=5)
    if stdout.strip():
        log("Mine worker processes:")
        for line in stdout.strip().split("\n"):
            log(f"  {line.strip()}")

    # Predict processes
    stdout, _, _ = run("ps aux | grep -E 'predict|llm-proxy|awp-submit' | grep -v grep || true", timeout=5)
    if stdout.strip():
        log("⚠️  Remaining predict processes:")
        for line in stdout.strip().split("\n"):
            log(f"  {line.strip()}")
    else:
        log("✅ Predict processes: NONE")


def main():
    log("=" * 50)
    log("AWP Mine WorkNet — Main Wallet Startup")
    log("=" * 50)

    # 1. Stop predict
    stop_all_predict()

    # 2. Stop extra mine
    stop_extra_mine()

    # 3. Kill zombies
    kill_zombies()

    # 4. Clear cache
    clear_stale_cache()

    # 5. Set datasets
    set_datasets(DATASETS)

    # 6. Check token
    if not check_token():
        log("⚠️  Token check failed — worker may fail with 401")
        # Don't exit, let user decide

    # 7. Start main mine
    ok = start_main_mine()

    # 8. Show status
    show_status()

    if ok:
        log("\n✅ Mine WorkNet started with main wallet (default)")
        log(f"Service: {MAIN_MINE_SERVICE}")
        log(f"Datasets: {DATASETS}")
        log("Monitor: journalctl -u awp-miner-default -f")
    else:
        log("\n❌ Failed to start mine worker")
        sys.exit(1)


if __name__ == "__main__":
    main()
