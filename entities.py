"""
entities.py — Antigravity
Player, PipeManager, Particle, and ParticleSystem classes.
All movement is frame-rate independent via dt (seconds).
"""

import math
import random
import pygame
from utils import hex_to_rgb, with_alpha


# ─────────────────────────────────────────────────────────────
#  Player
# ─────────────────────────────────────────────────────────────

class Player:
    """
    The player-controlled bird.

    Uses pygame.math.Vector2 for position and velocity.
    Rotation is derived live from velocity.y each frame.
    Pixel-perfect collision mask is updated every frame.
    """

    # Wing flap cycle constants
    _WING_FRAMES = [0, 1, 2, 1]   # indices into _wing_offsets
    _WING_SPEED  = 10              # animation frames per second

    def __init__(self, cfg: dict):
        self.cfg    = cfg
        W, H        = cfg["width"], cfg["height"]

        # ── Vectors ──────────────────────────────────────
        self.pos = pygame.math.Vector2(W * 0.22, H * 0.45)
        self.vel = pygame.math.Vector2(0, 0)

        # ── Visual ───────────────────────────────────────
        self.primary_color = hex_to_rgb(cfg["player_primary"])
        self.glow_color    = hex_to_rgb(cfg["player_glow"])
        self.size          = 18           # radius of body ellipse semi-major
        self.angle         = 0.0          # current rendered tilt (degrees)

        # ── Pre-build the base sprite surface ─────────────
        self._sprite_size = 44            # tight bounding box
        self._base_surf   = self._build_sprite()

        # ── Wing animation ────────────────────────────────
        self._wing_timer = 0.0
        self._wing_idx   = 0
        self._wing_offsets = [6, 2, -4, 2]  # y-offset of lower wing tip

        # ── State ─────────────────────────────────────────
        self.alive    = True
        self.rect     = self._base_surf.get_rect()
        self.mask     = pygame.mask.from_surface(self._base_surf)
        self._rendered: pygame.Surface | None = None
        self._rendered_rect: pygame.Rect | None = None

    # ── Sprite builder ────────────────────────────────────────

    def _build_sprite(self) -> pygame.Surface:
        """Draw the bird onto a transparent surface (un-rotated)."""
        sz   = self._sprite_size
        surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
        cx, cy = sz // 2, sz // 2

        pc  = self.primary_color
        gc  = self.glow_color
        drk = tuple(max(0, c - 60) for c in pc)
        mid = cx, cy

        # Outer glow (soft circle)
        for radius in range(sz // 2, sz // 2 - 7, -1):
            alpha = max(0, int(80 * (1 - radius / (sz // 2))))
            glow_surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(glow_surf, (*gc, alpha), mid, radius)
            surf.blit(glow_surf, (0, 0))

        # Body — two overlapping ellipses make the teardrop
        pygame.draw.ellipse(surf, drk,  (cx - 16, cy - 10, 32, 21))
        pygame.draw.ellipse(surf, pc,   (cx - 14, cy - 9,  28, 18))

        # Wing (will be redrawn each frame via rotate, but set baseline here)
        pygame.draw.ellipse(surf, drk, (cx - 8, cy + 2, 18, 8))
        pygame.draw.ellipse(surf, (*pc, 200), (cx - 6, cy + 1, 15, 6))

        # Eye white + iris
        pygame.draw.circle(surf, (255, 255, 255), (cx + 8, cy - 3), 5)
        pygame.draw.circle(surf, (20, 20, 40),    (cx + 9, cy - 3), 3)
        pygame.draw.circle(surf, (255, 255, 255), (cx + 10, cy - 4), 1)

        # Beak
        beak_pts = [(cx + 14, cy - 1), (cx + 20, cy + 1), (cx + 14, cy + 4)]
        pygame.draw.polygon(surf, (245, 166, 35), beak_pts)

        return surf

    # ── Public API ────────────────────────────────────────────

    def jump(self):
        if self.alive:
            # jump_strength is a per-frame value (e.g. -5.5 px/frame).
            # Since update() uses vel.y * dt (seconds), we scale by 60
            # to convert to px/s — matching the gravity/terminal_velocity units.
            self.vel.y = self.cfg["jump_strength"] * 60

    def update(self, dt: float):
        if not self.alive:
            return

        # Physics — consistent SI-style units:
        #   config values are "per-frame at 60 fps", so to convert:
        #     acceleration (px/s²) = config * 60²  (velocity changes per second)
        #     velocity cap (px/s)  = config * 60   (position changes per second)
        #   jump_strength is also scaled ×60 in jump() above.
        #
        #   Result at 60 fps (dt=1/60):
        #     vel change per frame = 900 * (1/60) = 15 then /60 in pos = 0.25 px ✓
        #     jump peak in 22 frames (330 / (900/60)) = 22 frames             ✓
        g   = self.cfg["gravity"] * 3600        # px / s²  (0.25 * 3600 = 900)
        tv  = self.cfg["terminal_velocity"] * 60  # px / s  (10 * 60   = 600)

        self.vel.y += g * dt
        self.vel.y  = min(self.vel.y, tv)        # clamp to terminal velocity
        self.pos.y += self.vel.y * dt

        # Wing animation
        self._wing_timer += dt
        if self._wing_timer >= 1 / self._WING_SPEED:
            self._wing_timer = 0
            self._wing_idx   = (self._wing_idx + 1) % len(self._WING_FRAMES)

        # Recompute mask on rotated surface
        self._render()

    def rotate(self) -> float:
        """
        Map vertical velocity → tilt angle.
        Rising  (vy < 0) : tilt nose up slightly  (up to −25°)
        Falling (vy > 0) : tilt nose down sharply (up to +75°)
        """
        tv60 = self.cfg["terminal_velocity"] * 60
        if self.vel.y < 0:
            t = abs(self.vel.y) / tv60
            return -25 * t
        else:
            t = self.vel.y / tv60
            return 75 * t

    def draw(self, surface: pygame.Surface):
        if self._rendered and self._rendered_rect:
            surface.blit(self._rendered, self._rendered_rect)

    def get_mask(self) -> pygame.mask.Mask:
        return self.mask

    @property
    def center(self) -> tuple[int, int]:
        return int(self.pos.x), int(self.pos.y)

    # ── Internal ──────────────────────────────────────────────

    def _render(self):
        """Build the rotated sprite surface and update the mask."""
        # Rebuild with animated wing each frame
        surf = self._base_surf.copy()
        sz   = self._sprite_size
        cx, cy = sz // 2, sz // 2
        # redraw wing with flap offset
        wing_dy = self._wing_offsets[self._WING_FRAMES[self._wing_idx]]
        pygame.draw.ellipse(surf, tuple(max(0, c - 60) for c in self.primary_color),
                            (cx - 8, cy + wing_dy, 18, 8))
        pygame.draw.ellipse(surf, (*self.primary_color, 200),
                            (cx - 6, cy + wing_dy - 1, 15, 6))

        self.angle     = self.rotate()
        rotated        = pygame.transform.rotate(surf, -self.angle)
        self._rendered = rotated
        self._rendered_rect = rotated.get_rect(center=self.center)
        # Update pixel-perfect mask from the rotated surface
        self.mask = pygame.mask.from_surface(rotated)
        # Sync rect centre for collision queries
        self.rect = self._rendered_rect


# ─────────────────────────────────────────────────────────────
#  Pipe Manager
# ─────────────────────────────────────────────────────────────

class PipeManager:
    """
    Manages a list of pipe pairs.

    Each pipe pair is stored as a dict:
        {x, gap_y, passed, top_surf, bot_surf,
         top_rect, bot_rect, top_mask, bot_mask}

    Spawns a new pair every spawn_rate_ms milliseconds.
    Removes pairs that scroll off the left edge.
    """

    def __init__(self, cfg: dict):
        self.cfg          = cfg
        self.W            = cfg["width"]
        self.H            = cfg["height"]
        self.pipe_speed   = cfg["pipe_speed"] * 60     # px / s
        self.gap          = cfg["pipe_gap"]
        self.pipe_w       = cfg["pipe_width"]
        self.spawn_ms     = cfg["spawn_rate_ms"]
        self.gap_y_min    = cfg["gap_y_min"]
        self.gap_y_max    = cfg["gap_y_max"]

        self.obs_color  = hex_to_rgb(cfg["obstacle_primary"])
        self.edge_color = hex_to_rgb(cfg.get("obstacle_edge", cfg["obstacle_primary"]))

        self.pipes: list[dict] = []
        self._timer = 0.0   # milliseconds since last spawn

    # ── Pipe surface builder ──────────────────────────────────

    def _build_pipe_surf(self, height: int, is_top: bool) -> pygame.Surface:
        """
        Render one pipe segment (top or bottom) onto a Surface.

        Features:
          - Gradient body (lighter centre, darker edges)
          - Contrasting cap at the open end
          - Neon glow silhouette
        """
        w   = self.pipe_w
        oc  = self.obs_color
        ec  = self.edge_color
        cap = 22                 # cap height in px

        surf = pygame.Surface((w, height), pygame.SRCALPHA)

        # Glow halo (drawn first so body covers centre)
        for dx in range(-5, 6, 2):
            pygame.draw.rect(surf, (*oc, 18),
                             (dx + 2, 0, w - 4, height))

        # Gradient body — 4 vertical strips
        strip_w = w // 4
        shades = [
            tuple(max(0, c - 40) for c in oc),
            oc,
            tuple(min(255, c + 30) for c in oc),
            tuple(max(0, c - 20) for c in oc),
        ]
        for i, shade in enumerate(shades):
            pygame.draw.rect(surf, shade, (i * strip_w, 0, strip_w, height))

        # Cap (open end) ─ extends 5px wider on each side
        cap_y = (height - cap) if is_top else 0
        pygame.draw.rect(surf, ec, (-5, cap_y, w + 10, cap))
        # Cap highlight
        hi = tuple(min(255, c + 60) for c in ec)
        cap_line_y = cap_y if is_top else cap_y + cap - 3
        pygame.draw.line(surf, hi, (-5, cap_line_y), (w + 5, cap_line_y), 2)

        # Side edge lines
        pygame.draw.line(surf, hi, (2, 0), (2, height), 1)
        pygame.draw.line(surf, hi, (w - 3, 0), (w - 3, height), 1)

        return surf

    # ── Spawn ─────────────────────────────────────────────────

    def _spawn(self):
        gap_y   = random.randint(int(self.gap_y_min), int(self.gap_y_max))
        top_h   = gap_y - self.gap // 2
        bot_y   = gap_y + self.gap // 2
        bot_h   = self.H - bot_y

        top_surf = self._build_pipe_surf(max(1, top_h), is_top=True)
        bot_surf = self._build_pipe_surf(max(1, bot_h), is_top=False)

        x = self.W + 20
        top_rect = pygame.Rect(x, 0,     self.pipe_w, top_h)
        bot_rect = pygame.Rect(x, bot_y, self.pipe_w, bot_h)

        self.pipes.append({
            "x"       : float(x),
            "gap_y"   : gap_y,
            "passed"  : False,
            "top_surf": top_surf,
            "bot_surf": bot_surf,
            "top_rect": top_rect,
            "bot_rect": bot_rect,
            "top_mask": pygame.mask.from_surface(top_surf),
            "bot_mask": pygame.mask.from_surface(bot_surf),
        })

    # ── Update ────────────────────────────────────────────────

    def update(self, dt: float) -> int:
        """
        Move pipes, spawn new ones, prune off-screen ones.
        Returns the number of pipes newly passed by the player this frame
        (caller checks player_x to determine passed status).
        """
        # Spawn timer
        self._timer += dt * 1000   # convert to ms
        if self._timer >= self.spawn_ms:
            self._spawn()
            self._timer = 0.0

        # Scroll
        for p in self.pipes:
            p["x"] -= self.pipe_speed * dt
            p["top_rect"].x = int(p["x"])
            p["bot_rect"].x = int(p["x"])

        # Cull off-screen
        self.pipes = [p for p in self.pipes if p["x"] + self.pipe_w > -20]

        return 0  # score counting handled by check_passed()

    def check_passed(self, player_x: float) -> int:
        """Return number of pipe pairs the player passed this frame."""
        count = 0
        for p in self.pipes:
            if not p["passed"] and p["x"] + self.pipe_w < player_x:
                p["passed"] = True
                count += 1
        return count

    # ── Collision ─────────────────────────────────────────────

    def check_collision(self, player_mask: pygame.mask.Mask,
                        player_rect: pygame.Rect) -> bool:
        """
        Pixel-perfect collision using pygame.mask.overlap().
        Tests the player mask against every visible pipe's mask.
        """
        for p in self.pipes:
            # Quick AABB pre-check (fast reject)
            if not player_rect.colliderect(p["top_rect"]) and \
               not player_rect.colliderect(p["bot_rect"]):
                continue

            # Top pipe
            offset = (player_rect.x - p["top_rect"].x,
                      player_rect.y - p["top_rect"].y)
            if p["top_mask"].overlap(player_mask, offset):
                return True

            # Bottom pipe
            offset = (player_rect.x - p["bot_rect"].x,
                      player_rect.y - p["bot_rect"].y)
            if p["bot_mask"].overlap(player_mask, offset):
                return True

        return False

    # ── Draw ──────────────────────────────────────────────────

    def draw(self, surface: pygame.Surface):
        for p in self.pipes:
            surface.blit(p["top_surf"], p["top_rect"])
            surface.blit(p["bot_surf"], p["bot_rect"])

    def reset(self):
        self.pipes   = []
        self._timer  = 0.0


# ─────────────────────────────────────────────────────────────
#  Particle  &  ParticleSystem
# ─────────────────────────────────────────────────────────────

class Particle:
    """
    A single particle with position, velocity, lifetime, and alpha.
    Used for the Antigravity trail and death-burst effects.
    """

    def __init__(self, pos: pygame.math.Vector2, vel: pygame.math.Vector2,
                 color: tuple, lifetime: float, radius: float = 4.0):
        self.pos      = pygame.math.Vector2(pos)
        self.vel      = pygame.math.Vector2(vel)
        self.color    = color          # (R, G, B)
        self.lifetime = lifetime       # seconds remaining
        self.max_life = lifetime
        self.radius   = radius
        self.alpha    = 255            # current alpha (0-255)
        self.alive    = True

    def update(self, dt: float):
        self.pos     += self.vel * dt
        self.vel     *= 0.92           # drag
        self.lifetime -= dt
        if self.lifetime <= 0:
            self.alive = False
            return
        # Alpha fades linearly with remaining lifetime
        self.alpha = int(255 * (self.lifetime / self.max_life))

    def draw(self, surface: pygame.Surface):
        if not self.alive:
            return
        r = int(self.radius * (self.lifetime / self.max_life))
        if r < 1:
            return
        # Draw onto a temp surface with per-pixel alpha
        tmp = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
        pygame.draw.circle(tmp, (*self.color, self.alpha),
                           (r + 1, r + 1), r)
        surface.blit(tmp, (int(self.pos.x) - r - 1, int(self.pos.y) - r - 1))


class ParticleSystem:
    """
    Manages a pool of Particle objects.

    emit_trail() — small, directional burst behind the bird
    emit_burst() — large explosion on death
    """

    def __init__(self, cfg: dict):
        self.cfg        = cfg
        self.particles: list[Particle] = []
        self.trail_col  = hex_to_rgb(cfg.get("player_trail", cfg["player_primary"]))
        self.burst_col  = hex_to_rgb(cfg["player_primary"])

    def emit_trail(self, pos: tuple, velocity: pygame.math.Vector2):
        count    = int(self.cfg.get("particle_trail_count", 2))
        lifetime = float(self.cfg.get("particle_trail_lifetime", 0.45))
        speed    = float(self.cfg.get("particle_trail_speed", 40))

        for _ in range(count):
            angle = math.pi + random.uniform(-0.5, 0.5)   # emit leftward
            spd   = speed * random.uniform(0.5, 1.5)
            vel   = pygame.math.Vector2(math.cos(angle) * spd,
                                        math.sin(angle) * spd + velocity.y * 0.3)
            self.particles.append(
                Particle(pygame.math.Vector2(pos),
                         vel,
                         self.trail_col,
                         lifetime * random.uniform(0.7, 1.3),
                         radius=random.uniform(2, 5))
            )

    def emit_burst(self, pos: tuple):
        count    = int(self.cfg.get("particle_burst_count", 30))
        lifetime = float(self.cfg.get("particle_burst_lifetime", 0.8))
        speed    = float(self.cfg.get("particle_burst_speed", 180))

        colors = [self.burst_col,
                  hex_to_rgb(self.cfg["player_glow"]),
                  (255, 255, 255)]

        for _ in range(count):
            angle = random.uniform(0, math.pi * 2)
            spd   = speed * random.uniform(0.3, 1.0)
            vel   = pygame.math.Vector2(math.cos(angle) * spd,
                                        math.sin(angle) * spd)
            self.particles.append(
                Particle(pygame.math.Vector2(pos),
                         vel,
                         random.choice(colors),
                         lifetime * random.uniform(0.5, 1.5),
                         radius=random.uniform(3, 8))
            )

    def update(self, dt: float):
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.alive]

    def draw(self, surface: pygame.Surface):
        for p in self.particles:
            p.draw(surface)

    def clear(self):
        self.particles = []
