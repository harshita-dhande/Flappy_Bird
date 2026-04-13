"""
utils.py — Antigravity
XML config loader, color helpers, and the Parallax Background renderer.
"""

from __future__ import annotations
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
#  Computer Graphics Algorithms
# ─────────────────────────────────────────────────────────────

def custom_hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    """
    Convert HSV color model to RGB.
    h: 0.0 - 1.0, s: 0.0 - 1.0, v: 0.0 - 1.0
    """
    if s == 0.0: return (int(v*255), int(v*255), int(v*255))
    i = int(h * 6.0)
    f = (h * 6.0) - i
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    i %= 6
    if i == 0: r, g, b = v, t, p
    elif i == 1: r, g, b = q, v, p
    elif i == 2: r, g, b = p, v, t
    elif i == 3: r, g, b = p, q, v
    elif i == 4: r, g, b = t, p, v
    else: r, g, b = v, p, q
    return (int(r * 255), int(g * 255), int(b * 255))


def draw_line_dda(surface: pygame.Surface, p1: tuple, p2: tuple, color: tuple):
    """Rasterize a line using the DDA (Digital Differential Analyzer) algorithm."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    steps = int(max(abs(dx), abs(dy)))
    if steps == 0:
        surface.set_at((int(x1), int(y1)), color)
        return
    x_inc = dx / steps
    y_inc = dy / steps
    x, y = float(x1), float(y1)
    for _ in range(steps + 1):
        surface.set_at((int(x), int(y)), color)
        x += x_inc
        y += y_inc


def draw_line_bresenham(surface: pygame.Surface, p1: tuple, p2: tuple, color: tuple):
    """Rasterize a line using Bresenham's Line Algorithm."""
    x1, y1 = int(p1[0]), int(p1[1])
    x2, y2 = int(p2[0]), int(p2[1])
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    sx = 1 if x1 < x2 else -1
    sy = 1 if y1 < y2 else -1
    err = dx - dy
    while True:
        surface.set_at((x1, y1), color)
        if x1 == x2 and y1 == y2: break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x1 += sx
        if e2 < dx:
            err += dx
            y1 += sy


def draw_circle_midpoint(surface: pygame.Surface, cx: int, cy: int, r: int, color: tuple):
    """Rasterize a circle using the Midpoint Circle Drawing Algorithm."""
    if r < 0: return
    x, y = 0, r
    p = 1 - r

    def _draw_octants(cx, cy, x, y, color):
        pts = [(cx+x, cy+y), (cx-x, cy+y), (cx+x, cy-y), (cx-x, cy-y),
               (cx+y, cy+x), (cx-y, cy+x), (cx+y, cy-x), (cx-y, cy-x)]
        for px, py in pts:
            surface.set_at((int(px), int(py)), color)

    _draw_octants(cx, cy, x, y, color)
    while x < y:
        x += 1
        if p < 0:
            p += 2 * x + 1
        else:
            y -= 1
            p += 2 * (x - y) + 1
        _draw_octants(cx, cy, x, y, color)


def clip_line_liang_barsky(p1: tuple, p2: tuple, edge_rect: pygame.Rect) -> tuple | None:
    """Apply Liang-Barsky Line Clipping against a rectangular Viewport."""
    x1, y1 = p1
    x2, y2 = p2
    xmin, ymin, xmax, ymax = edge_rect.left, edge_rect.top, edge_rect.right, edge_rect.bottom
    dx, dy = x2 - x1, y2 - y1
    p = [-dx, dx, -dy, dy]
    q = [x1 - xmin, xmax - x1, y1 - ymin, ymax - y1]
    u1, u2 = 0.0, 1.0

    for i in range(4):
        if p[i] == 0:
            if q[i] < 0: return None
        else:
            r = q[i] / p[i]
            if p[i] < 0:
                u1 = max(u1, r)
            else:
                u2 = min(u2, r)

    if u1 > u2: return None
    nx1, ny1 = x1 + u1 * dx, y1 + u1 * dy
    nx2, ny2 = x1 + u2 * dx, y1 + u2 * dy
    return (nx1, ny1), (nx2, ny2)


def clip_poly_sutherland_hodgeman(subject_poly: list, clip_rect: pygame.Rect) -> list:
    """Trims a polygon against screen edges using Sutherland-Hodgeman."""
    def clip(poly, edge_idx, value, inward):
        new_poly = []
        if not poly: return []
        for i in range(len(poly)):
            p1 = poly[i]
            p2 = poly[(i + 1) % len(poly)]
            
            def is_inside(p):
                if edge_idx == 0: return p[0] >= value if inward else p[0] <= value # left/right
                return p[1] >= value if inward else p[1] <= value # top/bottom

            def intersect(cp1, cp2):
                if edge_idx == 0: # x-edge
                    iy = cp1[1] + (cp2[1] - cp1[1]) * (value - cp1[0]) / (cp2[0] - cp1[0])
                    return (value, iy)
                else: # y-edge
                    ix = cp1[0] + (cp2[0] - cp1[0]) * (value - cp1[1]) / (cp2[1] - cp1[1])
                    return (ix, value)

            inside1 = is_inside(p1)
            inside2 = is_inside(p2)

            if inside1 and inside2: new_poly.append(p2)
            elif inside1 and not inside2: new_poly.append(intersect(p1, p2))
            elif not inside1 and inside2:
                new_poly.append(intersect(p1, p2))
                new_poly.append(p2)
        return new_poly

    res = subject_poly
    res = clip(res, 0, clip_rect.left, True)
    res = clip(res, 0, clip_rect.right, False)
    res = clip(res, 1, clip_rect.top, True)
    res = clip(res, 1, clip_rect.bottom, False)
    return res


def fill_poly_scanline(surface: pygame.Surface, vertices: list, color: tuple):
    """Fill the inner regions of a polygon using Scan-line Polygon Fill."""
    if len(vertices) < 3: return
    # Find bounding box
    ymin = int(min(v[1] for v in vertices))
    ymax = int(max(v[1] for v in vertices))
    
    for y in range(ymin, ymax + 1):
        intersections = []
        for i in range(len(vertices)):
            p1 = vertices[i]
            p2 = vertices[(i + 1) % len(vertices)]
            if (p1[1] <= y < p2[1]) or (p2[1] <= y < p1[1]):
                ix = p1[0] + (p2[0] - p1[0]) * (y - p1[1]) / (p2[1] - p1[1])
                intersections.append(ix)
        intersections.sort()
        for i in range(0, len(intersections), 2):
            if i + 1 < len(intersections):
                x_start = int(intersections[i])
                x_end = int(intersections[i+1])
                for x in range(x_start, x_end + 1):
                    surface.set_at((x, y), color)


def apply_matrix_2d(vertices: list, matrix: list) -> list:
    """Apply a 2D Homogeneous Transformation Matrix to a set of vertices."""
    # matrix is 3x3: [[a,b,c],[d,e,f],[g,h,i]] (homogeneous)
    new_v = []
    for x, y in vertices:
        nx = x * matrix[0][0] + y * matrix[0][1] + matrix[0][2]
        ny = x * matrix[1][0] + y * matrix[1][1] + matrix[1][2]
        new_v.append((nx, ny))
    return new_v


def get_rotation_matrix(angle_rad: float, cx: float = 0, cy: float = 0) -> list:
    """Build a 2D rotation matrix around a pivot point (cx, cy)."""
    import math
    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)
    # T(-cx,-cy) * R(a) * T(cx,cy)
    a11, a12, a13 = cos_a, -sin_a, cx - cx * cos_a + cy * sin_a
    a21, a22, a23 = sin_a,  cos_a, cy - cx * sin_a - cy * cos_a
    return [[a11, a12, a13], [a21, a22, a23], [0, 0, 1]]


def project_perspective(x, y, z, focal_length, center_x, center_y):
    """Simple 3D Perspective Projection."""
    if z <= 0: return None
    scale = focal_length / z
    px = x * scale + center_x
    py = y * scale + center_y
    return px, py, scale


def cubic_spline_interpolate(p0, p1, p2, p3, t):
    """
    Cubic Hermite Spline interpolation for smooth motion.
    Ensures C1 continuity at join points.
    """
    # 0.5 * [(2*p1) + (-p0 + p2)*t + (2*p0 - 5*p1 + 4*p2 - p3)*t^2 + (-p0 + 3*p1 - 3*p2 + p3)*t^3]
    t2 = t * t
    t3 = t2 * t
    v0 = (p2 - p0) * 0.5
    v1 = (p3 - p1) * 0.5
    # Hermite basis
    h00 = 2*t3 - 3*t2 + 1
    h10 = t3 - 2*t2 + t
    h01 = -2*t3 + 3*t2
    h11 = t3 - t2
    return h00*p1 + h10*v0 + h01*p2 + h11*v1


# ─────────────────────────────────────────────────────────────
#  Parallax Background
# ─────────────────────────────────────────────────────────────

class StarField:
    """
    A single parallax layer of stars using 3D Perspective Projection.
    Assigns a Z-depth to each star for realistic depth simulation.
    """

    def __init__(self, width: int, height: int, count: int,
                 color: tuple, speed_factor: float, base_pipe_speed: float):
        self.width        = width
        self.height       = height
        self.color        = color
        self.speed        = base_pipe_speed * speed_factor   # px / second
        self.focal_length = 300
        self.stars        = []
        for _ in range(count):
            # Coordinates in 3D space: x, y, z
            # We center them around 0 for projection
            z = random.uniform(200, 1500)
            x = random.uniform(-width, width)
            y = random.uniform(-height, height)
            self.stars.append([x, y, z])

    def update(self, dt: float, scrolling: bool):
        if not scrolling:
            return
        # Multiply speed by a scale factor to make it feel natural in 3D
        move_speed = self.speed * 15.0
        for s in self.stars:
            # Move along X in 3D space
            s[0] -= move_speed * dt
            # If star goes too far left, wrap it back
            # We use a large boundary to account for perspective scaling
            if s[0] < -self.width * 4:
                s[0] = self.width * 4
                s[1] = random.uniform(-self.height, self.height)

    def draw(self, surface: pygame.Surface):
        cx, cy = self.width // 2, self.height // 2
        for x, y, z in self.stars:
            proj = project_perspective(x, y, z, self.focal_length, cx, cy)
            if proj:
                px, py, scale = proj
                # Clip against window coordinates (Point Clipping)
                if 0 <= px < self.width and 0 <= py < self.height:
                    # Scale brightness/size by depth
                    r = max(1, int(3 * scale))
                    brightness = min(255, int(255 * scale * 2))
                    col = tuple(int(c * (brightness/255)) for c in self.color)
                    
                    # Manual pixel drawing for the star "core"
                    if r == 1:
                        surface.set_at((int(px), int(py)), col)
                    else:
                        draw_circle_midpoint(surface, int(px), int(py), r, col)


class CityLayer:
    """
    A scrolling city-silhouette strip using Sutherland-Hodgeman clipping
    and Scan-line polygon filling.
    """

    def __init__(self, width: int, height: int, color: tuple,
                 speed_factor: float, base_pipe_speed: float):
        self.width   = width
        self.height  = height
        self.color   = color
        self.speed   = base_pipe_speed * speed_factor
        self.offset  = 0.0
        self.buildings = []
        self._generate_buildings()

    def _generate_buildings(self):
        """Define buildings as a series of polygon vertices (un-clipped)."""
        x = 0
        while x < self.width * 2:
            bw = random.randint(30, 80)
            bh = random.randint(50, 200)
            # A rectangular building is a 4-vertex polygon
            poly = [
                (x, self.height),        # Bottom left
                (x, self.height - bh),   # Top left
                (x + bw, self.height - bh), # Top right
                (x + bw, self.height)    # Bottom right
            ]
            self.buildings.append({
                "poly": poly,
                "windows": self._gen_windows(x, self.height - bh, bw, bh)
            })
            x += bw + random.randint(5, 15)

    def _gen_windows(self, bx, by, bw, bh):
        windows = []
        for wy in range(int(by) + 10, self.height - 10, 20):
            for wx in range(int(bx) + 8, int(bx) + bw - 8, 15):
                if random.random() > 0.5:
                    windows.append((wx, wy))
        return windows

    def update(self, dt: float, scrolling: bool):
        if not scrolling:
            return
        self.offset = (self.offset + self.speed * dt)
        if self.offset >= self.width:
            self.offset -= self.width

    def draw(self, surface: pygame.Surface):
        clip_rect = pygame.Rect(0, 0, self.width, self.height)
        ox = -int(self.offset)
        
        # Render buildings in two passes to handle wrap-around
        for shift in [0, self.width]:
            for b in self.buildings:
                # Apply translation to polygon vertices
                shifted_poly = [(v[0] + ox + shift, v[1]) for v in b["poly"]]
                
                # Check if even partially visible before complex clipping
                pxs = [v[0] for v in shifted_poly]
                if min(pxs) > self.width or max(pxs) < 0:
                    continue

                # 1. Sutherland-Hodgeman Polygon Clipping
                clipped = clip_poly_sutherland_hodgeman(shifted_poly, clip_rect)
                
                # 2. Scan-line Polygon Fill
                if len(clipped) >= 3:
                    fill_poly_scanline(surface, clipped, self.color)
                    
                    # 3. Draw windows (Point Clipping)
                    w_col = tuple(min(255, c + 50) for c in self.color)
                    for wx, wy in b["windows"]:
                        nwx, nwy = wx + ox + shift, wy
                        if clip_rect.collidepoint(nwx, nwy):
                            # Draw a small 2x3 window manually
                            for dx in range(3):
                                for dy in range(4):
                                    if 0 <= nwx+dx < self.width:
                                        surface.set_at((int(nwx+dx), int(nwy+dy)), w_col)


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
