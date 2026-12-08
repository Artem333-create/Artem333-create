import os
import io
import math
import json
import urllib.request
from datetime import datetime
from PIL import Image, ImageDraw, ImageFilter, ImageOps

# =========================
# SETTINGS
# =========================
CELL = 16
GAP = 4
ROWS = 7
COLS = 53

MARGIN_X = 28
MARGIN_Y = 24

GRID_W = COLS * (CELL + GAP) - GAP
GRID_H = ROWS * (CELL + GAP) - GAP

WIDTH = MARGIN_X * 2 + GRID_W
HEIGHT = 220

FRAMES = 48
FRAME_DURATION = 80  # ms, швидше ніж попередній варіант

DIST_DIR = "dist"
ASSETS_DIR = "assets"
PILOT_PATH = os.path.join(ASSETS_DIR, "pilot.png")

DARK_BG = "#0d1117"
LIGHT_BG = "#ffffff"

# GitHub-like colors
DARK_EMPTY = "#161b22"
LIGHT_EMPTY = "#ebedf0"

DARK_LEVELS = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]
LIGHT_LEVELS = ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]


# =========================
# HELPERS
# =========================
def ensure_dirs():
    os.makedirs(DIST_DIR, exist_ok=True)


def clamp(value, min_value, max_value):
    return max(min_value, min(value, max_value))


def github_color(level, dark=True):
    levels = DARK_LEVELS if dark else LIGHT_LEVELS
    return levels[clamp(level, 0, 4)]


def get_env(name, default=""):
    return os.environ.get(name, default)


# =========================
# FETCH REAL CONTRIBUTIONS
# =========================
def fetch_contributions():
    username = get_env("GITHUB_REPOSITORY_OWNER")
    token = get_env("GITHUB_TOKEN")

    if not username or not token:
        if get_env("GITHUB_ACTIONS") == "true":
            raise RuntimeError("Missing GitHub credentials")

        return demo_contributions()

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                contributionCount
                contributionLevel
                date
                weekday
              }
            }
          }
        }
      }
    }
    """

    payload = json.dumps({
        "query": query,
        "variables": {"login": username}
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "github-ufo-generator"
        },
        method="POST"
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    if data.get("errors"):
        raise RuntimeError(str(data["errors"]))

    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]

    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }

    grid = []

    for week in weeks:
        column = [
            {"count": 0, "level": 0, "date": ""}
            for _ in range(ROWS)
        ]

        for day in week["contributionDays"]:
            column[day["weekday"]] = {
                "count": day["contributionCount"],
                "level": level_map.get(day["contributionLevel"], 0),
                "date": day["date"],
            }

        grid.append(column)

    while len(grid) < COLS:
        grid.insert(0, [
            {"count": 0, "level": 0, "date": ""}
            for _ in range(ROWS)
        ])

    return grid[-COLS:]


# =========================
# PILOT IMAGE
# =========================
def load_pilot():
    if not os.path.exists(PILOT_PATH):
        raise FileNotFoundError(
            f"Не знайдено {PILOT_PATH}. "
            f"Переконайся, що файл існує і називається pilot.png"
        )

    pilot = Image.open(PILOT_PATH).convert("RGBA")

    # Робимо квадрат
    size = min(pilot.size)
    left = (pilot.width - size) // 2
    top = (pilot.height - size) // 2
    pilot = pilot.crop((left, top, left + size, top + size))

    pilot = pilot.resize((74, 74), Image.LANCZOS)

    # кругла маска
    mask = Image.new("L", pilot.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((0, 0, pilot.size[0] - 1, pilot.size[1] - 1), fill=255)

    result = Image.new("RGBA", pilot.size, (0, 0, 0, 0))
    result.paste(pilot, (0, 0), mask)

    return result


# =========================
# UFO DRAWING
# =========================
def create_ufo_sprite(pilot_img):
    w, h = 140, 90
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # glow
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((25, 36, 115, 68), fill=(0, 210, 255, 90))
    gdraw.ellipse((44, 8, 96, 52), fill=(0, 180, 255, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(10))
    img.alpha_composite(glow)

    # body shadow
    draw.ellipse((24, 38, 116, 64), fill=(30, 45, 70, 255))

    # neon ring
    draw.ellipse((22, 40, 118, 60), fill=(70, 230, 255, 255))
    draw.ellipse((26, 42, 114, 56), fill=(28, 35, 48, 255))

    # dome
    dome = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(dome)
    ddraw.ellipse((42, 8, 98, 56), fill=(120, 190, 255, 60), outline=(130, 220, 255, 180), width=2)
    dome = dome.filter(ImageFilter.GaussianBlur(0.5))
    img.alpha_composite(dome)

    # paste pilot into dome
    px = (w - pilot_img.width) // 2
    py = 12
    img.alpha_composite(pilot_img, (px, py))

    # under light
    beam = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(beam)
    bdraw.ellipse((48, 58, 92, 76), fill=(0, 220, 255, 120))
    beam = beam.filter(ImageFilter.GaussianBlur(10))
    img.alpha_composite(beam)

    return img


# =========================
# GRID / PATH
# =========================
def cell_position(col, row):
    x = MARGIN_X + col * (CELL + GAP)
    y = MARGIN_Y + row * (CELL + GAP)
    return x, y


def build_active_path(grid):
    active = []
    for col in range(COLS):
        for row in range(ROWS):
            if grid[col][row]["level"] > 0:
                x, y = cell_position(col, row)
                active.append((x + CELL // 2, y + CELL // 2))

    if not active:
        # якщо активності нема — летимо по середній лінії
        for col in range(COLS):
            x, y = cell_position(col, 3)
            active.append((x + CELL // 2, y + CELL // 2))

    return active


def interpolate_path(points, steps):
    if len(points) == 1:
        return [points[0]] * steps

    result = []
    total_segments = len(points) - 1

    for i in range(steps):
        t = i / max(steps - 1, 1)
        pos = t * total_segments
        idx = min(int(pos), total_segments - 1)
        local_t = pos - idx

        x1, y1 = points[idx]
        x2, y2 = points[idx + 1]

        # smoothstep
        s = local_t * local_t * (3 - 2 * local_t)

        x = x1 + (x2 - x1) * s
        y = y1 + (y2 - y1) * s
        result.append((x, y))

    return result


# =========================
# DRAW FRAME
# =========================
def draw_grid(base, grid, dark=True, collected_index=0):
    draw = ImageDraw.Draw(base)
    empty_color = DARK_EMPTY if dark else LIGHT_EMPTY

    # path threshold: скільки клітинок уже "зібрали"
    active_seen = 0

    for col in range(COLS):
        for row in range(ROWS):
            x, y = cell_position(col, row)
            level = grid[col][row]["level"]

            color = empty_color

            if level > 0:
                if active_seen <= collected_index:
                    color = github_color(level, dark)
                else:
                    color = empty_color
                active_seen += 1

            draw.rounded_rectangle(
                (x, y, x + CELL, y + CELL),
                radius=4,
                fill=color
            )


def draw_trail(base, positions, current_index):
    trail = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(trail)

    start = max(0, current_index - 8)
    points = positions[start:current_index + 1]

    for i in range(1, len(points)):
        alpha = int(180 * (i / len(points)))
        width = int(2 + 6 * (i / len(points)))
        draw.line([points[i - 1], points[i]], fill=(0, 200, 255, alpha), width=width)

    trail = trail.filter(ImageFilter.GaussianBlur(6))
    base.alpha_composite(trail)


def draw_ufo(base, ufo, x, y, angle=0):
    rotated = ufo.rotate(angle, resample=Image.BICUBIC, expand=True)
    px = int(x - rotated.width / 2)
    py = int(y - rotated.height / 2 - 10)
    base.alpha_composite(rotated, (px, py))


def create_frame(grid, positions, ufo_sprite, frame_index, dark=True):
    bg = DARK_BG if dark else LIGHT_BG
    frame = Image.new("RGBA", (WIDTH, HEIGHT), bg)

    draw_grid(frame, grid, dark=dark, collected_index=frame_index)
    draw_trail(frame, positions, frame_index)

    x, y = positions[frame_index]

    # невеликий нахил тарілки за напрямком
    angle = 0
    if frame_index < len(positions) - 1:
        nx, ny = positions[frame_index + 1]
        angle = clamp((ny - y) * 0.8, -18, 18)

    draw_ufo(frame, ufo_sprite, x, y, angle=angle)

    return frame


# =========================
# GENERATE FILES
# =========================
def save_gif(frames, path):
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        optimize=False,
        duration=FRAME_DURATION,
        loop=0,
        disposal=2
    )


def save_preview_png(frame, path):
    frame.save(path, format="PNG")


def generate_theme(grid, dark=True):
    pilot = load_pilot()
    ufo = create_ufo_sprite(pilot)
    path_points = build_active_path(grid)
    positions = interpolate_path(path_points, FRAMES)

    frames = []
    for i in range(FRAMES):
        frame = create_frame(grid, positions, ufo, i, dark=dark)
        frames.append(frame)

    return frames


def main():
    ensure_dirs()
    grid = fetch_contributions()

    dark_frames = generate_theme(grid, dark=True)
    light_frames = generate_theme(grid, dark=False)

    save_gif(dark_frames, os.path.join(DIST_DIR, "github-ufo-dark.gif"))
    save_gif(light_frames, os.path.join(DIST_DIR, "github-ufo.gif"))

    save_preview_png(dark_frames[-1], os.path.join(DIST_DIR, "github-ufo-dark.png"))
    save_preview_png(light_frames[-1], os.path.join(DIST_DIR, "github-ufo.png"))

    print("Done! Files generated in dist/")


if __name__ == "__main__":
    main()