"""
utils.py — Antigravity
XML config loader, color helpers, and the Parallax Background renderer.
"""

import xml.etree.ElementTree as ET
import random
import pygame


# ─────────────────────────────────────────────────────────────
#  XML Config Loader
# ─────────────────────────────────────────────────────────────

def load_config(path: str = "config.xml") -> dict:
    """
    Parse config.xml with xml.etree.ElementTree and return a flat dict
    of every named attribute, cast to the most appropriate Python type.
    
    Example access:
        cfg = load_config()
        gravity  = cfg["gravity"]        # float
        player_c = cfg["player_primary"] # str  "#00FFCC"
    """
    tree = ET.parse(path)
    root = tree.getroot()

    cfg: dict = {}

    def cast(value: str):
        """Auto-cast numeric strings; leave hex/strings as-is."""
        try:
            if "." in value:
                return float(value)
            return int(value)
        except ValueError:
            return value

    def flatten(element: ET.Element, prefix: str = ""):
        """
        Recursively walk the tree.
        For leaf elements (no children): use tag as key.
        Attributes are prefixed by the element's own tag.
        """
        tag = element.tag.lower()
        key_prefix = f"{prefix}{tag}_" if prefix else f"{tag}_"

        for attr_name, attr_val in element.attrib.items():
            cfg[f"{key_prefix}{attr_name}".lstrip("gameconfig_")] = cast(attr_val)

        for child in element:
            flatten(child, key_prefix.lstrip("gameconfig_"))

    flatten(root)

    # ── Convenience aliases (match original spec names exactly) ──
    phys = root.find("Physics")
    if phys is not None:
        cfg["gravity"]           = cast(phys.get("gravity",           "0.25"))
        cfg["jump_strength"]     = cast(phys.get("jump_strength",     "-5.5"))
        cfg["terminal_velocity"] = cast(phys.get("terminal_velocity", "10"))
        cfg["pipe_speed"]        = cast(phys.get("pipe_speed",        "4.0"))

    diff = root.find("Difficulty")
    if diff is not None:
        cfg["pipe_gap"]       = cast(diff.get("pipe_gap",       "150"))
        cfg["spawn_rate_ms"]  = cast(diff.get("spawn_rate_ms",  "1200"))
        cfg["pipe_width"]     = cast(diff.get("pipe_width",     "65"))
        cfg["gap_y_min"]      = cast(diff.get("gap_y_min",      "140"))
        cfg["gap_y_max"]      = cast(diff.get("gap_y_max",      "430"))

    win = root.find("Window")
    if win is not None:
        cfg["width"]  = cast(win.get("width",  "400"))
        cfg["height"] = cast(win.get("height", "650"))
        cfg["fps"]    = cast(win.get("fps",    "60"))
        cfg["title"]  = win.get("title", "Antigravity")

    colors = root.find("Colors")
    if colors is not None:
        for color_el in colors:
            group = color_el.tag.lower()
            for attr, val in color_el.attrib.items():
                cfg[f"{group}_{attr}"] = val   # e.g. player_primary, ui_text …

    parts = root.find("Particles")
    if parts is not None:
        for attr, val in parts.attrib.items():
            cfg[f"particle_{attr}"] = cast(val)

    return cfg


# ─────────────────────────────────────────────────────────────
#  Color Helpers
# ─────────────────────────────────────────────────────────────

def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    """Convert "#RRGGBB" → (R, G, B). Strips leading '#' if present."""
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def with_alpha(hex_str: str, alpha: int) -> tuple[int, int, int, int]:
    """Return (R, G, B, A) from a hex color string and an alpha 0-255."""
    r, g, b = hex_to_rgb(hex_str)
    return r, g, b, alpha


def lerp_color(a: tuple, b: tuple, t: float) -> tuple[int, int, int]:
    """Linear interpolate between two RGB tuples."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ─────────────────────────────────────────────────────────────
#  Parallax Background
# ─────────────────────────────────────────────────────────────

class StarField:
    """A single parallax layer of randomly placed stars / city dots."""

    def __init__(self, width: int, height: int, count: int,
                 color: tuple, speed_factor: float, base_pipe_speed: float):
        self.width        = width
        self.height       = height
        self.color        = color
        self.speed        = base_pipe_speed * speed_factor   # px / second
        self.stars        = [
            [random.randint(0, width), random.randint(0, height),
             random.randint(1, 3)]     # x, y, radius
            for _ in range(count)
        ]

    def update(self, dt: float, scrolling: bool):
        if not scrolling:
            return
        for s in self.stars:
            s[0] -= self.speed * dt
            if s[0] < -s[2]:
                s[0] = self.width + s[2]
                s[1] = random.randint(0, self.height)

    def draw(self, surface: pygame.Surface):
        for x, y, r in self.stars:
            # Inner bright core + dim halo
            pygame.draw.circle(surface, self.color, (int(x), int(y)), r)
            halo_col = tuple(max(0, c - 100) for c in self.color)
            if r > 1:
                pygame.draw.circle(surface, halo_col, (int(x), int(y)), r + 1)


class CityLayer:
    """A scrolling city-silhouette strip at the bottom of the background."""

    def __init__(self, width: int, height: int, color: tuple,
                 speed_factor: float, base_pipe_speed: float):
        self.width   = width
        self.height  = height
        self.color   = color
        self.speed   = base_pipe_speed * speed_factor
        self.offset  = 0.0
        self.strip_w = width * 2
        self._build()

    def _build(self):
        """Generate two widths of buildings so we can wrap seamlessly."""
        self.surface = pygame.Surface((self.strip_w, self.height), pygame.SRCALPHA)
        self.surface.fill((0, 0, 0, 0))
        x = 0
        while x < self.strip_w:
            bw = random.randint(18, 60)
            bh = random.randint(40, 160)
            by = self.height - bh
            pygame.draw.rect(self.surface, self.color + (255,), (x, by, bw, bh))
            # Windows
            for wy in range(by + 8, by + bh - 8, 14):
                for wx in range(x + 5, x + bw - 5, 12):
                    if random.random() > 0.45:
                        wc = (*[min(255, c + 40) for c in self.color], 180)
                        pygame.draw.rect(self.surface, wc, (wx, wy, 5, 7))
            x += bw + random.randint(2, 10)

    def update(self, dt: float, scrolling: bool):
        if not scrolling:
            return
        self.offset = (self.offset + self.speed * dt) % self.width

    def draw(self, surface: pygame.Surface):
        ox = -int(self.offset)
        surface.blit(self.surface, (ox, 0))
        if ox > -self.width:
            surface.blit(self.surface, (ox + self.width, 0))


class ParallaxBackground:
    """
    Manages two parallax layers (0.5× and 1.0× pipe speed) and
    a gradient sky. Draws everything onto the provided bg_surface.
    """

    def __init__(self, cfg: dict, bg_surface: pygame.Surface):
        self.cfg        = cfg
        self.surface    = bg_surface
        W, H            = cfg["width"], cfg["height"]
        pipe_speed      = cfg["pipe_speed"]   # px/s (positive)

        dark  = hex_to_rgb(cfg["background_dark"])
        light = hex_to_rgb(cfg["background_light"])

        # Sky gradient (pre-rendered once)
        self._sky = pygame.Surface((W, H))
        for y in range(H):
            t   = y / H
            col = lerp_color(dark, light, t)
            pygame.draw.line(self._sky, col, (0, y), (W, y))

        # Two parallax star fields —  spec: 0.5× and 1.0× speed
        from xml.etree.ElementTree import parse
        try:
            layers_cfg = []
            root = parse("config.xml").getroot().find("Parallax")
            if root is not None:
                for el in root:
                    layers_cfg.append({
                        "speed_factor": float(el.get("speed_factor", "0.5")),
                        "star_color":        el.get("star_color", "#4466aa"),
                        "star_count":   int(el.get("star_count", "60")),
                    })
        except Exception:
            layers_cfg = [
                {"speed_factor": 0.5, "star_color": "#4466aa", "star_count": 60},
                {"speed_factor": 1.0, "star_color": "#6688cc", "star_count": 30},
            ]

        self.star_layers = [
            StarField(W, H,
                      lc["star_count"],
                      hex_to_rgb(lc["star_color"]),
                      lc["speed_factor"],
                      pipe_speed)
            for lc in layers_cfg
        ]

        # City silhouette layers driven by the same speed factors
        city_dark  = tuple(max(0, c - 12) for c in dark)
        city_light = tuple(max(0, c - 5)  for c in dark)
        self.city_layers = [
            CityLayer(W, H, city_dark,  0.4, pipe_speed),
            CityLayer(W, H, city_light, 0.75, pipe_speed),
        ]

    def update(self, dt: float, scrolling: bool):
        for sl in self.star_layers:
            sl.update(dt, scrolling)
        for cl in self.city_layers:
            cl.update(dt, scrolling)

    def draw(self):
        self.surface.blit(self._sky, (0, 0))
        for sl in self.star_layers:
            sl.draw(self.surface)
        for cl in self.city_layers:
            cl.draw(self.surface)
