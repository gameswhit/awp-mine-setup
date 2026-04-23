# AWP Mine WorkNet — Fresh VPS Setup

One-run script to set up AWP mining from scratch on a clean Ubuntu VPS using your main wallet.

## Prerequisites

- Ubuntu 22.04+ VPS with root access
- Your main wallet's EVM private key (`0x...`)
- ~0.002 ETH on Base Mainnet (for gas)
- 100+ AWP tokens on Base Mainnet (for deposit)

## Quick Start

```bash
# 1. Download script
curl -fsSL https://raw.githubusercontent.com/gameswhit/awp-mine-setup/main/setup-mine-fresh-vps.py -o setup.py

# 2. Run with your private key
export AWP_PRIVATE_KEY="0xYOUR_PRIVATE_KEY"
export BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN"
export CHAT_ID="YOUR_TELEGRAM_CHAT_ID"

python3 setup.py
```

Or with arguments:
```bash
python3 setup.py --pk 0xYOUR_KEY --token BOT_TOKEN --chat CHAT_ID
```

## What It Does

1. Installs system dependencies (Python 3.11, Node.js, git, build tools)
2. Clones `mine-skill` and `awp-wallet` repositories
3. Bootstraps Python venv + Playwright browsers
4. Imports your wallet from private key
5. Downloads on-chain scripts + applies known patches
6. Onboards wallet (register → deposit 100 AWP → allocate to Mine Worknet)
7. Generates session token and creates `.env`
8. Sets mining datasets (default: arXiv, Wikipedia, LinkedIn Company)
9. Creates systemd service with auto-restart
10. Starts mining worker
11. Sets up Telegram reporter cron (every 30 min)

## Scripts

| Script | Purpose |
|--------|---------|
| `setup-mine-fresh-vps.py` | Full one-run setup from scratch |
| `start-mine-main.py` | Restart / cleanup mine on existing VPS |
| `multi-wallet-telegram-reporter.py` | Telegram status reporter |

## Monitoring

```bash
# Live logs
journalctl -u awp-miner-default -f

# Service status
systemctl status awp-miner-default

# Check earnings
python3 query-status.py --address YOUR_ADDRESS
```

## Skip Onboarding

If wallet already registered/deposited/allocated:
```bash
python3 setup.py --pk 0x... --skip-onboard
```

## Mine WorkNet Info

- Chain: Base Mainnet (chainId 8453)
- Mine Worknet ID: `845300000002`
- Contract: `0xAB41eE5C44D4568aD802D104A6dAB1Fe09C590D1`
