#!/usr/bin/env python3
"""AWP Mining — Complete Mine Worknet Report to Telegram.

Reports ONLY mine worknet status with full details:
  • Wallet address & service state
  • VPS system resources (RAM, CPU, disk)
  • Per-wallet mining stats (iterations, processed, submitted, claimed, errors)
  • Last seen iteration with timestamp
  • Active datasets
  • Error breakdown by type
  • Crawler / chrome process count
  • Fleet summary
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime

# ── Config ──────────────────────────────────────────────────────────
_ENV_FILE = "/root/scripts/awp-mining/.env"
if os.path.exists(_ENV_FILE):
    with open(_ENV_FILE) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip()

BOT_TOKEN = os.getenv("MINER_BOT_TOKEN", "")
CHAT_ID   = os.getenv("MINER_CHAT_ID", "")

WALLET_DIR = "/root/.openclaw-wallet/wallets"
MINE_SKILL = "/root/mine-skill"

SERVICES = [
    ("default", "awp-miner-default"),
    ("w1",      "awp-miner-w1"),
    ("w2",      "awp-miner-w2"),
    ("w3",      "awp-miner-w3"),
    ("w4",      "awp-miner-w4"),
]

WALLET_NAMES = {
    "default": "default",
    "w1": "wallet-1",
    "w2": "wallet-2",
    "w3": "wallet-3",
    "w4": "wallet-4",
}

# ── Helpers ─────────────────────────────────────────────────────────

def run(cmd, timeout=10):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       shell=isinstance(cmd, str))
    return r.stdout, r.stderr, r.returncode


def get_wallet_address(agent_name):
    wallet_key = WALLET_NAMES.get(agent_name, agent_name)
    wallet_path = f"{WALLET_DIR}/{wallet_key}/wallet.json"
    try:
        with open(wallet_path) as f:
            data = json.load(f)
        addr = data.get("address", "unknown")
        return addr[:10] + "…" + addr[-6:]
    except:
        return "unknown"


def get_system_ram():
    """Return total, used, free RAM in MB and percentage."""
    stdout, _, _ = run("free -m | awk 'NR==2{printf \"%s %s %s %.1f\", $2,$3,$4,$3*100/$2 }'", timeout=5)
    parts = stdout.strip().split()
    if len(parts) >= 4:
        return {
            "total": int(parts[0]),
            "used": int(parts[1]),
            "free": int(parts[2]),
            "pct": float(parts[3]),
        }
    return {"total": 0, "used": 0, "free": 0, "pct": 0.0}


def get_system_cpu():
    stdout, _, _ = run("top -bn1 | grep 'Cpu(s)' | awk '{print $2}' | cut -d'%' -f1", timeout=5)
    try:
        return float(stdout.strip())
    except:
        return 0.0


def get_disk_usage():
    stdout, _, _ = run("df -h / | awk 'NR==2{print $5}'", timeout=5)
    return stdout.strip() or "N/A"


def get_service_status(svc_name):
    stdout, _, _ = run(["systemctl", "status", svc_name, "--no-pager"])

    is_active = "active (running)" in stdout
    is_dead = "inactive (dead)" in stdout or "failed" in stdout

    stopped_at = "N/A"
    restart_info = ""

    if is_dead or not is_active:
        m = re.search(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", stdout)
        if m:
            stopped_at = m.group(0)

    m_restart = re.search(r"Active: (inactive|failed|active)", stdout)
    if m_restart:
        state = m_restart.group(1)
        if state in ("inactive", "failed"):
            m_disabled = re.search(r"enabled|disabled", stdout)
            if m_disabled and "disabled" in m_disabled.group(0):
                restart_info = "disabled"
            else:
                restart_info = "auto-restart configured"

    mem_match = re.search(r"Memory: ([\d.]+\w+)", stdout)
    memory = mem_match.group(1) if mem_match else "N/A"

    since_match = re.search(r"since (.+?);", stdout)
    since = since_match.group(1).strip() if since_match else "N/A"

    pid_match = re.search(r"Main PID: (\d+)", stdout)
    pid = pid_match.group(1) if pid_match else "N/A"

    return {
        "active": is_active,
        "dead": is_dead,
        "stopped_at": stopped_at,
        "restart_info": restart_info,
        "memory": memory,
        "since": since,
        "pid": pid,
    }


def get_lifetime_stats(svc_name):
    stdout, _, _ = run(["journalctl", "-u", svc_name, "--no-pager", "-n", "800"])

    total_iterations = 0
    total_processed = 0
    total_submitted = 0
    total_discovery = 0
    total_claimed = 0
    total_errors = 0
    last_iter_line = ""

    for line in stdout.split("\n"):
        m = re.search(
            r"iteration (\d+): done processed=(\d+) submitted=(\d+) discovery=(\d+) claimed=(\d+)(?: resumed=(\d+))?(?: errors=(\d+))?",
            line
        )
        if m:
            total_iterations = max(total_iterations, int(m.group(1)))
            total_processed += int(m.group(2))
            total_submitted += int(m.group(3))
            total_discovery += int(m.group(4))
            total_claimed += int(m.group(5))
            total_errors += int(m.group(7)) if m.group(7) else 0
            last_iter_line = line

    # Extract last iteration timestamp from journal line
    last_iter_time = "N/A"
    if last_iter_line:
        ts_match = re.search(r"(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})", last_iter_line)
        if ts_match:
            last_iter_time = ts_match.group(1)

    return {
        "iterations": total_iterations,
        "processed": total_processed,
        "submitted": total_submitted,
        "discovery": total_discovery,
        "claimed": total_claimed,
        "errors": total_errors,
        "last_time": last_iter_time,
    }


def get_last_iteration_details(svc_name):
    """Get the most recent iteration start line for freshness check."""
    stdout, _, _ = run(["journalctl", "-u", svc_name, "--no-pager", "-n", "50"])
    for line in reversed(stdout.split("\n")):
        if "iteration" in line and "starting" in line:
            ts_match = re.search(r"(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})", line)
            m = re.search(r"iteration (\d+): starting", line)
            if m and ts_match:
                return int(m.group(1)), ts_match.group(1)
    return 0, "N/A"


def get_error_summary(svc_name):
    stdout, _, _ = run(["journalctl", "-u", svc_name, "--no-pager", "-n", "400"])

    error_counts = {}
    error_patterns = [
        ("HTTP 503", r"HTTP 503"),
        ("HTTP 400", r"HTTP 400"),
        ("HTTP 429", r"HTTP 429"),
        ("HTTP 401", r"HTTP 401"),
        ("Timeout", r"[Tt]imeout"),
        ("ConnectionErr", r"[Cc]onnection[Ee]rror"),
        ("curl fail", r"curl request failed"),
        ("API unreachable", r"API unreachable"),
        ("PlatformClient", r"PlatformClient"),
        ("AttributeError", r"AttributeError"),
        ("CAPTCHA", r"CAPTCHA"),
        ("Heartbeat fail", r"heartbeat.*fail"),
        ("Claim fail", r"claim.*fail"),
        ("Discovery fail", r"discovery.*fail"),
        ("Preflight blocked", r"occupancy_blocked|preflight blocked"),
    ]

    for label, pattern in error_patterns:
        count = len(re.findall(pattern, stdout))
        if count > 0:
            error_counts[label] = count

    return error_counts


def get_active_datasets(svc_name):
    """Try to read current session state for datasets."""
    try:
        state_dir = f"{MINE_SKILL}/output/agent-runs/_worker_state"
        session_path = f"{state_dir}/session.json"
        if os.path.exists(session_path):
            with open(session_path) as f:
                data = json.load(f)
            datasets = data.get("selected_dataset_ids", [])
            return datasets if datasets else ["unknown"]
    except:
        pass

    # Fallback: infer from journal
    stdout, _, _ = run(["journalctl", "-u", svc_name, "--no-pager", "-n", "100"])
    datasets = set()
    for match in re.findall(r"ds_\w+", stdout):
        datasets.add(match)
    return sorted(datasets) if datasets else ["unknown"]


def get_crawler_count():
    stdout, _, _ = run("ps aux | grep -E 'discover-crawl' | grep -v grep | wc -l", timeout=5)
    try:
        return int(stdout.strip())
    except:
        return 0


def get_chrome_count():
    stdout, _, _ = run("ps aux | grep -E 'chrome-headless' | grep -v grep | wc -l", timeout=5)
    try:
        return int(stdout.strip())
    except:
        return 0


def get_worker_uptime_seconds(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read().split()
        # stat[21] is starttime in clock ticks
        with open("/proc/uptime") as f:
            uptime_sec = float(f.read().split()[0])
        # Get clock ticks per second
        import os
        ticks = os.sysconf(os.sysconf_names['SC_CLK_TCK'])
        start_time_sec = int(stat[21]) / ticks
        return int(uptime_sec - start_time_sec)
    except:
        return 0


def format_uptime(seconds):
    if seconds < 60:
        return f"{seconds}s"
    elif seconds < 3600:
        return f"{seconds//60}m {seconds%60}s"
    elif seconds < 86400:
        return f"{seconds//3600}h {(seconds%3600)//60}m"
    else:
        return f"{seconds//86400}d {(seconds%86400)//3600}h"


# ── Report builder ──────────────────────────────────────────────────

def build_unified_report():
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S CEST")

    # System resources
    ram = get_system_ram()
    cpu = get_system_cpu()
    disk = get_disk_usage()

    lines = []
    lines.append("<b>⛏️ AWP MINE WORKNET REPORT</b>")
    lines.append(f"<i>📅 {now}</i>")
    lines.append("")

    # System stats block
    lines.append("<b>🖥️ VPS Resources</b>")
    ram_bar = "█" * int(ram["pct"] / 10) + "░" * (10 - int(ram["pct"] / 10))
    lines.append(f"   🧠 RAM: {ram['used']}MB / {ram['total']}MB ({ram['pct']:.1f}%) [{ram_bar}]")
    lines.append(f"   ⚡ CPU: {cpu:.1f}%")
    lines.append(f"   💾 Disk: {disk}")
    lines.append("")

    wallet_statuses = []
    total_errors_all = 0
    total_submitted_all = 0
    total_iterations_all = 0
    total_processed_all = 0
    total_claimed_all = 0
    any_inactive = False

    for name, svc in SERVICES:
        addr = get_wallet_address(name)
        svc_status = get_service_status(svc)
        stats = get_lifetime_stats(svc)
        errors = get_error_summary(svc)
        last_iter_num, last_iter_ts = get_last_iteration_details(svc)
        datasets = get_active_datasets(svc)

        wallet_statuses.append({
            "name": name, "svc": svc, "addr": addr,
            "status": svc_status, "stats": stats,
            "errors": errors, "last_iter": last_iter_num,
            "last_ts": last_iter_ts, "datasets": datasets,
        })

        total_errors_all += stats["errors"]
        total_submitted_all += stats["submitted"]
        total_iterations_all += stats["iterations"]
        total_processed_all += stats["processed"]
        total_claimed_all += stats["claimed"]

        if not svc_status["active"]:
            any_inactive = True

        # Wallet header
        status_icon = "🟢" if svc_status["active"] else "🔴"
        state_text = "RUNNING" if svc_status["active"] else ("DEAD" if svc_status["dead"] else "OFF")

        lines.append(f"{status_icon} <b>{name.upper()}</b> | <code>{addr}</code>")

        # Service details
        if svc_status["active"]:
            uptime_sec = get_worker_uptime_seconds(int(svc_status["pid"])) if svc_status["pid"] != "N/A" else 0
            uptime_str = format_uptime(uptime_sec) if uptime_sec else svc_status["since"]
            lines.append(f"   📌 Status: {state_text} | PID: {svc_status['pid']} | Uptime: {uptime_str}")
            lines.append(f"   🧠 Service RAM: {svc_status['memory']}")
        else:
            stop_info = svc_status['stopped_at'] if svc_status['stopped_at'] != "N/A" else ""
            restart_info = f" | Restart: {svc_status['restart_info']}" if svc_status['restart_info'] else ""
            lines.append(f"   📌 Status: {state_text}{restart_info}")
            if stop_info:
                lines.append(f"   ⏹️ Stopped: {stop_info}")

        # Mining stats
        lines.append(f"   ⛏️ Iters: {stats['iterations']} | Proc: {stats['processed']} | Sub: {stats['submitted']} | Claim: {stats['claimed']} | Err: {stats['errors']}")

        # Last iteration
        if last_iter_num > 0:
            lines.append(f"   🔄 Last iter: #{last_iter_num} @ {last_iter_ts}")

        # Datasets
        ds_str = ", ".join(datasets[:3])
        if len(datasets) > 3:
            ds_str += f" (+{len(datasets)-3})"
        lines.append(f"   📚 Datasets: {ds_str}")

        # Error summary
        if errors:
            err_parts = []
            for label, count in sorted(errors.items(), key=lambda x: -x[1])[:6]:
                err_parts.append(f"{label}×{count}")
            lines.append(f"   ⚠️ Errors: {' | '.join(err_parts)}")
        else:
            if svc_status["active"]:
                lines.append(f"   ✅ Clean — no recent errors")

        lines.append("")

    # Separator
    lines.append("━" * 28)

    # Fleet summary
    active_count = sum(1 for w in wallet_statuses if w["status"]["active"])
    dead_count = 5 - active_count

    lines.append("<b>📊 Fleet Summary</b>")
    lines.append(f"   🟢 Active: {active_count}/5 | 🔴 Inactive: {dead_count}/5")
    lines.append(f"   ⛏️ Total: {total_iterations_all} iters | {total_processed_all} proc | {total_submitted_all} sub | {total_claimed_all} claim | {total_errors_all} errs")

    # Crawler info
    crawl_count = get_crawler_count()
    chrome_count = get_chrome_count()
    lines.append(f"   🕷️ Crawlers: {crawl_count} | 🌐 Chrome: {chrome_count}")

    lines.append("")
    lines.append("━" * 28)
    lines.append("<b>🚨 Status:</b>")

    actions = []
    if any_inactive:
        dead_names = [w["name"] for w in wallet_statuses if not w["status"]["active"]]
        actions.append(f"Service DOWN: {', '.join(dead_names)}")

    if ram["pct"] > 90:
        actions.append(f"⚠️ RAM critical: {ram['pct']:.1f}%")
    elif ram["pct"] > 80:
        actions.append(f"⚠️ RAM high: {ram['pct']:.1f}%")

    if crawl_count > 15:
        actions.append(f"⚠️ Too many crawlers: {crawl_count}")

    if total_errors_all > 200:
        actions.append(f"⚠️ High errors: {total_errors_all}")

    if total_submitted_all == 0 and total_iterations_all > 50:
        actions.append("⚠️ Zero submissions — check discovery path")

    if not actions:
        actions.append("✅ All systems normal")

    for action in actions:
        lines.append(f"   • {action}")

    return "\n".join(lines)


# ── Telegram send ───────────────────────────────────────────────────

def sanitize_for_html(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def send_telegram(message):
    if not BOT_TOKEN or not CHAT_ID:
        print("⚠️ MINER_BOT_TOKEN or MINER_CHAT_ID not set")
        return False

    import html as _html
    placeholders = {
        "<b>": "\x01B\x01", "</b>": "\x01/B\x01",
        "<i>": "\x01I\x01", "</i>": "\x01/I\x01",
        "<code>": "\x01C\x01", "</code>": "\x01/C\x01",
    }
    safe = message
    for tag, ph in placeholders.items():
        safe = safe.replace(tag, ph)
    safe = _html.escape(safe)
    for tag, ph in placeholders.items():
        safe = safe.replace(ph, tag)

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    import urllib.request as _urllib
    import urllib.error as _urllib_error

    chunks = []
    max_len = 4000
    if len(safe) <= max_len:
        chunks = [safe]
    else:
        parts = safe.split("\n")
        current = ""
        for part in parts:
            if len(current) + len(part) + 1 > max_len:
                if current:
                    chunks.append(current)
                current = part
            else:
                current = current + "\n" + part if current else part
        if current:
            chunks.append(current)

    all_ok = True
    for i, chunk in enumerate(chunks):
        if len(chunks) > 1:
            chunk = f"({i+1}/{len(chunks)})\n" + chunk

        data = json.dumps({
            "chat_id": CHAT_ID,
            "text": chunk,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }).encode()

        try:
            req = _urllib.Request(url, data=data, headers={"Content-Type": "application/json"})
            resp = _urllib.urlopen(req, timeout=15)
            if resp.status == 200:
                print(f"✅ Part {i+1}/{len(chunks)} sent")
        except _urllib_error.HTTPError as e:
            body = e.read().decode()
            print(f"❌ Part {i+1} HTTP {e.code}: {body}")
            try:
                data_plain = json.dumps({
                    "chat_id": CHAT_ID,
                    "text": chunk[:4000],
                    "disable_web_page_preview": True,
                }).encode()
                req2 = _urllib.Request(url, data=data_plain, headers={"Content-Type": "application/json"})
                resp2 = _urllib.urlopen(req2, timeout=15)
                print(f"✅ Part {i+1}/{len(chunks)} sent (plain text fallback)")
            except Exception as e2:
                print(f"❌ Fallback also failed: {e2}")
                all_ok = False
        except Exception as e:
            print(f"❌ Part {i+1} error: {e}")
            all_ok = False

    return all_ok


# ── Main ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    report = build_unified_report()
    print(f"Report length: {len(report)} chars")
    ok = send_telegram(report)
    if ok:
        print("✅ Mine report sent to Telegram")
    else:
        print("❌ Failed to send report to Telegram")
        sys.exit(1)
