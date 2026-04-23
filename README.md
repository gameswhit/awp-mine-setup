# AWP Mine WorkNet — Fresh VPS Setup

One-run script to set up AWP mining from scratch on a clean Ubuntu VPS using your main wallet.

## Prerequisites

- Ubuntu 22.04+ VPS with root access
- Your main wallet's EVM private key (`0x...`)
- ~0.002 ETH on Base Mainnet (for gas)
- 100+ AWP tokens on Base Mainnet (for deposit)

## Quick Start

```bash
# Download and run
curl -fsSL https://raw.githubusercontent.com/gameswhit/awp-mine-setup/main/setup-mine-fresh-vps.py -o setup.py
python3 setup.py --pk 0xYOUR_KEY --token BOT_TOKEN --chat CHAT_ID
```

## Scripts

| Script | Purpose |
|--------|---------|
| `setup-mine-fresh-vps.py` | Full one-run setup from scratch |
| `start-mine-main.py` | Restart / cleanup mine on existing VPS |
| `multi-wallet-telegram-reporter.py` | Telegram status reporter |

## Monitoring

```bash
journalctl -u awp-miner-default -f
systemctl status awp-miner-default
```
