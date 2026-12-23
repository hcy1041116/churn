#!/usr/bin/env bash
# 開發用：把 tableau/churn.twbx 複製到 Windows 文件夾，用 Tableau Public 打開並截它的視窗。只關自己上次開的那個 PID
# 用法：scripts/tab_preview.sh <輸出圖檔前綴> [等待秒數]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); PIDFILE="$ROOT/.tableau.pid"
DOC=$(powershell.exe -NoProfile -Command '[Environment]::GetFolderPath("MyDocuments")' | tr -d '\r'); WT=$(powershell.exe -NoProfile -Command '$env:TEMP' | tr -d '\r')
if [ -f "$PIDFILE" ]; then
  powershell.exe -NoProfile -Command "Get-Process -Id $(cat "$PIDFILE") -ErrorAction SilentlyContinue | ? ProcessName -eq 'tabpublic' | Stop-Process -Force" || true; sleep 3
fi
D="$(wslpath "$DOC")/churn_tableau_v2"; mkdir -p "$D"; cp "$ROOT/tableau/churn.twbx" "$D/"
powershell.exe -NoProfile -Command "\$e=(Get-ChildItem 'C:\\Program Files\\Tableau\\*\\bin\\tabpublic.exe' | Select -Last 1).FullName; (Start-Process \$e -ArgumentList ('\"' + '$DOC\\churn_tableau_v2\\churn.twbx' + '\"') -PassThru).Id" | tr -d '\r' > "$PIDFILE"
sleep "${2:-40}"
mkdir -p "$(wslpath "$WT")/awpbi"; rm -f "$(wslpath "$WT")"/awpbi/tab[0-9].png
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$ROOT/scripts/tab_win.ps1")" "$(cat "$PIDFILE")" "$WT\\awpbi\\tab" | tr -d '\r'
for f in "$(wslpath "$WT")"/awpbi/tab[0-9].png; do cp "$f" "$1$(basename "$f" .png | tr -dc 0-9).png"; done
