"""Independent, code-drawn flower art palette."""

FLOWERS = {'daisy': {'name': 'Daisy', 'meaning': 'New beginnings', 'description': 'A small reminder that you can always begin again.'}, 'rose': {'name': 'Rose', 'meaning': 'Love and tenderness', 'description': 'For the softer parts of life, and the love you keep close.'}, 'tulip': {'name': 'Tulip', 'meaning': 'Hope and renewal', 'description': 'For the days that open slowly into something beautiful.'}, 'sunflower': {'name': 'Sunflower', 'meaning': 'Joy and warmth', 'description': 'A little sunshine to return to, whenever you need it.'}, 'lily': {'name': 'Lily', 'meaning': 'Purity and devotion', 'description': 'Graceful trumpets of light for heartfelt promises.'}, 'peony': {'name': 'Peony', 'meaning': 'Grace and abundance', 'description': 'Lush, ruffled blossoms celebrating deep joy.'}, 'lavender_bouquet': {'name': 'Lavender', 'meaning': 'Peace and calm', 'description': 'Fragrant sprigs of quiet light to soothe the soul.'}, 'cherry_blossom': {'name': 'Cherry Blossom', 'meaning': 'Renewal and grace', 'description': 'Delicate petals carrying the fleeting beauty of spring.'}}

WRAPS = {'silk_bow': {'name': 'Silk Bow', 'description': 'Classic flowing satin ribbon with dual loops and cascading tails.'}, 'kraft_paper': {'name': 'Florist Kraft Wrap', 'description': 'Rustic artisan brown paper cone with folded diagonal lapels.'}, 'twine_cord': {'name': 'Rustic Twine', 'description': 'Natural jute twine cord wound closely around the stems.'}, 'parchment': {'name': 'Parchment Wrapper', 'description': 'Translucent scalloped parchment paper with a golden wax seal.'}, 'minimal_tie': {'name': 'Minimal Band', 'description': 'Clean, modern single metallic band.'}}

# Restrained botanical colors; these keys are also validated before persistence.
COLORS = {
    "rose": {"name": "Dusty rose", "hex": "#b85f80"},
    "lavender": {"name": "Soft lavender", "hex": "#8b6aae"},
    "sky": {"name": "Powder blue", "hex": "#5a8bb2"},
    "butter": {"name": "Warm butter", "hex": "#b89238"},
    "ivory": {"name": "Ivory", "hex": "#b6a58a"},
    "coral": {"name": "Clay peach", "hex": "#be775b"},
}
RIBBON_COLORS = {
    "blue": {"name": "Dusty blue", "hex": "#5c82a5"},
    "blush": {"name": "Blush", "hex": "#ae6f83"},
    "ivory": {"name": "Ivory", "hex": "#c2b293"},
    "sage": {"name": "Sage", "hex": "#748b62"},
    "mauve": {"name": "Mauve", "hex": "#946e98"},
    "sand": {"name": "Linen", "hex": "#a68a5e"},
}
DEFAULT_COLORS = {"daisy":"ivory","rose":"rose","tulip":"lavender","sunflower":"butter",
                  "lily":"ivory","peony":"coral","lavender_bouquet":"lavender","cherry_blossom":"rose"}

def bouquet_image(flower: str, color: str, kind: str = "bouquet") -> str:
    flower = flower if isinstance(flower,str) and flower in FLOWERS else "rose"
    color = color if isinstance(color,str) and color in COLORS else DEFAULT_COLORS[flower]
    folder = {"single":"singles", "gift":"gifts"}.get(kind, "bouquets")
    return "/flowers/" + folder + "/" + flower + "-" + color + ".svg"

def wrap_image(style: str, color: str, kind: str = "bouquet") -> str:
    style = style if isinstance(style,str) and style in WRAPS else "silk_bow"
    color = color if isinstance(color,str) and color in RIBBON_COLORS else "blue"
    prefix = kind + "-" if kind in {"single", "gift"} else ""
    return "/flowers/wraps/" + prefix + style + "-" + color + ".svg"


def wrap_thumbnail_image(style: str, kind: str = "bouquet") -> str:
    style = style if style in WRAPS else "silk_bow"
    kind = kind if kind in ARRANGEMENTS else "bouquet"
    return f"/flowers/wrap-thumbnails/{kind}-{style}.svg"

def arrangement_label(petal: str, wrap: str, ribbon: str) -> str:
    if not petal or not wrap or not ribbon:
        return ""
    return COLORS[petal]["name"] + " / " + WRAPS[wrap]["name"] + " / " + RIBBON_COLORS[ribbon]["name"] + " tie"

ARRANGEMENTS = {
    "single": {"name": "Single stem", "contents": "1 flower stem", "stems": 1},
    "bouquet": {"name": "Bouquet", "contents": "7 flower stems", "stems": 7},
    "gift": {"name": "Gift set", "contents": "5 flower stems, gift box & keepsake card", "stems": 5},
}

def arrangement_kind(category: str) -> str:
    value = " ".join(category.strip().casefold().split()) if isinstance(category, str) else ""
    if value in {"single stem", "single stems"}:
        return "single"
    if value in {"gift set", "gift sets"}:
        return "gift"
    return "bouquet"

def product_image(flower: str, kind: str = "bouquet") -> str:
    flower = flower if isinstance(flower, str) and flower in FLOWERS else "rose"
    folder = {"single":"singles/", "gift":"gifts/"}.get(kind, "")
    return "/flowers/" + folder + flower + ".svg"
