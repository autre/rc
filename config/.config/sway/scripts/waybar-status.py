#!/usr/bin/env python3
"""Waybar adapter for statusbar.py: i3bar blocks -> waybar custom JSON (streaming)."""

import importlib.util
import json
import locale
import time
from pathlib import Path
from xml.sax.saxutils import escape

spec = importlib.util.spec_from_file_location(
    "statusbar", Path(__file__).with_name("statusbar.py")
)
sb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sb)


def main():
    locale.setlocale(locale.LC_TIME, "")
    previous = None
    while True:
        blocks, previous = sb.status_blocks(previous)
        # No window title. Media/volume: native waybar modules (clickable).
        blocks = [b for b in blocks if b["name"] not in ("window", "media", "volume")]
        text = "".join(
            f'<span fgcolor="{b["color"]}">{escape(b["full_text"])}</span>' for b in blocks
        )
        print(json.dumps({"text": text}), flush=True)
        time.sleep(sb.POLL_INTERVAL)


if __name__ == "__main__":
    main()
