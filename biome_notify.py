#!/usr/bin/env python3
"""
Sol's RNG Biome Notifier — Android (Termux + root)
Reads BloxstrapRPC from logcat, identical logic to the Linux macro.

Setup:
    pkg install python
    pip install requests

Usage:
    python /sdcard/biome_notify.py
"""

import subprocess
import json
import time
import os
import sys
import requests
from datetime import datetime, timezone

# ─── CONFIG ───────────────────────────────────────────────────────────────────

WEBHOOK_URL   = "YOUR_WEBHOOK_URL_HERE"
PS_LINK       = "https://www.roblox.com/share?code=50affa05170e1e40b7b3b870f4d57a09&type=Server"
NOTIFY_NORMAL = False  # set True to also notify when biome returns to NORMAL

# Biomes that trigger @everyone
PING_BIOMES   = {"GLITCHED", "DREAMSPACE", "CYBERSPACE"}

# ─── BIOME DATA ───────────────────────────────────────────────────────────────

BIOMES = {
    "WINDY":        {"color": 0xFFFFFF, "emoji": "🌀", "thumb": "https://maxstellar.github.io/biome_thumb/WINDY.png"},
    "RAINY":        {"color": 0x55925F, "emoji": "🌧️", "thumb": "https://maxstellar.github.io/biome_thumb/RAINY.png"},
    "SNOWY":        {"color": 0xFFFFFF, "emoji": "❄️",  "thumb": "https://maxstellar.github.io/biome_thumb/SNOWY.png"},
    "SAND STORM":   {"color": 0xFFA500, "emoji": "🏜️", "thumb": "https://maxstellar.github.io/biome_thumb/SAND%20STORM.png"},
    "HELL":         {"color": 0xFB4F29, "emoji": "🔥", "thumb": "https://maxstellar.github.io/biome_thumb/HELL.png"},
    "STARFALL":     {"color": 0xFFFFFF, "emoji": "🌠", "thumb": "https://maxstellar.github.io/biome_thumb/STARFALL.png"},
    "CORRUPTION":   {"color": 0x800080, "emoji": "🌑", "thumb": "https://maxstellar.github.io/biome_thumb/CORRUPTION.png"},
    "NULL":         {"color": 0x808080, "emoji": "🌫️", "thumb": "https://maxstellar.github.io/biome_thumb/NULL.png"},
    "GLITCHED":     {"color": 0xFFFF00, "emoji": "⚠️", "thumb": "https://i.postimg.cc/mDzwFfX1/GLITCHED.png"},
    "DREAMSPACE":   {"color": 0xFF00FF, "emoji": "💤", "thumb": "https://maxstellar.github.io/biome_thumb/DREAMSPACE.png"},
    "CYBERSPACE":   {"color": 0x4169E1, "emoji": "🌐", "thumb": "https://i.postimg.cc/1XmrGyz3/image.png"},
    "BLOOD RAIN":   {"color": 0x8B0000, "emoji": "🩸", "thumb": "https://maxstellar.github.io/biome_thumb/BLOOD%20RAIN.png"},
    "PUMPKIN MOON": {"color": 0xFF8C00, "emoji": "🎃", "thumb": "https://maxstellar.github.io/biome_thumb/PUMPKIN%20MOON.png"},
    "GRAVEYARD":    {"color": 0x4B0082, "emoji": "🪦", "thumb": "https://maxstellar.github.io/biome_thumb/GRAVEYARD.png"},
    "HEAVEN":       {"color": 0xE7DB43, "emoji": "😇", "thumb": "https://i.postimg.cc/sgVtg88W/heaven.png"},
    "NORMAL":       {"color": 0x00FF00, "emoji": "🌳", "thumb": ""},
}

# ─── DAEMONIZE ────────────────────────────────────────────────────────────────

def daemonize():
    """Detach from terminal so closing Termux doesn't kill the script."""
    if os.fork() > 0:
        sys.exit(0)          # parent exits
    os.setsid()              # new session, detach from terminal
    if os.fork() > 0:
        sys.exit(0)          # second parent exits
    # Redirect stdout/stderr to log file
    log = open("/sdcard/biome.log", "a")
    sys.stdout = log
    sys.stderr = log

# ─── WEBHOOK ──────────────────────────────────────────────────────────────────

def send_webhook(biome: str, ended: bool = False):
    if not WEBHOOK_URL or "YOUR_WEBHOOK" in WEBHOOK_URL:
        print(f"[WEBHOOK] No URL set — would have sent: {'ended' if ended else 'started'} {biome}", flush=True)
        return

    info = BIOMES[biome]

    if ended:
        payload = {"embeds": [{
            "title": f"Biome Ended: {biome}",
            "color": info["color"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "footer": {"text": "Android Biome Notifier"}
        }]}
    else:
        embed = {
            "title": f"{info['emoji']} Biome Started: {biome}",
            "description": f"[Join Server]({PS_LINK})" if PS_LINK else "",
            "color": info["color"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "footer": {"text": "Android Biome Notifier"}
        }
        if info["thumb"]:
            embed["thumbnail"] = {"url": info["thumb"]}
        payload = {
            "content": "@everyone" if biome in PING_BIOMES else "",
            "embeds": [embed]
        }

    try:
        r = requests.post(WEBHOOK_URL, json=payload, timeout=10)
        print(f"[WEBHOOK] {'ended' if ended else 'started'} {biome} → HTTP {r.status_code}", flush=True)
    except Exception as e:
        print(f"[WEBHOOK] Failed: {e}", flush=True)

# ─── PARSER ───────────────────────────────────────────────────────────────────

def parse_biome(line: str) -> str | None:
    if "[BloxstrapRPC]" not in line:
        return None
    json_start = line.find("{")
    if json_start == -1:
        return None
    try:
        data = json.loads(line[json_start:].strip())
        if data.get("command") != "SetRichPresence":
            return None
        biome = data.get("data", {}).get("largeImage", {}).get("hoverText")
        if biome and biome in BIOMES:
            return biome
    except json.JSONDecodeError:
        pass
    return None

# ─── MONITOR ──────────────────────────────────────────────────────────────────

def monitor():
    print(f"[*] Starting logcat monitor — {datetime.now(timezone.utc)}", flush=True)

    proc = subprocess.Popen(
        "su -c '/system/bin/logcat -T 1'",
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1
    )

    current_biome = None

    try:
        for line in proc.stdout:
            biome = parse_biome(line)
            if biome is None or biome == current_biome:
                continue

            prev = current_biome
            current_biome = biome
            print(f"[BIOME] {prev} → {biome}", flush=True)

            if prev and (prev != "NORMAL" or NOTIFY_NORMAL):
                send_webhook(prev, ended=True)

            if biome != "NORMAL" or NOTIFY_NORMAL:
                send_webhook(biome, ended=False)

    except Exception as e:
        print(f"[ERROR] {e}", flush=True)
    finally:
        proc.terminate()
        print("[*] Monitor loop ended, restarting...", flush=True)

# ─── MAIN ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    daemonize()
    while True:
        try:
            monitor()
        except Exception as e:
            print(f"[FATAL] {e}", flush=True)
        time.sleep(3)
