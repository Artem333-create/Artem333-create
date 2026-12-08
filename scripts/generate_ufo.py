import base64
import re
import xml.etree.ElementTree as ET
from pathlib import Path

# =========================
# SETTINGS
# =========================

PILOT_PATH = Path("assets/pilot.png")
DIST_DIR = Path("dist")

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


# =========================
# LOAD ORIGINAL PHOTO
# =========================

def load_pilot():
    if not PILOT_PATH.exists():
        raise FileNotFoundError("assets/pilot.png not found")

    encoded = base64.b64encode(
        PILOT_PATH.read_bytes()
    ).decode("ascii")

    return f"data:image/png;base64,{encoded}"


# =========================
# CREATE UFO
# =========================

def create_ufo(pilot, cx, cy, scale):
    markup = f"""
    <g xmlns="{SVG_NS}"
       xmlns:xlink="{XLINK_NS}"
       class="s s0">

      <g transform="translate({cx} {cy}) scale({scale})">

        <defs>
          <linearGradient id="ufo-metal" x2="0" y2="1">
            <stop offset="0" stop-color="#94a3b8"/>
            <stop offset="0.45" stop-color="#334155"/>
            <stop offset="1" stop-color="#0f172a"/>
          </linearGradient>

          <linearGradient id="ufo-glass" x2="1" y2="1">
            <stop offset="0" stop-color="#bae6fd"
                  stop-opacity="0.45"/>
            <stop offset="1" stop-color="#0284c7"
                  stop-opacity="0.15"/>
          </linearGradient>

          <clipPath id="ufo-cabin">
            <path d="M-8 0 A8 10 0 0 1 8 0 Z"/>
          </clipPath>

          <filter id="ufo-glow"
                  x="-100%" y="-100%"
                  width="300%" height="300%">
            <feGaussianBlur stdDeviation="1.2"/>
          </filter>
        </defs>

        <!-- Glass cabin -->
        <path d="M-9 1 A9 12 0 0 1 9 1 Z"
              fill="#0f2236"
              stroke="#7dd3fc"
              stroke-width="0.8"/>

        <!-- Original pilot photo -->
        <image x="-6.5" y="-10.5"
               width="13" height="13"
               xlink:href="{pilot}"
               preserveAspectRatio="xMidYMid meet"
               clip-path="url(#ufo-cabin)"/>

        <!-- Glass reflection -->
        <path d="M-9 1 A9 12 0 0 1 9 1 Z"
              fill="url(#ufo-glass)"/>

        <path d="M-6 -5 Q-5 -9 -2 -10"
              fill="none"
              stroke="#e0f2fe"
              stroke-opacity="0.7"
              stroke-width="0.7"
              stroke-linecap="round"/>

        <!-- Main UFO body -->
        <ellipse cx="0" cy="3.5"
                 rx="17" ry="5.5"
                 fill="url(#ufo-metal)"
                 stroke="#64748b"
                 stroke-width="0.5"/>

        <ellipse cx="0" cy="1.5"
                 rx="17" ry="3.8"
                 fill="#334155"
                 stroke="#94a3b8"
                 stroke-width="0.5"/>

        <!-- Soft cyan glow -->
        <path d="M-16 4 Q0 12 16 4"
              fill="none"
              stroke="#00d9ff"
              stroke-width="2.5"
              filter="url(#ufo-glow)"/>

        <!-- Sharp neon outline -->
        <path d="M-16 4 Q0 12 16 4"
              fill="none"
              stroke="#38dfff"
              stroke-width="1"
              stroke-linecap="round"/>

        <!-- Bottom light -->
        <ellipse cx="0" cy="8"
                 rx="4.5" ry="1"
                 fill="#67e8f9"/>

      </g>
    </g>
    """

    return ET.fromstring(markup)


# =========================
# REPLACE SNAKE WITH UFO
# =========================

def convert_svg(source, destination, pilot):
    tree = ET.parse(source)
    root = tree.getroot()

    snake_parts = []
    head = None

    for parent in root.iter():
        for element in list(parent):
            classes = element.get("class", "").split()

            if "s" not in classes:
                continue

            if any(re.fullmatch(r"s\d+", c) for c in classes):
                snake_parts.append((parent, element))

                if "s0" in classes:
                    head = element

    if head is None:
        raise RuntimeError(
            "Original snake head (s0) not found"
        )

    # Original snake head position
    x = float(head.get("x", "0"))
    y = float(head.get("y", "0"))

    width = float(head.get("width", "14"))
    height = float(head.get("height", "14"))

    cx = x + width / 2
    cy = y + height / 2

    # UFO size
    scale = width / 14 * 0.85

    # Keep original movement and remove snake body
    for parent, element in snake_parts:
        if element is head:
            index = list(parent).index(element)
            parent.remove(element)

            ufo = create_ufo(pilot, cx, cy, scale)
            parent.insert(index, ufo)
        else:
            parent.remove(element)

    # Extra space to prevent clipping
    viewbox = root.get("viewBox")

    if viewbox:
        values = [
            float(value)
            for value in re.split(r"[\s,]+", viewbox.strip())
        ]

        if len(values) == 4:
            vx, vy, vw, vh = values
            padding = 16

            root.set(
                "viewBox",
                f"{vx-padding} {vy-padding} "
                f"{vw+padding*2} {vh+padding*2}"
            )

    tree.write(
        destination,
        encoding="utf-8",
        xml_declaration=True
    )

    print(f"Created: {destination}")


# =========================
# GENERATE DARK AND LIGHT
# =========================

def main():
    DIST_DIR.mkdir(exist_ok=True)

    pilot = load_pilot()

    convert_svg(
        "temp/snake-dark.svg",
        DIST_DIR / "github-ufo-dark.svg",
        pilot
    )

    convert_svg(
        "temp/snake.svg",
        DIST_DIR / "github-ufo.svg",
        pilot
    )

    print("UFO animation generated successfully!")


if __name__ == "__main__":
    main()