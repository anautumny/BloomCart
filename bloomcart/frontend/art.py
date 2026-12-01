"""Readable botanical silhouettes with shaded binary texture."""

from functools import lru_cache
from math import cos, pi, sin

from bloomcart.domain.art_catalog import COLORS, FLOWERS, WRAPS, RIBBON_COLORS, DEFAULT_COLORS, ARRANGEMENTS, bouquet_image, wrap_image, product_image, wrap_thumbnail_image


def _shade(color: str, amount: float) -> str:
    channels = [int(color[index:index + 2], 16) for index in (1, 3, 5)]
    return "#" + "".join(f"{round(channel + (255 - channel) * amount if amount >= 0 else channel * (1 + amount)):02x}" for channel in channels)


def transform_point(x: float, y: float, head: tuple[float, float, float, float]) -> tuple[float, float]:
    cx, cy, scale, tilt = head
    return cx + scale * (x*cos(tilt) - y*sin(tilt)), cy + scale * (x*sin(tilt) + y*cos(tilt))


def arrangement_layout(kind: str) -> tuple[tuple[float, float, float, float], ...]:
    if kind == "single":
        return ((400, 270, 1.4, .10),)
    if kind == "gift":
        return ((250,250,.78,-.2),(535,230,.76,.2),(170,450,.72,-.25),
                (625,445,.72,.18),(403,380,1.04,-.03))
    return ((260,185,.74,-.17),(583,222,.67,.2),(145,389,.67,-.22),
            (657,440,.65,.2),(276,550,.58,-.22),(549,563,.55,.16),(417,370,1.06,-.06))


def stem_curve(flower: str, head: tuple[float, float, float, float], kind: str = "bouquet"):
    attachment_y = {"tulip":112, "lavender_bouquet":42}.get(flower, 0)
    attachment = transform_point(0, attachment_y, head)
    tangent = transform_point(0, attachment_y + 150, head)
    bottom = (403, 875 if kind == "gift" else 935)
    return (bottom, (403 + (attachment[0]-403)*.12, 780), tangent, attachment)


def bezier_point(points, t: float) -> tuple[float, float]:
    weights = ((1-t)**3, 3*(1-t)**2*t, 3*(1-t)*t*t, t**3)
    return tuple(sum(point[axis]*weight for point,weight in zip(points,weights)) for axis in (0,1))


@lru_cache(maxsize=384)
def binary_flower_svg(flower: str, color: str, wrap: str = "silk_bow", ribbon: str = "blue", layer: str = "all", arrangement: str = "bouquet", thumbnail: bool = False) -> str:
    """Shaded blooms and packaging stay visible beneath their binary texture."""
    if flower not in FLOWERS or color not in COLORS or wrap not in WRAPS or ribbon not in RIBBON_COLORS or layer not in {"all","bouquet","wrap"} or arrangement not in ARRANGEMENTS:
        raise ValueError("Unknown flower palette.")
    base = COLORS[color]["hex"]
    tie = RIBBON_COLORS[ribbon]["hex"]
    cells = {}
    active_transform = None
    transform_origin = (0,0)
    dx, dy = 6, 7.5

    def put(x, y, fill):
        if active_transform is not None:
            x,y = transform_point(x-transform_origin[0], y-transform_origin[1], active_transform)
        if 0 <= x < 800 and 0 <= y < 1000:
            cells[round(x / dx), round(y / dy)] = fill

    def stamp(cx, cy, scale, angle, bounds, sample):
        left, top, right, bottom = bounds
        rotation_x, rotation_y = cos(angle), sin(angle)
        for row in range(int(top / dy) - 1, int(bottom / dy) + 2):
            y = row * dy
            for col in range(int(left / dx) - 1, int(right / dx) + 2):
                x = col * dx
                fill = sample(x, y)
                if fill:
                    put(cx + scale * (x * rotation_x - y * rotation_y), cy + scale * (x * rotation_y + y * rotation_x), fill)

    def ellipse(cx, cy, rx, ry, scale, angle, fill, *, ring=False):
        stamp(cx, cy, scale, angle, (-rx, -ry, rx, ry),
              lambda x, y: fill if (x / rx) ** 2 + (y / ry) ** 2 <= 1 and (not ring or (x / rx) ** 2 + (y / ry) ** 2 > .48) else None)

    def curve(points, fill="#4f754f", width=1):
        for index in range(280):
            t = index / 279
            weights = ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3)
            x = sum(point[0] * weight for point, weight in zip(points, weights))
            y = sum(point[1] * weight for point, weight in zip(points, weights))
            for offset in range(-width, width + 1):
                put(x + offset * dx, y, fill)

    def leaf(x, y, length, width, angle):
        def sample(a, b):
            if not 0 < a < length:
                return None
            edge = width * sin(pi * a / length) ** .8
            if abs(b) >= edge:
                return None
            if abs(b) < 2.6:
                return "#7e9b63"
            if abs(b) > edge * .8:
                return "#3b633f"
            return "#72945d" if b < 0 else "#577b4a"
        stamp(x, y, 1, angle, (0, -width, length, width), sample)

    # Primary stems and leaves share the same transformed head coordinates.
    heads = arrangement_layout(arrangement)
    for index, head in enumerate(heads):
        points = stem_curve(flower, head, arrangement)
        curve(points, width=1)
        positions = (.38,.60) if arrangement == "single" else (.63,) if arrangement == "gift" else (.45,.65)
        for leaf_index, fraction in enumerate(positions):
            x,y = bezier_point(points, fraction)
            left = (leaf_index == 0) if arrangement == "single" else (head[0] < 403)
            length = (185 if leaf_index == 0 else 155) if arrangement == "single" else 108 + (index%3)*18
            leaf(x,y,length,30 if arrangement == "single" else 24,-2.55 if left else -.62)

    # 3. Individual Bloom Rendering
    def bloom(cx, cy, size, tilt):
        def petal(radius, angle, width, length, fill):
            a = angle + tilt
            ellipse(cx + cos(a) * radius * size, cy + sin(a) * radius * size,
                    width, length, size, a - pi / 2, fill)

        if flower == "rose":
            for count, radius, width, length, tone in ((10, 67, 43, 52, -.32), (8, 49, 37, 44, -.12),
                                                      (6, 29, 29, 34, .1), (4, 10, 21, 25, .3)):
                for index in range(count):
                    a = index * 2 * pi / count + radius / 60
                    petal(radius, a, width, length, _shade(base, tone))
                    petal(radius - 4, a + .055, width * .69, length * .87, _shade(base, min(.6, tone + .19)))
        elif flower == "tulip":
            for ox, oy, angle, tone in ((-43, -14, -.2, -.24), (40, -11, .21, -.12), (0, -31, 0, .09),
                                        (-24, 25, -.22, .04), (27, 25, .24, -.12), (0, 37, -.03, .24)):
                a = tilt + angle
                px, py = cx + ox * size, cy + oy * size
                def sample(x, y, fill=_shade(base, tone)):
                    if -106 < y < 106 and abs(x) < 44 * sin(pi * (y + 106) / 212) ** .72:
                        return fill
                    return None
                stamp(px, py, size, a, (-45, -106, 45, 106), sample)
        elif flower == "lily":
            for index in range(6):
                a = index * 2 * pi / 6
                petal(65, a, 19, 82, _shade(base, -.2 if index % 2 else 0.05))
                petal(58, a + 0.03, 13, 68, _shade(base, 0.25 if index % 2 else 0.4))
            ellipse(cx, cy, 22, 22, size, tilt, "#fff8db")
            for s in range(6):
                sang = s * (2 * pi / 6) + pi / 6 + tilt
                st_len = int(48 * size)
                for st in range(12, st_len, 4):
                    put(cx + cos(sang) * st, cy + sin(sang) * st, "#d2c39a")
                put(cx + cos(sang) * (st_len + 2), cy + sin(sang) * (st_len + 2), "#92400e")
                put(cx + cos(sang) * (st_len + 4), cy + sin(sang) * (st_len + 4), "#78350f")
        elif flower == "peony":
            for count, radius, width, length, tone in (
                (14, 76, 32, 46, -.28),
                (12, 58, 28, 40, -.12),
                (10, 42, 24, 34, .08),
                (8, 26, 20, 26, .22),
                (6, 12, 16, 18, .36),
            ):
                for index in range(count):
                    a = index * 2 * pi / count + (radius * 0.1)
                    petal(radius, a, width, length, _shade(base, tone))
                    petal(radius - 3, a + 0.04, width * 0.72, length * 0.82, _shade(base, min(0.6, tone + 0.18)))
            ellipse(cx, cy, 14, 14, size, tilt, "#fef3c7")
        elif flower == "lavender_bouquet":
            for tier in range(7):
                tier_y = cy - 65 * size + tier * 18 * size
                tier_w = (1 - abs(tier - 3) / 4.5) * 26 * size
                for f in range(6):
                    fa = f * (2 * pi / 6)
                    floret_x = cx + cos(fa) * tier_w
                    floret_y = tier_y + sin(fa) * (tier_w * 0.6)
                    tone = -0.25 if f % 2 else 0.15
                    ellipse(floret_x, floret_y, 7, 9, size, fa, _shade(base, tone))
                put(cx, tier_y, "#748b62")
        elif flower == "cherry_blossom":
            for index in range(5):
                a = index * 2 * pi / 5
                petal(55, a, 32, 48, _shade(base, -0.1 if index % 2 else 0.1))
                petal(50, a + 0.02, 24, 40, _shade(base, 0.35 if index % 2 else 0.5))
            ellipse(cx, cy, 16, 16, size, tilt, "#c9b681")
            for s in range(10):
                sang = s * (2 * pi / 10) + tilt
                for st in range(10, int(30 * size), 3):
                    put(cx + cos(sang) * st, cy + sin(sang) * st, "#d2c39a")
                put(cx + cos(sang) * 32 * size, cy + sin(sang) * 32 * size, "#b98591")
        else:
            count = 14 if flower == "daisy" else 22
            for index in range(count):
                a = index * 2 * pi / count
                petal(72, a, 17 if flower == "daisy" else 14, 63 if flower == "daisy" else 70,
                      _shade(base, -.18 if index % 2 else -.05))
                petal(67, a + .045, 12, 57, _shade(base, .16 if index % 2 else .3))
            radius = 35 if flower == "daisy" else 57
            ellipse(cx, cy, radius, radius * .95, size, tilt, "#e4c974" if flower == "daisy" else "#b79855")
            for index in range(90 if flower == "daisy" else 170):
                r, a = (index / (90 if flower == "daisy" else 170)) ** .5 * radius * .86, index * 2.39996
                put(cx + cos(a) * r * size, cy + sin(a) * r * size,
                    "#d8cda9" if index % 3 else "#7d754c")

    for head in heads:
        # Render the entire bloom in local coordinates, then rotate/scale it once.
        active_transform = head
        if flower == "tulip":
            ellipse(0,135,14,15,1,0,"#4f754f")
        bloom(0,0,1,0)
        active_transform = None

    if arrangement == "gift":
        # A visible round florist box and a separate keepsake card.
        for y in range(682, 919, 5):
            for x in range(230, 576, 5):
                edge = abs(x-403)/173
                tone = "#81786b" if edge > .85 else "#a89c89" if x < 403 else "#b6aa97"
                put(x,y,tone)
        ellipse(403,918,173,15,1,0,"#918573")
        ellipse(403,675,185,27,1,0,"#c3b6a1")
        ellipse(403,673,162,17,1,0,"#7e786a")
        for x in range(225,582,5):
            put(x,693,"#d0c3af")
        def card_sample(x,y):
            if abs(x)>54 or abs(y)>77:
                return None
            if abs(x)>47 or abs(y)>70:
                return "#a99e8f"
            if -31<x<32 and any(abs(y-line)<2 for line in (-15,5,25)):
                return "#9b9387"
            return "#d5cdbf"
        stamp(660,794,1,-.12,(-55,-78,55,78),card_sample)
        ellipse(652,745,11,10,1,0,"#b89ca5")


    bouquet_cells, cells = cells, {}
    if arrangement == "single":
        active_transform = (403,851,.55,0)
        transform_origin = (403,851)

    # 4. Customizable Bottom Wrapping
    def ribbon_bow():
        ellipse(345,849,66,27,1,-.24,tie,ring=True)
        ellipse(466,850,66,27,1,.24,_shade(tie,-.12),ring=True)
        for angle in (1.4,1.99):
            stamp(405,861,1,angle,(0,-13,102,13),
                  lambda x,y: tie if 0<x<104-abs(y) and abs(y)<12 else None)
        ellipse(405,851,15,24,1,-.1,_shade(tie,.18))

    if arrangement == "gift":
        if wrap in {"kraft_paper","parchment"}:
            paper = "#b39a79" if wrap == "kraft_paper" else "#d2cabc"
            for y in range(709,915,5):
                for x in range(239,568,5):
                    tone = _shade(paper,-.18) if x<266 or x>541 else paper
                    put(x,y,tone)
            for y in range(714,913,6):
                put(278,y,_shade(paper,.12))
                put(527,y,_shade(paper,-.12))
        if wrap == "twine_cord":
            for y in (830,842,854):
                for x in range(232,576,4):
                    put(x,y,tie)
            ellipse(403,845,11,10,1,0,_shade(tie,-.2))
            curve(((402,850),(380,875),(395,900),(370,914)),fill=tie,width=0)
        elif wrap == "minimal_tie":
            for y in range(829,858,4):
                for x in range(232,576,4):
                    put(x,y,tie if y>835 else _shade(tie,.15))
        else:
            for y in range(840,858,4):
                for x in range(232,576,4):
                    put(x,y,_shade(tie,-.12))
            ribbon_bow()
    elif wrap == "kraft_paper":

        for y in range(745, 965, 4):
            w = 112 - (y - 745) * 0.34
            for x in range(int(403 - w), int(403 + w + 1), 4):
                rel_x = (x - (403 - w)) / max(1.0, 2 * w)
                colr = "#9a6a3b" if (rel_x < 0.15 or rel_x > 0.85) else "#d4ab7a" if (0.3 < rel_x < 0.7) else "#b88b56"
                put(x, y, colr)
        for lx in range(-120, 121, 4):
            for ly in range(-25, 26, 3):
                if abs(ly) < 22 * (1 - abs(lx / 120.0)):
                    put(403 + lx, 745 + ly, "#e8d5b5" if ly < 0 else "#a87744")
        for ty in range(852, 862, 2):
            for tx in range(355, 452, 3):
                put(tx, ty, _shade(tie, -.2))
        ellipse(403, 857, 16, 12, 1, 0, _shade(tie, -.3))
        for step in range(35):
            put(395 - step * 0.7, 865 + step * 1.8, _shade(tie, -.2))
            put(411 + step * 0.6, 865 + step * 2.0, _shade(tie, -.2))

    elif wrap == "twine_cord":
        for ty in range(830, 895, 3):
            tone = _shade(tie, .12) if (ty // 4) % 2 == 0 else _shade(tie, -.18)
            for tx in range(370, 437, 3):
                put(tx, ty, tone)
        ellipse(403, 862, 18, 14, 1, 0.1, _shade(tie, -.28))
        for step in range(40):
            put(398 - step * 0.8 + sin(step * 0.3) * 4, 870 + step * 1.9, _shade(tie, -.18))
            put(408 + step * 0.7 + cos(step * 0.3) * 3, 870 + step * 2.1, _shade(tie, -.18))

    elif wrap == "parchment":
        for y in range(755, 960, 4):
            w = 105 - (y - 755) * 0.32
            for x in range(int(403 - w), int(403 + w + 1), 4):
                rel_x = (x - (403 - w)) / max(1.0, 2 * w)
                colr = "#e0d4c3" if (rel_x < 0.2 or rel_x > 0.8) else "#d9d2c6"
                put(x, y, colr)
        for x in range(298, 508, 4):
            scallop_y = 755 - abs(sin((x - 298) * 0.08)) * 14
            for sy in range(int(scallop_y), 758, 3):
                put(x, sy, "#f0e6d6")
        for tx in range(331, 477, 3):
            put(tx, 825, tie)
        ellipse(366, 819, 32, 12, 1, -.2, tie, ring=True)
        ellipse(439, 819, 32, 12, 1, .2, _shade(tie, -.12), ring=True)
        ellipse(403, 848, 22, 22, 1, 0, "#b7a174")
        ellipse(403, 848, 15, 15, 1, 0, "#97825b")
        put(403, 848, "#d2c39a")

    elif wrap == "minimal_tie":
        for y in range(846, 866, 2):
            for x in range(372, 435, 3):
                colr = _shade(tie, .2) if y in (846, 864) else _shade(tie, -.12) if abs(x - 403) > 22 else tie
                put(x, y, colr)

    else:
        ribbon_bow()

    active_transform = None
    cells = bouquet_cells if layer == 'bouquet' else cells if layer == 'wrap' else bouquet_cells | cells
    rows = []
    silhouettes = {}
    row_cells = {}
    for (col, row), fill in cells.items():
        row_cells.setdefault(row, {})[col] = fill
    for row, columns in sorted(row_cells.items()):
        runs, start, previous, fill, bits = [], None, None, None, ""
        def append_run():
            # Continuous color beneath the glyphs keeps petals and stems legible
            # at card size. Group paths by color to keep SVG files compact.
            silhouettes.setdefault(fill, []).append(
                f'M{start * dx - .15:g} {row * dy - 6.6:g}h{len(bits) * dx + .3:g}v{dy + .3:g}h{-len(bits) * dx - .3:g}Z')
            ink = _shade(fill, -.26)
            runs.append(f'<tspan x="{start * dx}" fill="{ink}" textLength="{len(bits) * dx}" lengthAdjust="spacingAndGlyphs">{bits}</tspan>')
        for col, cell_fill in sorted(columns.items()):
            bit = "1" if (col * 7 + row * 13) % 5 < 2 else "0"
            if start is not None and previous is not None and (col != previous + 1 or cell_fill != fill):
                append_run()
                start, bits = None, ""
            if start is None:
                start, fill = col, cell_fill
            previous, bits = col, bits + bit
        if start is not None:
            append_run()
        rows.append(f'<text y="{row * dy}">' + "".join(runs) + '</text>')
    viewbox = {"single": "170 45 470 925", "bouquet": "20 45 760 935", "gift": "40 85 720 895"}[arrangement]
    if thumbnail and layer == "wrap" and cells:
        # Fit the complete finishing touch, including tails, inside a padded
        # viewBox instead of clipping a full arrangement with CSS offsets.
        left, right = min(x for x, _ in cells) * dx - .15, (max(x for x, _ in cells) + 1) * dx + .15
        top, bottom = min(y for _, y in cells) * dy - 6.6, max(y for _, y in cells) * dy - 6.3 + dy
        padding = max(12, (right - left) * .08, (bottom - top) * .08)
        viewbox = f"{left-padding:g} {top-padding:g} {right-left+2*padding:g} {bottom-top+2*padding:g}"
    silhouette = ''.join(f'<path fill="{fill}" d="{"".join(paths)}"/>' for fill, paths in silhouettes.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" data-arrangement="{arrangement}" data-primary-stems="{len(heads)}">'
            '<g data-layer="silhouette">' + silhouette + '</g>'
            '<g data-layer="binary-texture" font-family="Courier New,monospace" font-size="7.4" font-weight="700" opacity=".34">'
            + "".join(rows) + '</g></svg>')



def export_assets():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "assets"
    count = 0
    for kind in ARRANGEMENTS:
        for flower in FLOWERS:
            target = root / product_image(flower,kind).lstrip("/")
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(binary_flower_svg(flower,DEFAULT_COLORS[flower],arrangement=kind),encoding="utf-8")
            count += 1
            for color in COLORS:
                target = root / bouquet_image(flower,color,kind).lstrip("/")
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(binary_flower_svg(flower,color,layer="bouquet",arrangement=kind),encoding="utf-8")
                count += 1
        for wrap in WRAPS:
            target = root / wrap_thumbnail_image(wrap, kind).lstrip("/")
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(binary_flower_svg("rose", "rose", wrap, "blue", layer="wrap", arrangement=kind, thumbnail=True),encoding="utf-8")
            count += 1
            for ribbon in RIBBON_COLORS:
                target = root / wrap_image(wrap,ribbon,kind).lstrip("/")
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_text(binary_flower_svg("rose","rose",wrap,ribbon,layer="wrap",arrangement=kind),encoding="utf-8")
                count += 1
    print(f"Generated {count} aligned, category-specific SVG assets.")

if __name__ == "__main__":
    export_assets()
