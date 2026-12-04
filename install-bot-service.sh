#!/bin/bash
# (Re)install and start the DYOR Telegram bot as a system service.
# Needed after a VM replacement: /etc/systemd/system does not persist,
# while this script does. Run it from a shell that carries the egress
# proxy variables (the normal operator shell): it copies the 8 proxy
# values from the environment into the unit without printing them —
# the bare systemd environment has no proxy and Telegram calls then
# fail with SSL WRONG_VERSION_NUMBER.
set -euo pipefail

python3 - <<'PYEOF'
import os

PROXY_VARS = [
    "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY",
    "ALL_PROXY", "all_proxy", "no_proxy", "NO_PROXY",
]
env_lines = "\n".join(
    f'Environment="{name}={os.environ[name]}"'
    for name in PROXY_VARS
    if os.environ.get(name)
)
unit = f"""[Unit]
Description=DYOR Telegram bot (@dyorcheck_bot)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/hatch/workspace/superteam/dyor
ExecStart=/usr/bin/python3 /home/hatch/workspace/superteam/dyor/telegram_bot.py
Restart=on-failure
RestartSec=5
{env_lines}

[Install]
WantedBy=multi-user.target
"""
with open("/etc/systemd/system/dyor-bot.service", "w") as fh:
    fh.write(unit)
print("unit written")
PYEOF

systemctl daemon-reload
systemctl enable --now dyor-bot
systemctl is-active dyor-bot
