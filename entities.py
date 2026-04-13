"""
entities.py — Antigravity
Player, PipeManager, Particle, and ParticleSystem classes.
All movement is frame-rate independent via dt (seconds).
"""

from __future__ import annotations
import math
import random
import pygame
from utils import (hex_to_rgb, with_alpha, get_rotation_matrix, apply_matrix_2d, 
                   fill_poly_scanline, draw_line_bresenham, draw_circle_midpoint, 
                   draw_line_dda, clip_line_liang_barsky)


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

        # ── Visual (Vertex-based) ────────────────────────
        self.primary_color = hex_to_rgb(cfg["player_primary"])
        self.glow_color    = hex_to_rgb(cfg["player_glow"])
        self.angle         = 0.0          # current tilt (radians)

        # Base vertices for a "teardrop" bird (polygon)
        # Relative to (0,0) center
        self.base_vertices = [
            (-15, -10), (10, -10), (18, 0), (10, 10), (-15, 10) # Body
        ]
        self.wing_vertices = [
            (-8, 2), (2, 2), (2, 8), (-8, 8)
        ]

        # ── Wing animation ────────────────────────────────
        self._wing_timer = 0.0
        self._wing_idx   = 0
        self._wing_offsets = [0, -4, -8, -4]  # y-offsets for flap

        # ── State ─────────────────────────────────────────
        self.alive    = True
        # For pixel-perfect collision mask, we still need a surface
        self._sprite_size = 48
        self._mask_surf = pygame.Surface((self._sprite_size, self._sprite_size), pygame.SRCALPHA)
        self.mask = pygame.mask.from_surface(self._mask_surf)
        self.rect = self._mask_surf.get_rect()

    # ── Public API ────────────────────────────────────────────

    def jump(self):
        if self.alive:
            self.vel.y = self.cfg["jump_strength"] * 60

    def update(self, dt: float):
        if not self.alive:
            return

        g   = self.cfg["gravity"] * 3600
        tv  = self.cfg["terminal_velocity"] * 60

        self.vel.y += g * dt
        self.vel.y  = min(self.vel.y, tv)
        self.pos.y += self.vel.y * dt

        # Wing animation
        self._wing_timer += dt
        if self._wing_timer >= 1 / self._WING_SPEED:
            self._wing_timer = 0
            self._wing_idx   = (self._wing_idx + 1) % len(self._wing_offsets)

        # Update angle (mapped to vertical velocity)
        self.angle = self._get_angle_rad()
        
        # Point Clipping Check
        if self.pos.y < -50 or self.pos.y > self.cfg["height"] + 50:
            # Technically handled by main loop, but here is for logic
            pass

    def _get_angle_rad(self) -> float:
        tv60 = self.cfg["terminal_velocity"] * 60
        if self.vel.y < 0:
            t = abs(self.vel.y) / tv60
            return math.radians(-25 * t)
        else:
            t = self.vel.y / tv60
            return math.radians(75 * t)

    def draw(self, surface: pygame.Surface):
        if not self.alive: return
        cx, cy = int(self.pos.x), int(self.pos.y)
        
        # 1. Build 2D Rotation Matrix (Homogeneous)
        rot_mat = get_rotation_matrix(self.angle, cx, cy)
        
        # 2. Apply Transformation to vertices
        # Need to shift base vertices to current position first
        shifted = [(cx + v[0], cy + v[1]) for v in self.base_vertices]
        transformed_body = apply_matrix_2d(shifted, rot_mat)
        
        # Apply wing flap offset to wing vertices before rotation
        wing_dy = self._wing_offsets[self._wing_idx]
        wing_shifted = [(cx + v[0], cy + v[1] + wing_dy) for v in self.wing_vertices]
        transformed_wing = apply_matrix_2d(wing_shifted, rot_mat)

        # 3. Rasterization & Filling
        # Outer body glow (Bresenham)
        glow_col = (*self.glow_color, 100)
        # We can't easily draw glow with Bresenham without multiple lines, 
        # but we can draw the outline.
        
        # Scan-line Fill for the body
        from utils import fill_poly_scanline, draw_line_bresenham
        fill_poly_scanline(surface, transformed_body, self.primary_color)
        
        # Bresenham for body outline
        for i in range(len(transformed_body)):
            p1 = transformed_body[i]
            p2 = transformed_body[(i + 1) % len(transformed_body)]
            draw_line_bresenham(surface, p1, p2, (255, 255, 255))

        # Fill wing
        wing_col = tuple(max(0, c - 40) for c in self.primary_color)
        fill_poly_scanline(surface, transformed_wing, wing_col)

        # Update collision mask (internal)
        self._update_mask(transformed_body)

    def _update_mask(self, body_vertices):
        # We need a mask for collision. We'll render the body vertices 
        # to a small surface relative to the bird's position.
        self._mask_surf.fill((0, 0, 0, 0))
        # Relative vertices
        rel_v = [(v[0] - self.pos.x + self._sprite_size//2, 
                 v[1] - self.pos.y + self._sprite_size//2) for v in body_vertices]
        from utils import fill_poly_scanline
        fill_poly_scanline(self._mask_surf, rel_v, (255, 255, 255, 255))
        self.mask = pygame.mask.from_surface(self._mask_surf)
        self.rect = self._mask_surf.get_rect(center=self.center)

    def get_mask(self) -> pygame.mask.Mask:
        return self.mask

    @property
    def center(self) -> tuple[int, int]:
        return int(self.pos.x), int(self.pos.y)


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
        Render one pipe segment using manual Rasterization algorithms.
        Uses Bresenham for outlines and Scan-line for filling.
        """
        w   = self.pipe_w
        oc  = self.obs_color
        ec  = self.edge_color
        cap = 22                 # cap height in px

        surf = pygame.Surface((w, height), pygame.SRCALPHA)
        from utils import fill_poly_scanline, draw_line_bresenham

        # 1. Main body polygon
        body_poly = [
            (0, 0), (w, 0), (w, height), (0, height)
        ]
        fill_poly_scanline(surf, body_poly, oc)

        # 2. Cap silhouette
        cap_y = (height - cap) if is_top else 0
        cap_poly = [
            (0, cap_y), (w, cap_y), (w, cap_y + cap), (0, cap_y + cap)
        ]
        fill_poly_scanline(surf, cap_poly, ec)

        # 3. Bresenham borders
        hi = tuple(min(255, c + 80) for c in ec)
        # Outline
        draw_line_bresenham(surf, (0, 0), (w-1, 0), hi)
        draw_line_bresenham(surf, (w-1, 0), (w-1, height-1), hi)
        draw_line_bresenham(surf, (w-1, height-1), (0, height-1), hi)
        draw_line_bresenham(surf, (0, height-1), (0, 0), hi)
        
        # Cap highlight line
        line_y = cap_y if is_top else cap_y + cap - 1
        draw_line_bresenham(surf, (0, line_y), (w-1, line_y), (255, 255, 255))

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
        
        # Midpoint Circle Algorithm
        from utils import draw_circle_midpoint, clip_line_liang_barsky
        # We draw directly to the surface with manual alpha blending simulated by color scaling
        col = tuple(int(c * (self.alpha / 255)) for c in self.color)
        draw_circle_midpoint(surface, int(self.pos.x), int(self.pos.y), r, col)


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
        # 1. Draw particles (Midpoint Circle)
        for p in self.particles:
            p.draw(surface)
            
        # 2. Draw trail lines between particles (Liang-Barsky Clipping)
        from utils import draw_line_dda, clip_line_liang_barsky
        clip_rect = pygame.Rect(0, 0, surface.get_width(), surface.get_height())
        
        if len(self.particles) > 1:
            for i in range(len(self.particles) - 1):
                p1 = self.particles[i]
                p2 = self.particles[i+1]
                # Only draw segments for fresh particles
                if p1.lifetime > p1.max_life * 0.7:
                    # Liang-Barsky Clipping
                    clipped = clip_line_liang_barsky((p1.pos.x, p1.pos.y), 
                                                     (p2.pos.x, p2.pos.y), clip_rect)
                    if clipped:
                        cp1, cp2 = clipped
                        draw_line_dda(surface, cp1, cp2, (*self.trail_col, 150))

    def clear(self):
        self.particles = []
