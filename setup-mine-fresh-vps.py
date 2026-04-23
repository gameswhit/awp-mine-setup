#!/usr/bin/env python3
"""
AWP Mine WorkNet — Fresh VPS Setup (Single Wallet / Main Wallet)

One-run script to set up AWP mining from scratch on a clean Ubuntu VPS.

Prerequisites BEFORE running:
  1. Ubuntu 22.04+ VPS with root access
  2. Your main wallet's EVM private key (0x...)
  3. ~0.002 ETH on Base Mainnet in that wallet (for gas)
  4. 100+ AWP tokens on Base Mainnet in that wallet

Usage:
  export AWP_PRIVATE_KEY="0xYOUR_PRIVATE_KEY"
  export BOT_TOKEN="825828...:AAH..."
  export CHAT_ID="809430442"
  python3 setup-mine-fresh-vps.py

Or with arguments:
  python3 setup-mine-fresh-vps.py --pk 0xYOUR_KEY --token BOT_TOKEN --chat 809430442
"""

import argparse
import json
import os
import subprocess
import sys
import time

# ── Config ──────────────────────────────────────────────────────────
MINE_SKILL_REPO = "https://github.com/awp-core/mine-skill.git"
AWP_WALLET_REPO = "https://github.com/awp-core/awp-wallet.git"
AWP_SKILL_SCRIPTS = "https://github.com/awp-core/awp-skill"

INSTALL_DIR = "/root"
MINE_SKILL = f"{INSTALL_DIR}/mine-skill"
AWP_WALLET_DIR = f"{INSTALL_DIR}/awp-wallet"
SCRIPTS_DIR = f"{INSTALL_DIR}/scripts/awp-mining"
WALLET_DIR = "/root/.openclaw-wallet/wallets/default"

DATASETS = "ds_arxiv,ds_wikipedia,ds_linkedin_company"

# ── Helpers ─────────────────────────────────────────────────────────

def run(cmd, timeout=60, shell=False, cwd=None):
    if isinstance(cmd, str):
        shell = True
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=shell, cwd=cwd)
    return r.stdout, r.stderr, r.returncode


def log(msg):
    print(f"[SETUP] {msg}", flush=True)


def die(msg):
    log(f"❌ FATAL: {msg}")
    sys.exit(1)


def ensure_cmd(cmd, pkg_hint=""):
    """Check if a command exists, die if not."""
    _, _, rc = run(f"which {cmd}", timeout=5)
    if rc != 0:
        die(f"'{cmd}' not found. {pkg_hint}")
    log(f"✅ {cmd} available")


# ── Step 1: System Dependencies ─────────────────────────────────────

def install_system_deps():
    log("=== Step 1: System Dependencies ===")

    deps = [
        "curl", "wget", "git", "build-essential", "python3", "python3-pip",
        "python3-venv", "python3-dev", "nodejs", "npm", "jq", "xxd",
    ]

    log("Updating apt...")
    run("apt-get update -qq", timeout=120)

    log("Installing packages...")
    run(f"apt-get install -y -qq {' '.join(deps)}", timeout=180)

    # Verify Python version
    out, _, _ = run("python3 --version", timeout=5)
    log(f"Python: {out.strip()}")

    # Verify Node version
    out, _, _ = run("node --version", timeout=5)
    log(f"Node.js: {out.strip()}")

    log("✅ System deps installed")


# ── Step 2: Clone Repos ─────────────────────────────────────────────

def clone_repos():
    log("=== Step 2: Clone Repositories ===")

    if not os.path.exists(MINE_SKILL):
        log(f"Cloning mine-skill to {MINE_SKILL}...")
        run(f"git clone --depth 1 {MINE_SKILL_REPO} {MINE_SKILL}", timeout=60)
    else:
        log(f"mine-skill already exists at {MINE_SKILL}, pulling...")
        run("git pull", cwd=MINE_SKILL, timeout=30)

    if not os.path.exists(AWP_WALLET_DIR):
        log(f"Cloning awp-wallet to {AWP_WALLET_DIR}...")
        run(f"git clone --depth 1 {AWP_WALLET_REPO} {AWP_WALLET_DIR}", timeout=60)
    else:
        log(f"awp-wallet already exists, pulling...")
        run("git pull", cwd=AWP_WALLET_DIR, timeout=30)

    log("✅ Repos ready")


# ── Step 3: Install awp-wallet CLI ──────────────────────────────────

def install_awp_wallet():
    log("=== Step 3: Install awp-wallet CLI ===")

    # Check if already installed via Hermes node
    hermes_awp = "/root/.hermes/node/bin/awp-wallet"
    if os.path.exists(hermes_awp):
        log(f"Found awp-wallet at {hermes_awp}")
        run(f"ln -sf {hermes_awp} /usr/local/bin/awp-wallet 2>/dev/null", timeout=5)
    else:
        # Build from repo
        log("Building awp-wallet from source...")
        run("npm install", cwd=AWP_WALLET_DIR, timeout=120)
        # Try to find the binary
        out, _, _ = run(f"find {AWP_WALLET_DIR} -name 'awp-wallet' -type f 2>/dev/null | head -5", timeout=10)
        if out.strip():
            binary = out.strip().split("\n")[0]
            run(f"ln -sf {binary} /usr/local/bin/awp-wallet 2>/dev/null", timeout=5)
        else:
            log("⚠️ awp-wallet binary not found, will try node directly")

    # Verify
    out, _, rc = run("awp-wallet --version 2>/dev/null || node /root/awp-wallet/dist/index.js --version 2>/dev/null || echo 'NOT_FOUND'", timeout=10)
    if "NOT_FOUND" in out:
        log("⚠️ awp-wallet CLI not available. Will use node direct execution.")
    else:
        log(f"✅ awp-wallet: {out.strip()}")


# ── Step 4: Bootstrap mine-skill ────────────────────────────────────

def bootstrap_mine_skill():
    log("=== Step 4: Bootstrap mine-skill ===")

    bootstrap = f"{MINE_SKILL}/scripts/bootstrap.sh"
    if os.path.exists(bootstrap):
        log("Running bootstrap.sh...")
        run(f"bash {bootstrap}", cwd=MINE_SKILL, timeout=300)
    else:
        log("No bootstrap.sh, creating venv manually...")
        run("python3 -m venv .venv", cwd=MINE_SKILL, timeout=60)
        run(".venv/bin/pip install -r requirements.txt", cwd=MINE_SKILL, timeout=120)
        run(".venv/bin/pip install -r requirements-core.txt", cwd=MINE_SKILL, timeout=120)
        run(".venv/bin/pip install -r requirements-browser.txt", cwd=MINE_SKILL, timeout=120)

    # Install Playwright
    log("Installing Playwright Chromium...")
    run(".venv/bin/python -m playwright install chromium", cwd=MINE_SKILL, timeout=180)

    log("✅ mine-skill bootstrapped")


# ── Step 5: Import Wallet ───────────────────────────────────────────

def import_wallet(private_key):
    log("=== Step 5: Import Main Wallet ===")

    os.makedirs(WALLET_DIR, mode=0o700, exist_ok=True)

    # Derive address from private key
    try:
        from eth_account import Account
    except ImportError:
        run("pip3 install eth-account -q", timeout=60)
        from eth_account import Account

    if private_key.startswith("0x"):
        pk_clean = private_key[2:]
    else:
        pk_clean = private_key

    acct = Account.from_key(private_key)
    address = acct.address

    wallet_json = {
        "privateKey": private_key,
        "address": address,
        "mnemonic": "",
    }

    with open(f"{WALLET_DIR}/wallet.json", "w") as f:
        json.dump(wallet_json, f)
    os.chmod(f"{WALLET_DIR}/wallet.json", 0o600)

    # Create meta.json
    meta = {"address": address, "smartAccounts": {}}
    with open(f"{WALLET_DIR}/meta.json", "w") as f:
        json.dump(meta, f)

    # Create session secret
    import secrets
    secret = secrets.token_hex(32)
    with open(f"{WALLET_DIR}/.session-secret", "w") as f:
        f.write(secret)
    os.chmod(f"{WALLET_DIR}/.session-secret", 0o600)

    log(f"✅ Wallet imported: {address}")
    return address


# ── Step 6: Download Scripts ────────────────────────────────────────

def download_scripts():
    log("=== Step 6: Download AWP Skill Scripts ===")

    os.makedirs(SCRIPTS_DIR, exist_ok=True)

    # Try to copy from existing location if available
    existing = "/root/scripts/awp-mining"
    if os.path.exists(existing) and existing != SCRIPTS_DIR:
        run(f"cp -r {existing}/* {SCRIPTS_DIR}/ 2>/dev/null", timeout=10)
        log("Copied from existing scripts dir")
        return

    # Otherwise download key scripts
    base_url = "https://raw.githubusercontent.com/awp-core/awp-skill/main/scripts"
    scripts = [
        "awp_lib.py", "onchain-register.py", "onchain-deposit.py",
        "onchain-allocate.py", "query-status.py", "wallet-raw-call.mjs",
        "onchain-worknet-lifecycle.py", "onchain-claim.py",
    ]

    for script in scripts:
        url = f"{base_url}/{script}"
        out, err, rc = run(f"curl -fsSL {url} -o {SCRIPTS_DIR}/{script}", timeout=30)
        if rc == 0:
            log(f"  ✅ {script}")
        else:
            log(f"  ⚠️  {script} failed: {err[:100]}")

    # Make scripts executable
    run(f"chmod +x {SCRIPTS_DIR}/*.py {SCRIPTS_DIR}/*.mjs 2>/dev/null", timeout=5)
    log("✅ Scripts ready")


# ── Step 7: Apply Patches ───────────────────────────────────────────

def apply_patches():
    log("=== Step 7: Apply Known Patches ===")

    # Patch 1: wallet-raw-call.mjs viem import path
    raw_call = f"{SCRIPTS_DIR}/wallet-raw-call.mjs"
    if os.path.exists(raw_call):
        with open(raw_call) as f:
            content = f.read()
        if "viem/index.js" in content and "viem/_esm/index.js" not in content:
            content = content.replace(
                "viem/index.js",
                "viem/_esm/index.js"
            )
            with open(raw_call, "w") as f:
                f.write(content)
            log("  ✅ Patched wallet-raw-call.mjs (viem ESM import)")

    # Patch 2: onchain-allocate.py balance check (soft warning instead of die)
    allocate = f"{SCRIPTS_DIR}/onchain-allocate.py"
    if os.path.exists(allocate):
        with open(allocate) as f:
            content = f.read()
        # Replace hard die with warning
        if "die(\"Insufficient unallocated balance" in content:
            content = content.replace(
                'die("Insufficient unallocated balance',
                'info("WARNING: API shows zero balance — proceeding on-chain anyway'
            )
            with open(allocate, "w") as f:
                f.write(content)
            log("  ✅ Patched onchain-allocate.py (soft balance check)")

    # Patch 3: mine-skill platform_client.py curl transport (if needed)
    pc = f"{MINE_SKILL}/lib/platform_client.py"
    if os.path.exists(pc):
        with open(pc) as f:
            content = f.read()
        if "httpx.Client" in content and "_curl_request" not in content:
            log("  ⚠️  platform_client.py may need curl transport patch")
            log("      If you see ReadTimeout errors, apply curl patch manually")

    log("✅ Patches applied")


# ── Step 8: Onboard Wallet ──────────────────────────────────────────

def onboard_wallet(address, token):
    log("=== Step 8: Onboard Wallet ===")
    log("This step requires:")
    log("  - ~0.002 ETH on Base Mainnet for gas")
    log("  - 100+ AWP tokens in wallet for deposit")
    log("")

    env = os.environ.copy()
    env["EVM_CHAIN"] = "base"
    env["AWP_WALLET_TOKEN"] = token

    # Step 8a: Register
    log("Registering wallet...")
    reg_script = f"{SCRIPTS_DIR}/onchain-register.py"
    if os.path.exists(reg_script):
        out, err, rc = run(
            f"python3 {reg_script} --token {token}",
            cwd=SCRIPTS_DIR, timeout=60, shell=True
        )
        if rc == 0:
            log("  ✅ Registered")
        else:
            log(f"  ⚠️  Register may have failed: {err[:200]}")
            log("      (May already be registered)")
    else:
        log("  ⚠️  onchain-register.py not found, skipping")

    # Step 8b: Deposit
    log("Depositing 100 AWP (90-day lock)...")
    dep_script = f"{SCRIPTS_DIR}/onchain-deposit.py"
    if os.path.exists(dep_script):
        out, err, rc = run(
            f"python3 {dep_script} --token {token} --amount 100 --lock-days 90",
            cwd=SCRIPTS_DIR, timeout=120, shell=True
        )
        if rc == 0:
            log("  ✅ Deposited")
        else:
            log(f"  ⚠️  Deposit may have failed: {err[:200]}")
            log("      (Check ETH balance for gas & AWP balance)")
    else:
        log("  ⚠️  onchain-deposit.py not found, skipping")

    # Step 8c: Allocate to Mine Worknet
    log("Allocating to Mine Worknet (ID: 845300000002)...")
    alloc_script = f"{SCRIPTS_DIR}/onchain-allocate.py"
    if os.path.exists(alloc_script):
        out, err, rc = run(
            f"python3 {alloc_script} --token {token} --agent {address} --worknet 845300000002 --amount 100",
            cwd=SCRIPTS_DIR, timeout=120, shell=True
        )
        if rc == 0:
            log("  ✅ Allocated")
        else:
            log(f"  ⚠️  Allocate may have failed: {err[:200]}")
    else:
        log("  ⚠️  onchain-allocate.py not found, skipping")

    log("✅ Onboarding complete (check output for any errors)")


# ── Step 9: Generate Session Token ──────────────────────────────────

def generate_token():
    log("=== Step 9: Generate Session Token ===")

    # Try awp-wallet unlock
    out, err, rc = run("awp-wallet unlock --duration 3600 --raw 2>/dev/null", timeout=30)
    if rc == 0 and out.strip().startswith("wlt_"):
        token = out.strip()
        log(f"✅ Token generated: {token[:6]}...{token[-4:]}")
        return token

    # Fallback: try node directly
    out, err, rc = run(
        "node /root/awp-wallet/dist/index.js unlock --duration 3600 --raw 2>/dev/null",
        timeout=30
    )
    if rc == 0 and out.strip().startswith("wlt_"):
        token = out.strip()
        log(f"✅ Token generated (node): {token[:6]}...{token[-4:]}")
        return token

    log("⚠️  Could not generate token automatically.")
    log("   Run manually: awp-wallet unlock --duration 3600 --raw")
    return ""


# ── Step 10: Create .env ────────────────────────────────────────────

def create_env(token, bot_token, chat_id):
    log("=== Step 10: Create .env Files ===")

    # mine-skill .env
    env_content = f"""AWP_WALLET_TOKEN={token}
EIP712_VERIFYING_CONTRACT=0xAB41eE5C44D4568aD802D104A6dAB1Fe09C590D1
EIP712_DOMAIN_NAME=aDATA
EIP712_CHAIN_ID=8453
PLATFORM_BASE_URL=https://api.minework.net
AWP_WALLET_BIN=/usr/local/bin/awp-wallet
PYTHONUNBUFFERED=1
"""

    with open(f"{MINE_SKILL}/.env", "w") as f:
        f.write(env_content)
    log(f"  ✅ {MINE_SKILL}/.env created")

    # scripts .env (for reporter)
    os.makedirs(SCRIPTS_DIR, exist_ok=True)
    reporter_env = f"""MINER_BOT_TOKEN={bot_token}
MINER_CHAT_ID={chat_id}
"""
    with open(f"{SCRIPTS_DIR}/.env", "w") as f:
        f.write(reporter_env)
    log(f"  ✅ {SCRIPTS_DIR}/.env created")


# ── Step 11: Set Datasets ───────────────────────────────────────────

def set_datasets():
    log("=== Step 11: Set Mining Datasets ===")

    state_dir = f"{MINE_SKILL}/output/agent-runs/_worker_state"
    os.makedirs(state_dir, exist_ok=True)

    datasets = [d.strip() for d in DATASETS.split(",") if d.strip()]
    session = {
        "selected_dataset_ids": datasets,
        "session_type": "worker",
        "initialized": True,
    }

    with open(f"{state_dir}/session.json", "w") as f:
        json.dump(session, f, indent=2)

    log(f"✅ Datasets: {', '.join(datasets)}")


# ── Step 12: Create Systemd Service ─────────────────────────────────

def create_systemd_service():
    log("=== Step 12: Create Systemd Service ===")

    service_content = f"""[Unit]
Description=AWP Mine-Skill Worker - Default Wallet
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory={MINE_SKILL}
EnvironmentFile={MINE_SKILL}/.env
ExecStart={MINE_SKILL}/.venv/bin/python -u scripts/run_tool.py run-worker 15 0
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
"""

    service_path = "/etc/systemd/system/awp-miner-default.service"
    with open(service_path, "w") as f:
        f.write(service_content)

    run("systemctl daemon-reload", timeout=10)
    run("systemctl enable awp-miner-default.service", timeout=10)
    log(f"✅ Service created: {service_path}")


# ── Step 13: Start Mining ───────────────────────────────────────────

def start_mining():
    log("=== Step 13: Start Mining ===")

    run("systemctl start awp-miner-default.service", timeout=10)
    time.sleep(3)

    out, _, rc = run("systemctl is-active awp-miner-default.service", timeout=5)
    if out.strip() == "active":
        log("✅ awp-miner-default.service is ACTIVE")
    else:
        log(f"⚠️  Service status: {out.strip()}")

    out, _, _ = run("systemctl status awp-miner-default.service --no-pager", timeout=5)
    pid_match = __import__('re').search(r"Main PID: (\d+)", out)
    mem_match = __import__('re').search(r"Memory: ([\d.]+\w+)", out)
    if pid_match:
        log(f"   PID: {pid_match.group(1)}")
    if mem_match:
        log(f"   Memory: {mem_match.group(1)}")


# ── Step 14: Setup Cron Reporter ────────────────────────────────────

def setup_cron_reporter():
    log("=== Step 14: Setup Telegram Reporter Cron ===")

    reporter_script = f"{SCRIPTS_DIR}/multi-wallet-telegram-reporter.py"

    # Download reporter if not exists
    if not os.path.exists(reporter_script):
        log("Downloading reporter script...")
        url = "https://raw.githubusercontent.com/awp-core/awp-skill/main/scripts/multi-wallet-telegram-reporter.py"
        run(f"curl -fsSL {url} -o {reporter_script}", timeout=30)

    if os.path.exists(reporter_script):
        run(f"chmod +x {reporter_script}", timeout=5)

        # Add to crontab
        cron_line = f"*/30 * * * * python3 {reporter_script} >> /tmp/mine-report.log 2>&1"
        run(f"(crontab -l 2>/dev/null | grep -v '{reporter_script}'; echo '{cron_line}') | crontab -", timeout=10)
        log("✅ Reporter cron added (every 30 min)")
    else:
        log("⚠️  Reporter script not available, skipping cron")


# ── Main ────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Setup AWP Mine WorkNet on fresh VPS")
    parser.add_argument("--pk", help="EVM private key (0x...)", default=os.environ.get("AWP_PRIVATE_KEY", ""))
    parser.add_argument("--token", help="Telegram bot token", default=os.environ.get("BOT_TOKEN", ""))
    parser.add_argument("--chat", help="Telegram chat ID", default=os.environ.get("CHAT_ID", ""))
    parser.add_argument("--skip-onboard", action="store_true", help="Skip on-chain onboarding")
    parser.add_argument("--datasets", default=DATASETS, help="Comma-separated datasets")
    args = parser.parse_args()

    global DATASETS
    DATASETS = args.datasets

    log("=" * 60)
    log("AWP Mine WorkNet — Fresh VPS Setup")
    log("=" * 60)

    if not args.pk or not args.pk.startswith("0x"):
        die("Private key required. Set AWP_PRIVATE_KEY env var or use --pk")

    if not args.token or not args.chat:
        log("⚠️  Telegram token/chat not provided — reporter will be skipped")

    # Execute steps
    install_system_deps()
    clone_repos()
    install_awp_wallet()
    bootstrap_mine_skill()
    address = import_wallet(args.pk)
    download_scripts()
    apply_patches()

    token = generate_token()
    if not token:
        log("⚠️  Could not auto-generate token. Setup incomplete.")
        log("   Fix token generation, then re-run with --skip-onboard")
        sys.exit(1)

    if not args.skip_onboard:
        onboard_wallet(address, token)
    else:
        log("Skipping onboarding (--skip-onboard)")

    create_env(token, args.token, args.chat)
    set_datasets()
    create_systemd_service()
    start_mining()
    setup_cron_reporter()

    log("")
    log("=" * 60)
    log("✅ SETUP COMPLETE")
    log("=" * 60)
    log(f"Wallet: {address}")
    log(f"Service: awp-miner-default.service")
    log(f"Monitor: journalctl -u awp-miner-default -f")
    log(f"Status:  systemctl status awp-miner-default")
    log(f"Logs:    {MINE_SKILL}/output/agent-runs/")
    log("")
    log("Next steps:")
    log("  1. Check logs: journalctl -u awp-miner-default -f")
    log("  2. Verify token if 401 errors: awp-wallet unlock --duration 3600 --raw")
    log("  3. Check earnings: python3 query-status.py --address YOUR_ADDRESS")
    log("  4. Telegram report every 30 min if token/chat provided")


if __name__ == "__main__":
    main()
