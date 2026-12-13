#!/usr/bin/env bash
# Pi 5 owner install. No root, no OS changes, no WhatsApp or wallet keys read.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
units="$HOME/.config/systemd/user"
envdir="$HOME/.local/share/emin-e5"
inbox="$units/emin-inbox.service"
services=(emin.service emin-whatsapp.service)
case "${1:-check}" in
  disable)
    systemctl --user disable --now emin-inbox.service
    for service in "${services[@]}"; do
      rm -f "$units/$service.d/90-emin-assistant.conf"
    done
    systemctl --user daemon-reload
    systemctl --user restart "${services[@]}"
    exit ;;
  check|enable) ;;
  *) echo "Use check, enable or disable"; exit 2 ;;
esac
if [[ ! -x "$envdir/bin/python" ]]; then python3 -m venv "$envdir"; fi
py="$envdir/bin/python"
"$py" -m pip install -q --only-binary=:all: 'numpy==2.3.5' 'onnxruntime==1.32.0' 'tokenizers==0.23.3'
export OPENBLAS_NUM_THREADS=1
"$py" -m scripts.assistant --download --check
"$py" -m scripts.decisions
for module in assistant assistant_check profile decisions offline local_ux hosted_ux; do
  "$py" -m unittest discover -s tests -p "test_${module}.py"
done
if [[ ${1:-check} == check ]]; then exit; fi

# Make sure the checkout being activated is actually used by both existing services.
for service in "${services[@]}"; do
  [[ "$(systemctl --user show "$service" -p WorkingDirectory --value)" == "$PWD" ]] ||
    { echo "Wrong checkout for $service"; exit 1; }
  systemctl --user is-active --quiet "$service"
done
"$py" - <<'PY'
from pathlib import Path
from emin import agents, diagnostics
import sqlite3, shutil
home = Path.home()/".emin"
cfg = agents.configuration(home)
if cfg['cea_model']!='local' or cfg.get('delegate') or cfg.get('local_fallback') or cfg.get('paymentrequired'):
    raise SystemExit("Keep the local-only Pi profile for this trial.")
if cfg['local']['model'] not in diagnostics.models(cfg['local']['url']):
    raise SystemExit("The local model ID does not match the running server.")
if cfg.get('features',{}).get('voice',True) and cfg.get('voice') and (not shutil.which('ffmpeg') or not cfg.get('voice_url') or not diagnostics.models(cfg['voice_url'])):
    raise SystemExit("Check the local audio server and voice settings.")
db=sqlite3.connect((home/"state.db").as_uri()+"?mode=ro",uri=True)
if db.execute("SELECT 1 FROM jobs WHERE state='running' LIMIT 1").fetchone():
    raise SystemExit("Finish the current reply before activating.")
PY
mkdir -p "$units"
cat > "$inbox" <<EOF
[Unit]
Description=Emin local Inbox
[Service]
WorkingDirectory=$PWD
ExecStart=$py -m scripts.assistant
Environment=OPENBLAS_NUM_THREADS=1
Environment=HF_HUB_OFFLINE=1
Restart=on-failure
RestartSec=10
UMask=0077
NoNewPrivileges=yes
[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
systemctl --user enable emin-inbox.service
systemctl --user restart emin-inbox.service
ready=false
for _ in {1..60}; do
  if systemctl --user is-active --quiet emin-inbox.service && curl -fsS --max-time 2 http://127.0.0.1:18788/ready 2>/dev/null | grep 'emin-inbox' >/dev/null; then
    ready=true; break
  fi
  sleep 1
done
$ready || { echo "Inbox unavailable. Check port 18788 and journalctl --user -u emin-inbox."; exit 1; }
for service in "${services[@]}"; do
  mkdir -p "$units/$service.d"
  printf '[Service]\nEnvironment=EMIN_ASSISTANT=1\nEnvironment=EMIN_DECISION_PORT=18788\n' >"$units/$service.d/90-emin-assistant.conf"
done
systemctl --user daemon-reload
systemctl --user restart "${services[@]}"
sleep 3
for service in "${services[@]}" emin-inbox.service; do
  systemctl --user is-active "$service"
done
git rev-parse HEAD
