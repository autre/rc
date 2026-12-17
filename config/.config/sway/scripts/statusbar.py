#!/usr/bin/env python3
"""A small, dependency-free i3bar status feed for swaybar."""

import json
import locale
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

POLL_INTERVAL = 2

if os.environ.get("SWAY_PROFILE") == "openlook":
    TEXT, SUBTEXT = "#000000", "#404040"
    BLUE, GREEN, YELLOW = "#1a3a6b", "#14532d", "#7a5a00"
    RED, MAUVE, TEAL = "#8b0000", "#4b1a5e", "#0f4c4c"
else:
    TEXT, SUBTEXT = "#cdd6f4", "#a6adc8"
    BLUE, GREEN, YELLOW = "#89b4fa", "#a6e3a1", "#f9e2af"
    RED, MAUVE, TEAL = "#f38ba8", "#cba6f7", "#94e2d5"

FOCUSED = {"title": ""}


def run(command):
    """Run an optional helper without ever breaking the status feed."""
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def block(name, text, color=TEXT):
    return {
        "name": name,
        "instance": name,
        "full_text": f" {text} ",
        "color": color,
        "separator": False,
        "separator_block_width": 8,
        "urgent": name == "battery" and color == RED,
    }


def shorten(text, limit=64):
    return text if len(text) <= limit else text[: limit - 3] + "..."


def focused_node(node):
    """Depth-first search for the focused toplevel window in a sway tree."""
    if (
        node.get("focused")
        and node.get("type") == "con"
        and (node.get("app_id") or node.get("window_properties"))
    ):
        return node
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        found = focused_node(child)
        if found:
            return found
    return None


def window_title(tree):
    node = focused_node(tree)
    if node is None:
        return ""
    app = (node.get("app_id") or "").strip()
    if not app:
        app = ((node.get("window_properties") or {}).get("class") or "").strip()
    title = (node.get("name") or "").strip()
    if app and title and title.casefold() != app.casefold():
        return shorten(f"{app} — {title}")
    return shorten(title or app)


def read_window_title():
    output = run(["swaymsg", "-t", "get_tree"])
    if not output:
        return ""
    try:
        return window_title(json.loads(output))
    except json.JSONDecodeError:
        return ""


def watch_windows(state):
    """Keep the focused window title current, re-subscribing after sway restarts."""
    while True:
        try:
            process = subprocess.Popen(
                ["swaymsg", "-t", "subscribe", '["window","workspace"]'],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        except OSError:
            time.sleep(POLL_INTERVAL)
            continue
        state["title"] = read_window_title()
        for _event in process.stdout:
            state["title"] = read_window_title()
        process.wait()
        time.sleep(1)


def cpu_usage(previous):
    current = {}
    for line in Path("/proc/stat").read_text().splitlines():
        fields = line.split()
        if not fields or not fields[0].startswith("cpu"):
            continue
        values = [int(value) for value in fields[1:]]
        current[fields[0]] = (sum(values), values[3] + values[4])

    def usage_since(name):
        total, idle = current[name]
        old = previous.get(name) if previous else None
        if not old or total == old[0]:
            return 0
        usage = round(100 * (1 - (idle - old[1]) / (total - old[0])))
        return max(0, min(100, usage))

    core_names = sorted(
        (name for name in current if name != "cpu"),
        key=lambda name: int(name[3:]),
    )
    return usage_since("cpu"), [usage_since(name) for name in core_names], current


def cpu_bar(load):
    levels = "▁▂▃▄▅▆▇█"
    return levels[min(7, round(load * 7 / 100))]


def memory_usage():
    values = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        values[key] = int(value.split()[0])
    used = values["MemTotal"] - values["MemAvailable"]
    return round(100 * used / values["MemTotal"]), used / 1024 / 1024


def network():
    """Show the first Wi-Fi connection reported by iwd/iwctl."""
    if not shutil.which("iwctl"):
        return None
    interfaces = [
        path.name for path in Path("/sys/class/net").iterdir()
        if (path / "wireless").exists()
    ]
    for interface in sorted(interfaces):
        output = run(["iwctl", "station", interface, "show"])
        properties = {}
        for line in output.splitlines():
            match = re.match(r"^\s*(State|Connected network|RSSI)\s+(.+?)\s*$", line)
            if match:
                properties[match.group(1)] = match.group(2)
        if properties.get("State") != "connected":
            continue
        ssid = properties.get("Connected network", interface)
        if len(ssid) > 20:
            ssid = ssid[:17] + "..."
        rssi_text = properties.get("RSSI", "")
        try:
            rssi = int(rssi_text.split()[0])
            color = GREEN if rssi >= -67 else YELLOW if rssi >= -75 else RED
            signal = f" {rssi}dBm"
        except (ValueError, IndexError):
            color, signal = BLUE, ""
        return block("network", f"WIFI {ssid}{signal}", color)
    return block("network", "WIFI offline", RED) if interfaces else None


def volume():
    if not shutil.which("pactl"):
        return None
    mute = run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
    levels = run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
    percentages = [part for part in levels.split() if part.endswith("%")]
    if not percentages:
        return None
    level = percentages[0]
    muted = "yes" in mute.lower()
    return block("volume", f"MUTE {level}" if muted else f"VOL {level}", RED if muted else BLUE)


def battery():
    batteries = sorted(Path("/sys/class/power_supply").glob("BAT*"))
    if not batteries:
        return None
    battery_path = batteries[0]
    try:
        capacity = int((battery_path / "capacity").read_text().strip())
        status = (battery_path / "status").read_text().strip()
    except (OSError, ValueError):
        return None
    color = GREEN if capacity > 50 else YELLOW if capacity > 20 else RED
    label = "CHG" if status == "Charging" else "FULL" if status == "Full" else "BAT"
    return block("battery", f"{label} {capacity}%", color)


def media():
    if not shutil.which("playerctl"):
        return None
    metadata = run([
        "playerctl", "metadata", "--format", "{{status}}|{{artist}}|{{title}}"
    ])
    if not metadata or metadata.startswith("Stopped"):
        return None
    status, artist, title = (metadata.split("|", 2) + ["", ""])[:3]
    track = f"{artist} — {title}" if artist else title
    if len(track) > 48:
        track = track[:45] + "..."
    return block("media", f"{'PAUSE' if status == 'Paused' else 'PLAY'} {track}", MAUVE)


def status_blocks(previous_cpu):
    blocks = []
    title = FOCUSED["title"]
    if title:
        blocks.append(block("window", title, TEXT))

    current_media = media()
    if current_media:
        blocks.append(current_media)

    current_network = network()
    if current_network:
        blocks.append(current_network)

    usage, core_loads, previous_cpu = cpu_usage(previous_cpu)
    bars = "".join(cpu_bar(load) for load in core_loads)
    grouped_bars = " ".join(bars[index:index + 4] for index in range(0, len(bars), 4))
    blocks.append(block("cpu", f"CPU {usage:2d}%  {grouped_bars}", TEAL))
    memory_percent, memory_gib = memory_usage()
    blocks.append(block("memory", f"MEM {memory_gib:.1f}G {memory_percent}%", TEAL))

    current_volume = volume()
    if current_volume:
        blocks.append(current_volume)
    current_battery = battery()
    if current_battery:
        blocks.append(current_battery)

    now = datetime.now()
    blocks.append(block("date", now.strftime("%a %d %b"), SUBTEXT))
    blocks.append(block("clock", now.strftime("%-I:%M:%S %p"), GREEN))
    return blocks, previous_cpu


def handle_click(event):
    name = event.get("name")
    button = event.get("button")
    if name == "volume" and shutil.which("pactl"):
        action = {
            1: ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"],
            4: ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%"],
            5: ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%"],
        }.get(button)
        if action:
            subprocess.Popen(action, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif name == "media" and shutil.which("playerctl"):
        action = {1: "play-pause", 4: "next", 5: "previous"}.get(button)
        if action:
            subprocess.Popen(
                ["playerctl", action],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def read_clicks():
    """Decode the incremental JSON array used by the i3bar click protocol."""
    decoder = json.JSONDecoder()
    buffered = ""
    while True:
        chunk = sys.stdin.read(1)
        if not chunk:
            return
        buffered += chunk
        while buffered:
            buffered = buffered.lstrip(" \t\r\n,[")
            if not buffered or buffered.startswith("]"):
                buffered = ""
                break
            try:
                event, end = decoder.raw_decode(buffered)
            except json.JSONDecodeError:
                break
            if isinstance(event, dict):
                try:
                    handle_click(event)
                except OSError:
                    pass
            buffered = buffered[end:]


def main():
    locale.setlocale(locale.LC_TIME, "")
    threading.Thread(target=read_clicks, daemon=True).start()
    FOCUSED["title"] = read_window_title()
    threading.Thread(target=watch_windows, args=(FOCUSED,), daemon=True).start()
    print(json.dumps({"version": 1, "click_events": True}), flush=True)
    print("[", flush=True)
    previous_cpu = None
    first = True
    while True:
        blocks, previous_cpu = status_blocks(previous_cpu)
        print(("" if first else ",") + json.dumps(blocks), flush=True)
        first = False
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
