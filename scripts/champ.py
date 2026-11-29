#!/usr/bin/env python3
"""Generate the signal field drawn behind the opening block of the home page.

The field is a Truchet tiling of quarter circles, taken from the quarter circle
of the logo. Each 48px tile holds two arcs of radius 24 that join the middles
of two adjacent sides, around two opposite corners. The orientation of each
tile is drawn at random with a fixed seed, so the drawing is reproducible.

The image is 2560px wide, so the lines do not stop on wide screens. The 30
columns in the middle are drawn with the first seed, in the same order as when
the image was 1440px wide, so the middle of the drawing has not changed. The 12
columns on each side are drawn with another seed. The tiles cover 2592px and
the image keeps the middle 2560px.

The arcs are chained into continuous curves, so the points of light travel
along the curves instead of blinking in place.

Run it from the root of the repository.

    python3 scripts/champ.py

It writes assets/champ.svg, with the moving lights, and assets/champ-fixe.svg,
the same drawing without movement, used when reduced motion is requested.
"""

import random
from pathlib import Path

COLS = 54
CORE_COLS = 30
SIDE_COLS = (COLS - CORE_COLS) // 2
ROWS = 20
TILE = 48
RADIUS = TILE // 2
WIDTH = 2560
CROP = (COLS * TILE - WIDTH) // 2
SEED = 2026
SIDE_SEED = SEED + 2

BASE_COLOR = "#2A2925"
LIGHT_COLOR = "#EAE7DD"
STROKE_WIDTH = "1.5"
DASH = "4 182"
DASH_END = "-1860"
DURATION = "26s"


def is_empty(col, row):
    """The two rows under the header and the clearing where the text sits."""
    if row < 2:
        return True
    return SIDE_COLS + 5 <= col <= SIDE_COLS + 24 and 6 <= row <= 14


def arcs():
    """Return each arc as (start, corner, end), in pixels."""
    core = random.Random(SEED)
    side = random.Random(SIDE_SEED)
    result = []
    for row in range(ROWS):
        for col in range(COLS):
            # Draw for every tile, so the empty ones do not shift the others.
            in_core = SIDE_COLS <= col < SIDE_COLS + CORE_COLS
            flip = (core if in_core else side).random() < 0.5
            if is_empty(col, row):
                continue
            x, y = col * TILE, row * TILE
            top = (x + RADIUS, y)
            bottom = (x + RADIUS, y + TILE)
            left = (x, y + RADIUS)
            right = (x + TILE, y + RADIUS)
            if flip:
                result.append((top, (x + TILE, y), right))
                result.append((bottom, (x, y + TILE), left))
            else:
                result.append((top, (x, y), left))
                result.append((bottom, (x + TILE, y + TILE), right))
    return result


def chains(all_arcs):
    """Join the arcs that share an end into curves, open or closed."""
    ends = {}
    for index, (start, _, end) in enumerate(all_arcs):
        ends.setdefault(start, []).append(index)
        ends.setdefault(end, []).append(index)

    used = set()

    def walk(point, index):
        points = [point]
        while index is not None and index not in used:
            used.add(index)
            start, _, end = all_arcs[index]
            point = end if point == start else start
            points.append(point)
            index = next((i for i in ends[point] if i not in used), None)
        return points

    result = []
    # Open curves first, from one of their two loose ends.
    for point in sorted(ends):
        for index in ends[point]:
            if len(ends[point]) == 1 and index not in used:
                result.append((walk(point, index), False))
    # What is left are closed loops.
    for index in range(len(all_arcs)):
        if index not in used:
            result.append((walk(all_arcs[index][0], index), True))
    return result


def sweep(start, end, corner):
    """SVG sweep flag for the quarter circle from start to end around corner."""
    ax, ay = start[0] - corner[0], start[1] - corner[1]
    bx, by = end[0] - corner[0], end[1] - corner[1]
    return 1 if ax * by - ay * bx > 0 else 0


def path_data(points, corners):
    data = [f"M{points[0][0]} {points[0][1]}"]
    for start, end in zip(points, points[1:]):
        flag = sweep(start, end, corners[(start, end)])
        data.append(f"A{RADIUS} {RADIUS} 0 0 {flag} {end[0]} {end[1]}")
    return "".join(data)


def svg(curves, moving):
    height = ROWS * TILE
    paths = "\n".join(f'<path d="{d}"/>' for d in curves)
    animation = (
        f'<animate attributeName="stroke-dashoffset" from="0" to="{DASH_END}" '
        f'dur="{DURATION}" calcMode="linear" repeatCount="indefinite"/>\n'
        if moving
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{CROP} 0 {WIDTH} {height}" width="{WIDTH}" height="{height}">\n'
        f'<defs>\n<g id="c" fill="none">\n{paths}\n</g>\n</defs>\n'
        f'<use href="#c" stroke="{BASE_COLOR}" stroke-width="{STROKE_WIDTH}"/>\n'
        f'<g stroke="{LIGHT_COLOR}" stroke-width="{STROKE_WIDTH}" stroke-linecap="round" '
        f'stroke-dasharray="{DASH}" stroke-dashoffset="0">\n'
        f"{animation}"
        f'<use href="#c"/>\n'
        f"</g>\n</svg>\n"
    )


def main():
    all_arcs = arcs()
    corners = {}
    for start, corner, end in all_arcs:
        corners[(start, end)] = corner
        corners[(end, start)] = corner
    rng = random.Random(SEED + 1)
    curves = []
    for points, _closed in chains(all_arcs):
        # Half the curves run the other way, so the lights cross each other.
        if rng.random() < 0.5:
            points = points[::-1]
        curves.append(path_data(points, corners))
    assets = Path(__file__).resolve().parent.parent / "assets"
    (assets / "champ.svg").write_text(svg(curves, moving=True))
    (assets / "champ-fixe.svg").write_text(svg(curves, moving=False))
    print(f"{len(all_arcs)} arcs in {len(curves)} curves")


if __name__ == "__main__":
    main()
