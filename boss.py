"""
boss.py
───────
Boss enemy class and its projectile (BossBullet).

Design
──────
  - One Boss can exist at a time; spawned by GameRules at the end of each stage.
  - Body: large hexagon, pulsing glow, rotating inner ring.
  - Movement: slowly chases the player.
  - Attack: fires a radial burst of BOSS_BULLET_COUNT bullets every
    BOSS_FIRE_INTERVAL seconds.  Bullets travel slowly outward in all
    directions (360° spread), making them easy to dodge individually
    but threatening in groups.
  - HP scales with stage number.
  - On death: awards BOSS_SCORE points and triggers stage advance in rules.py.

Boss HP bar
───────────
  Drawn by rules.py at the bottom-centre of the screen (screen-space),
  NOT by Boss.draw() itself, so it always stays on screen regardless of
  camera position.  Boss exposes `hp` and `max_hp` for this purpose.

All draw() methods accept (cam_x, cam_y) camera offsets.
"""

import math
import random
import pygame

from constants import (
    BOSS_RADIUS, BOSS_BASE_HP, BOSS_HP_PER_STAGE,
    BOSS_BASE_SPEED, BOSS_SPEED_PER_STAGE,
    BOSS_BULLET_COUNT, BOSS_BULLET_SPEED, BOSS_BULLET_RADIUS,
    BOSS_BULLET_DAMAGE, BOSS_BULLET_RANGE,
    BOSS_FIRE_INTERVAL, BOSS_FIRE_INTERVAL_MIN, BOSS_FIRE_REDUCTION,
    BOSS_SCORE,
    C_WHITE, C_BLACK, C_BOSS, C_BOSS_BULLET, C_RED, C_GREEN,
    normalize, lerp_color, draw_circle_alpha,
)


# ───────────────────────────────────────────────
#  BossBullet
# ───────────────────────────────────────────────
class BossBullet:
    """
    A slow-moving projectile fired by the Boss in a radial burst.
    Travels in a fixed direction; despawns after exceeding BOSS_BULLET_RANGE.
    """

    def __init__(self, x: float, y: float, angle: float):
        self.x, self.y      = float(x), float(y)
        self.vx             = math.cos(angle) * BOSS_BULLET_SPEED
        self.vy             = math.sin(angle) * BOSS_BULLET_SPEED
        self.radius         = BOSS_BULLET_RADIUS
        self.damage         = BOSS_BULLET_DAMAGE
        self.alive          = True
        self._dist          = 0.0
        self._trail: list   = []

    def update(self, dt: float):
        self._trail.append((self.x, self.y))
        if len(self._trail) > 5:
            self._trail.pop(0)
        step_x = self.vx * dt * 60
        step_y = self.vy * dt * 60
        self.x += step_x
        self.y += step_y
        self._dist += math.hypot(step_x, step_y)
        if self._dist > BOSS_BULLET_RANGE:
            self.alive = False

    def draw(self, surface, cam_x: float = 0, cam_y: float = 0):
        # Trail
        for i, (wx, wy) in enumerate(self._trail):
            alpha = int(60 * i / max(1, len(self._trail)))
            draw_circle_alpha(surface, C_BOSS_BULLET,
                              (int(wx - cam_x), int(wy - cam_y)),
                              max(1, self.radius - 3), alpha)
        # Body
        cx, cy = int(self.x - cam_x), int(self.y - cam_y)
        draw_circle_alpha(surface, C_BOSS_BULLET, (cx, cy),
                          self.radius + 3, 80)
        pygame.draw.circle(surface, C_BOSS_BULLET, (cx, cy), self.radius)
        pygame.draw.circle(surface, C_WHITE,       (cx, cy), max(1, self.radius - 3))


# ───────────────────────────────────────────────
#  Boss
# ───────────────────────────────────────────────
class Boss:
    """
    Stage boss.  One instance per stage.

    Parameters
    ──────────
    x, y    : spawn position (world space)
    stage   : current stage number (1-based); scales HP and speed
    """

    def __init__(self, x: float, y: float, stage: int = 1):
        self.x, self.y   = float(x), float(y)
        self.stage       = stage
        self.max_hp      = BOSS_BASE_HP + (stage - 1) * BOSS_HP_PER_STAGE
        self.hp          = self.max_hp
        self.speed       = BOSS_BASE_SPEED + (stage - 1) * BOSS_SPEED_PER_STAGE
        self.radius      = BOSS_RADIUS
        self.alive       = True
        self.score_value = BOSS_SCORE

        # Fire interval decreases with each stage (faster bursts)
        self.fire_interval = max(
            BOSS_FIRE_INTERVAL_MIN,
            BOSS_FIRE_INTERVAL - (stage - 1) * BOSS_FIRE_REDUCTION,
        )
        self._fire_timer  = self.fire_interval * 0.5   # first shot sooner
        self._angle       = 0.0                         # rotation animation
        self._flash_timer = 0.0
        self._bullets: list = []   # BossBullet instances owned by this Boss

        # Warning pulse on spawn
        self._spawn_timer = 2.0    # seconds of spawn animation

    # ── Damage ────────────────────────────────
    def take_damage(self, dmg: int = 1):
        self.hp -= dmg
        self._flash_timer = 0.08
        if self.hp <= 0:
            self.hp    = 0
            self.alive = False

    # ── Fire ──────────────────────────────────
    def _fire_burst(self):
        """Emit BOSS_BULLET_COUNT bullets evenly spread around 360°."""
        offset = random.uniform(0, math.pi * 2)   # random rotation each burst
        for i in range(BOSS_BULLET_COUNT):
            angle = offset + i * (2 * math.pi / BOSS_BULLET_COUNT)
            # Spawn at edge of boss body
            sx = self.x + math.cos(angle) * (self.radius + BOSS_BULLET_RADIUS + 2)
            sy = self.y + math.sin(angle) * (self.radius + BOSS_BULLET_RADIUS + 2)
            self._bullets.append(BossBullet(sx, sy, angle))

    # ── Update ────────────────────────────────
    def update(self, px: float, py: float, dt: float):
        """
        Chase the player, rotate, tick fire timer, update own bullets.
        Returns list of newly fired BossBullet objects (may be empty).
        """
        if not self.alive:
            return []

        if self._spawn_timer > 0:
            self._spawn_timer -= dt
            # During spawn animation, don't move or fire
            self._angle += 2 * dt * 60
            for b in self._bullets:
                b.update(dt)
            self._bullets = [b for b in self._bullets if b.alive]
            return []

        # Movement
        dx, dy = normalize(px - self.x, py - self.y)
        self.x += dx * self.speed * dt * 60
        self.y += dy * self.speed * dt * 60

        # Rotation
        self._angle += 1.2 * dt * 60

        # Flash timer
        if self._flash_timer > 0:
            self._flash_timer -= dt

        # Fire timer
        new_bullets = []
        self._fire_timer -= dt
        if self._fire_timer <= 0:
            self._fire_timer = self.fire_interval
            self._fire_burst()

        # Update own bullets
        for b in self._bullets:
            b.update(dt)
        self._bullets = [b for b in self._bullets if b.alive]

        return new_bullets   # bullets are managed internally

    # ── Draw ──────────────────────────────────
    def draw(self, surface, cam_x: float = 0, cam_y: float = 0):
        if not self.alive:
            return

        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y)
        r  = self.radius
        t  = pygame.time.get_ticks()

        # Spawn warning pulse
        if self._spawn_timer > 0:
            pulse = abs(math.sin(t * 0.008))
            draw_circle_alpha(surface, C_BOSS, (cx, cy),
                              r + 30 + int(pulse * 20), int(120 * pulse))
            # Warning text
            font = pygame.font.Font(None, 36)
            warn = font.render("! BOSS !", True, C_BOSS)
            surface.blit(warn, (cx - warn.get_width() // 2,
                                cy - r - 50))
            return

        # Outer glow (pulsing)
        pulse = 0.5 + 0.5 * math.sin(t * 0.004)
        draw_circle_alpha(surface, C_BOSS, (cx, cy),
                          r + 18 + int(pulse * 10), int(90 * pulse))

        # Body hexagon
        body_color = C_WHITE if self._flash_timer > 0 else C_BOSS
        sides = 6
        pts = []
        for i in range(sides):
            a = math.radians(self._angle + i * 60)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        pygame.draw.polygon(surface, body_color, pts)
        pygame.draw.polygon(surface, C_WHITE, pts, 3)

        # Inner rotating ring (opposite direction)
        inner_pts = []
        for i in range(sides):
            a = math.radians(-self._angle * 1.5 + i * 60)
            inner_pts.append((cx + (r * 0.55) * math.cos(a),
                               cy + (r * 0.55) * math.sin(a)))
        pygame.draw.polygon(surface, C_WHITE, inner_pts, 2)

        # Centre eye
        eye_r = int(r * 0.22)
        draw_circle_alpha(surface, C_BOSS_BULLET, (cx, cy), eye_r + 4, 120)
        pygame.draw.circle(surface, C_BOSS_BULLET, (cx, cy), eye_r)
        pygame.draw.circle(surface, C_WHITE,       (cx, cy), max(1, eye_r - 3))

        # "BOSS" label above
        font = pygame.font.Font(None, 22)
        lbl  = font.render(f"BOSS  Level {self.stage}", True, C_WHITE)
        surface.blit(lbl, (cx - lbl.get_width() // 2, cy - r - 26))

        # Draw own bullets
        for b in self._bullets:
            b.draw(surface, cam_x, cam_y)

    # ── HP bar (screen-space) ─────────────────
    @staticmethod
    def draw_hp_bar(surface, boss: "Boss", fonts):
        """
        Draw the Boss HP bar at the bottom-centre of the screen.
        Called by rules.py every frame while a Boss is alive.
        """
        if boss is None or not boss.alive:
            return

        from constants import SCREEN_W as SW, SCREEN_H as SH, C_HP_BG, C_RED

        font_md, font_sm = fonts[1], fonts[2]
        bar_w  = 500
        bar_h  = 24
        bx     = SW // 2 - bar_w // 2
        by     = SH - 56

        # Background panel
        panel = pygame.Surface((bar_w + 40, 52), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 180))
        surface.blit(panel, (bx - 20, by - 10))

        # Label
        lbl = font_sm.render(f"BOSS  Level {boss.stage}", True, C_BOSS)
        surface.blit(lbl, (bx, by - 8))

        # Bar background
        pygame.draw.rect(surface, C_HP_BG, (bx, by + 12, bar_w, bar_h),
                         border_radius=4)

        # Bar fill
        ratio = boss.hp / boss.max_hp
        fill_color = lerp_color(C_RED, C_BOSS, ratio)
        fill_w = max(0, int(bar_w * ratio))
        if fill_w > 0:
            pygame.draw.rect(surface, fill_color,
                             (bx, by + 12, fill_w, bar_h), border_radius=4)

        # Border
        pygame.draw.rect(surface, C_WHITE,
                         (bx, by + 12, bar_w, bar_h), 2, border_radius=4)

        # HP text
        hp_txt = font_sm.render(f"{boss.hp} / {boss.max_hp}", True, C_WHITE)
        surface.blit(hp_txt, (bx + bar_w // 2 - hp_txt.get_width() // 2,
                               by + 14))
