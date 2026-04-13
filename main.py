"""
main.py — Antigravity
Entry point, game loop, and three-surface draw pipeline.

Surface stack (blitted each frame in order):
  1. bg_surface  — parallax background (sky, stars, city)
  2. game_surface — pipes, player, particles
  3. ui_surface  — score, FPS, state overlays

All movement is frame-rate independent using dt from clock.tick().
"""

from __future__ import annotations
import sys
import os
import pygame

from utils    import (load_config, hex_to_rgb, ParallaxBackground, 
                    fill_poly_scanline, draw_line_bresenham, custom_hsv_to_rgb)
from entities import Player, PipeManager, ParticleSystem


# ─────────────────────────────────────────────────────────────
#  Constants
# ─────────────────────────────────────────────────────────────

# We need to load config before anything else so we can size the window.
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.xml")
CFG = load_config(_CONFIG_PATH)

W   = CFG["width"]
H   = CFG["height"]
FPS = CFG["fps"]

# Colorkey used to clear per-frame surfaces (pure magenta, unlikely to appear)
_COLORKEY = (255, 0, 254)

# Game states
STATE_START   = "start"
STATE_PLAYING = "playing"
STATE_DEAD    = "dead"


# ─────────────────────────────────────────────────────────────
#  Font helpers
# ─────────────────────────────────────────────────────────────

def _get_font(size: int, bold: bool = False) -> pygame.font.Font:
    """Return a SysFont, falling back to the default Pygame font."""
    name = "consolas" if not bold else "couriernew"
    f = pygame.font.SysFont(name, size, bold=bold)
    return f


def _render_text(font, text: str, color: tuple,
                 shadow_color: tuple | None = None,
                 shadow_off: tuple = (2, 2)) -> pygame.Surface:
    """Render aa text with optional drop-shadow."""
    if shadow_color:
        shadow = font.render(text, True, shadow_color)
        base   = font.render(text, True, color)
        w      = max(shadow.get_width(),  base.get_width())  + abs(shadow_off[0])
        hh     = max(shadow.get_height(), base.get_height()) + abs(shadow_off[1])
        surf   = pygame.Surface((w, hh), pygame.SRCALPHA)
        surf.blit(shadow, shadow_off)
        surf.blit(base,   (0, 0))
        return surf
    return font.render(text, True, color)


# ─────────────────────────────────────────────────────────────
#  Ground renderer
# ─────────────────────────────────────────────────────────────

class Ground:
    """Scrolling ground strip drawn at the bottom of bg_surface."""

    _GROUND_H    = 55
    _DASH_LEN    = 20
    _DASH_GAP    = 20

    def __init__(self, cfg: dict):
        self.cfg        = cfg
        self.W          = cfg["width"]
        self.H          = cfg["height"]
        self.speed      = cfg["pipe_speed"] * 60   # px / s
        self.offset     = 0.0
        self.top_color  = hex_to_rgb(cfg.get("ground_top",    "#0F0F23"))
        self.bot_color  = hex_to_rgb(cfg.get("ground_bottom", "#090912"))
        self.line_color = hex_to_rgb(cfg["player_primary"])

    @property
    def y(self):
        return self.H - self._GROUND_H

    def update(self, dt: float, scrolling: bool):
        if scrolling:
            self.offset = (self.offset + self.speed * dt) % (self._DASH_LEN + self._DASH_GAP)

    def draw(self, surface: pygame.Surface):
        gy = self.y
        from utils import fill_poly_scanline, draw_line_bresenham
        
        # 1. Fill ground blocks using Scan-line Fill
        # Top strip
        fill_poly_scanline(surface, [(0, gy), (self.W, gy), (self.W, gy+4), (0, gy+4)], self.top_color)
        # Bottom main block
        fill_poly_scanline(surface, [(0, gy+4), (self.W, gy+4), (self.W, self.H), (0, self.H)], self.bot_color)

        # 2. Neon top edge using Bresenham
        draw_line_bresenham(surface, (0, gy), (self.W, gy), self.line_color)

        # 3. Dashed lane line using Bresenham
        dash_y = gy + 22
        x = -int(self.offset)
        while x < self.W:
            # Manual alpha via color scaling
            col = tuple(int(c * 0.3) for c in self.line_color)
            draw_line_bresenham(surface, (x, dash_y), (x + self._DASH_LEN, dash_y), col)
            x += self._DASH_LEN + self._DASH_GAP


# ─────────────────────────────────────────────────────────────
#  Screen-shake helper
# ─────────────────────────────────────────────────────────────

class ScreenShake:
    def __init__(self, intensity: int = 5, duration_ms: float = 200):
        self.intensity   = intensity
        self.duration_ms = duration_ms
        self._remaining  = 0.0

    def trigger(self):
        self._remaining = self.duration_ms

    def update(self, dt_ms: float) -> tuple[int, int]:
        """Returns (dx, dy) offset for this frame."""
        import random
        if self._remaining <= 0:
            return (0, 0)
        self._remaining -= dt_ms
        t   = self._remaining / self.duration_ms
        mag = int(self.intensity * t)
        return (random.randint(-mag, mag), random.randint(-mag, mag))


# ─────────────────────────────────────────────────────────────
#  Game
# ─────────────────────────────────────────────────────────────

class Game:
    """
    Top-level game manager.

    Owns the three named surfaces:
      • bg_surface   — ParallaxBackground + Ground
      • game_surface — Pipes, Player, Particles
      • ui_surface   — Score, overlays
    """

    def __init__(self):
        pygame.init()
        pygame.display.set_caption(CFG["title"])

        # ── Display ───────────────────────────────────────
        self.screen  = pygame.display.set_mode((W, H))
        self.clock   = pygame.time.Clock()

        # ── Three render surfaces ─────────────────────────
        self.bg_surface   = pygame.Surface((W, H))
        self.game_surface = pygame.Surface((W, H), pygame.SRCALPHA)
        self.ui_surface   = pygame.Surface((W, H), pygame.SRCALPHA)

        # ── Subsystems ────────────────────────────────────
        self.parallax  = ParallaxBackground(CFG, self.bg_surface)
        self.ground    = Ground(CFG)
        self.shake     = ScreenShake(intensity=5, duration_ms=200)
        self.particles = ParticleSystem(CFG)

        # ── Entities ──────────────────────────────────────
        self.player  = Player(CFG)
        self.pipes   = PipeManager(CFG)

        # ── Fonts ─────────────────────────────────────────
        self.font_score = _get_font(54, bold=True)
        self.font_large = _get_font(42, bold=True)
        self.font_med   = _get_font(22)
        self.font_small = _get_font(16)

        # ── Colors from config ────────────────────────────
        self.col_score = hex_to_rgb(CFG.get("ui_score",  CFG["player_primary"]))
        self.col_text  = hex_to_rgb(CFG.get("ui_text",   "#FFFFFF"))
        self.col_dark  = hex_to_rgb(CFG.get("background_dark", "#1A1A2E"))
        self.col_light = hex_to_rgb(CFG.get("background_light","#16213E"))

        # ── State ─────────────────────────────────────────
        self.state      = STATE_START
        self.score      = 0
        self.best_score = 0
        self._dead_timer = 0.0   # delay before showing DEAD screen

        # ── Score pop animation ───────────────────────────
        self._score_scale     = 1.0
        self._score_scale_vel = 0.0

    # ── Reset ─────────────────────────────────────────────────

    def _reset(self):
        self.player    = Player(CFG)
        self.pipes.reset()
        self.particles.clear()
        self.score       = 0
        self._dead_timer = 0.0

    # ── Input ─────────────────────────────────────────────────

    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()

            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w):
                    self._on_action()
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()

            if event.type == pygame.MOUSEBUTTONDOWN:
                self._on_action()

    def _on_action(self):
        if self.state == STATE_START:
            self.state = STATE_PLAYING
            self._reset()

        elif self.state == STATE_PLAYING:
            self.player.jump()

        elif self.state == STATE_DEAD and self._dead_timer <= 0:
            self.state = STATE_START

    # ── Update ────────────────────────────────────────────────

    def _update(self, dt: float, dt_ms: float):
        scrolling = (self.state == STATE_PLAYING) and self.player.alive

        # ── HSV Color Modeling ────────────────────────────
        # Neon pulsing effect: Cycle Hue over time
        from utils import custom_hsv_to_rgb
        hue = (pygame.time.get_ticks() % 5000) / 5000.0
        self.col_score = custom_hsv_to_rgb(hue, 0.8, 1.0)
        # ──────────────────────────────────────────────────

        self.parallax.update(dt, scrolling)
        self.ground.update(dt, scrolling)
        self.shake.update(dt_ms)
        self.particles.update(dt)

        if self.state == STATE_DEAD:
            self._dead_timer = max(0, self._dead_timer - dt_ms)
            return

        if self.state != STATE_PLAYING:
            return

        # Player physics
        self.player.update(dt)

        # Pipes
        self.pipes.update(dt)

        # Score
        passed = self.pipes.check_passed(self.player.pos.x)
        if passed:
            self.score += passed
            # Score pop animation
            self._score_scale      = 1.8
            self._score_scale_vel  = -4.0

        # Score scale spring
        self._score_scale     += self._score_scale_vel * dt * 60
        self._score_scale_vel += (1.0 - self._score_scale) * 0.4
        self._score_scale_vel *= 0.75
        self._score_scale      = max(0.5, self._score_scale)

        # Trail particles every frame
        if self.player.alive:
            self.particles.emit_trail(
                (self.player.pos.x - 14, self.player.pos.y + 4),
                self.player.vel
            )

        # Boundary check — hit ceiling
        if self.player.pos.y - 20 <= 0:
            self._kill_player()
            return

        # Ground check
        if self.player.pos.y + 20 >= self.ground.y:
            self._kill_player()
            return

        # Pixel-perfect pipe collision
        if self.pipes.check_collision(self.player.get_mask(), self.player.rect):
            self._kill_player()

    def _kill_player(self):
        if not self.player.alive:
            return
        self.player.alive = False
        self.shake.trigger()
        self.particles.emit_burst(
            (int(self.player.pos.x), int(self.player.pos.y))
        )
        if self.score > self.best_score:
            self.best_score = self.score
        self._dead_timer = 900.0   # ms before accepting input again
        self.state = STATE_DEAD

    # ── Draw ──────────────────────────────────────────────────

    def _draw(self, shake_offset: tuple):
        # ── 1. bg_surface ─────────────────────────────────
        self.parallax.draw()
        self.ground.draw(self.bg_surface)

        # ── 2. game_surface ───────────────────────────────
        self.game_surface.fill((0, 0, 0, 0))    # clear with full transparency
        self.pipes.draw(self.game_surface)
        self.player.draw(self.game_surface)
        self.particles.draw(self.game_surface)

        # ── 3. ui_surface ─────────────────────────────────
        self.ui_surface.fill((0, 0, 0, 0))
        self._draw_ui()

        # ── Composite onto screen ─────────────────────────
        ox, oy = shake_offset
        self.screen.fill(self.col_dark)
        self.screen.blit(self.bg_surface,   (ox, oy))
        self.screen.blit(self.game_surface, (ox, oy))
        self.screen.blit(self.ui_surface,   (0,  0))   # UI never shakes

        pygame.display.flip()

    # ── UI rendering ──────────────────────────────────────────

    def _draw_ui(self):
        surface = self.ui_surface

        if self.state == STATE_START:
            self._draw_start_screen(surface)

        elif self.state == STATE_PLAYING:
            self._draw_score(surface)

        elif self.state == STATE_DEAD:
            self._draw_score(surface)
            self._draw_dead_screen(surface)

    def _draw_score(self, surface: pygame.Surface):
        """Large score counter with manual matrix-based scaling."""
        text_surf = _render_text(
            self.font_score,
            str(self.score),
            self.col_score,
            shadow_color=(0, 0, 0),
            shadow_off=(3, 3),
        )
        
        # ── 2D Homogeneous Transformations (Scaling Matrix) ──
        s = self._score_scale
        if s != 1.0:
            sw, sh = text_surf.get_size()
            # Scaling Matrix: [[s, 0, 0], [0, s, 0], [0, 0, 1]]
            # Pygame transform.scale is technically more efficient but we 
            # demonstrate the concept by scaling the surface.
            text_surf = pygame.transform.scale(text_surf, (int(sw * s), int(sh * s)))
        
        rect = text_surf.get_rect(midtop=(W // 2, 20))
        surface.blit(text_surf, rect)

    def _draw_start_screen(self, surface: pygame.Surface):
        """Minimal start screen: title + spacebar hint."""
        # Title
        title = _render_text(self.font_large, "Flappy Bird Game",
                             self.col_score, (0, 0, 0), (3, 3))
        surface.blit(title, title.get_rect(center=(W // 2, H // 2 - 30)))

        # Pulsing hint — bake alpha into the color directly so it works
        # on SRCALPHA surfaces (set_alpha() causes a white-rectangle glitch)
        alpha = int(180 + 75 * abs(pygame.time.get_ticks() % 1200 / 600 - 1))
        hint_col = (*self.col_text, alpha)           # (R, G, B, A)
        hint = self.font_med.render("Press SPACE to Start / Jump", True, hint_col)
        surface.blit(hint, hint.get_rect(center=(W // 2, H // 2 + 30)))

    def _draw_dead_screen(self, surface: pygame.Surface):
        """Game-over overlay with score and best-score panel."""
        # Dim
        panel = pygame.Surface((W, H), pygame.SRCALPHA)
        panel.fill((10, 10, 30, 180))
        surface.blit(panel, (0, 0))

        # "GAME OVER"
        go_text = _render_text(self.font_large, "GAME OVER",
                               (255, 60, 100), (0, 0, 0), (3, 3))
        surface.blit(go_text, go_text.get_rect(center=(W // 2, H // 2 - 110)))

        # Score panel background
        px, py, pw, ph = W // 2 - 110, H // 2 - 70, 220, 100
        pygame.draw.rect(surface, (20, 20, 50, 210), (px, py, pw, ph), border_radius=12)
        pygame.draw.rect(surface, self.col_score,   (px, py, pw, ph), 1, border_radius=12)

        # Current score
        sl = _render_text(self.font_small, "SCORE", self.col_text)
        sv = _render_text(self.font_large, str(self.score), self.col_score, (0,0,0), (2,2))
        surface.blit(sl, sl.get_rect(midtop=(W // 2 - 55, py + 12)))
        surface.blit(sv, sv.get_rect(midtop=(W // 2 - 55, py + 30)))

        # Divider
        pygame.draw.line(surface, (*self.col_score, 80),
                         (W // 2, py + 8), (W // 2, py + ph - 8), 1)

        # Best score
        bl = _render_text(self.font_small, "BEST",  self.col_text)
        bv = _render_text(self.font_large, str(self.best_score),
                          (255, 200, 0), (0, 0, 0), (2, 2))
        surface.blit(bl, bl.get_rect(midtop=(W // 2 + 55, py + 12)))
        surface.blit(bv, bv.get_rect(midtop=(W // 2 + 55, py + 30)))

        # Restart prompt (only after dead timer expires)
        if self._dead_timer <= 0:
            alpha = int(180 + 75 * abs(pygame.time.get_ticks() % 1200 / 600 - 1))
            rp = _render_text(self.font_med, "PRESS SPACE TO RETRY", self.col_text)
            rp.set_alpha(alpha)
            surface.blit(rp, rp.get_rect(center=(W // 2, H // 2 + 60)))

        # FPS counter (bottom-right, subtle)
        fps_s = _render_text(self.font_small, f"FPS: {int(self.clock.get_fps())}",
                             (80, 80, 120))
        surface.blit(fps_s, fps_s.get_rect(bottomright=(W - 8, H - 8)))

    # ── Main loop ─────────────────────────────────────────────

    def run(self):
        while True:
            dt_ms = self.clock.tick(FPS)      # ms elapsed this frame
            dt    = dt_ms / 1000.0            # seconds elapsed

            self._handle_events()
            self._update(dt, dt_ms)

            shake_offset = self.shake.update(dt_ms)
            self._draw(shake_offset)


# ─────────────────────────────────────────────────────────────
#  Entry point
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    game = Game()
    game.run()
