"""
player.py
─────────
All player-related classes:
  - Particle      Visual effect particles (explosions, trails)
  - FloatText     Floating damage / score numbers
  - Bullet        Projectile fired by the player
  - Player        Player character

Player state summary
────────────────────
  bullet_level        int  1–4   Current bullet power level
  rapidfire_timer     float      Remaining seconds of rapid-fire buff (0 = off)
  powerup_inv_timer   float      Remaining seconds of power-up invincibility (0 = off)
  invincible_timer    float      Remaining seconds of damage invincibility (0 = off)

Invincibility priority
──────────────────────
  powerup_inv_timer > 0  →  power-up invincible (can score on touch)
  invincible_timer  > 0  →  damage invincible   (no score on touch)
  Both can be active simultaneously; power-up invincibility takes visual priority.

Auto-shoot
──────────
  Fires every BULLET_COOLDOWN seconds (or RAPIDFIRE_COOLDOWN while buff active).
  Direction = current facing angle (last non-zero movement direction).
"""

import math
import random
import pygame

from constants import (
    WORLD_W, WORLD_H,
    PLAYER_SPEED, PLAYER_RADIUS, PLAYER_MAX_HP,
    INVINCIBLE_TIME,
    BULLET_SPEED, BULLET_RADIUS, BULLET_COOLDOWN, BULLET_MAX_RANGE,
    BULLET_MAX_LEVEL, BULLET_LEVEL_DAMAGE, BULLET_LEVEL_RADIUS, BULLET_LEVEL_COLOR,
    RAPIDFIRE_COOLDOWN,
    C_WHITE, C_BLUE, C_CYAN, C_RED, C_YELLOW, C_INVINCIBLE, C_PINK,
    normalize, draw_circle_alpha,
)


# ───────────────────────────────────────────────
#  Particle
# ───────────────────────────────────────────────
class Particle:
    def __init__(self, x, y, color, vx, vy, life, radius=3):
        self.x, self.y   = x, y
        self.color       = color
        self.vx, self.vy = vx, vy
        self.life        = life
        self.max_life    = life
        self.radius      = radius

    def update(self, dt):
        self.x    += self.vx * dt * 60
        self.y    += self.vy * dt * 60
        self.life -= dt
        self.vx   *= 0.94
        self.vy   *= 0.94

    def draw(self, surface, cam_x=0, cam_y=0):
        alpha = max(0, int(255 * self.life / self.max_life))
        r     = max(1, int(self.radius * self.life / self.max_life))
        draw_circle_alpha(surface, self.color,
                          (int(self.x - cam_x), int(self.y - cam_y)), r, alpha)

    @property
    def alive(self):
        return self.life > 0


def spawn_explosion(particles, x, y, color, count=16):
    for _ in range(count):
        angle = random.uniform(0, math.pi * 2)
        speed = random.uniform(1.0, 4.0)
        life  = random.uniform(0.3, 0.7)
        r     = random.randint(2, 5)
        particles.append(Particle(
            x, y, color,
            math.cos(angle) * speed, math.sin(angle) * speed,
            life, r,
        ))


def spawn_coin_pickup(particles, x, y):
    for _ in range(10):
        angle = random.uniform(0, math.pi * 2)
        speed = random.uniform(0.5, 2.5)
        life  = random.uniform(0.2, 0.5)
        particles.append(Particle(
            x, y, C_YELLOW,
            math.cos(angle) * speed, math.sin(angle) * speed,
            life, 4,
        ))


# ───────────────────────────────────────────────
#  FloatText
# ───────────────────────────────────────────────
class FloatText:
    def __init__(self, x, y, text, color, font, life=1.0):
        self.x, self.y = float(x), float(y)
        self.text      = text
        self.color     = color
        self.font      = font
        self.life      = life
        self.max_life  = life

    def update(self, dt):
        self.y    -= 40 * dt
        self.life -= dt

    def draw(self, surface, cam_x=0, cam_y=0):
        alpha = max(0, int(255 * self.life / self.max_life))
        surf  = self.font.render(self.text, True, self.color)
        surf.set_alpha(alpha)
        surface.blit(surf, (int(self.x - cam_x - surf.get_width() / 2),
                            int(self.y - cam_y)))

    @property
    def alive(self):
        return self.life > 0


# ───────────────────────────────────────────────
#  Bullet
# ───────────────────────────────────────────────
class Bullet:
    def __init__(self, x, y, vx, vy, level=1):
        self.x, self.y      = float(x), float(y)
        self.vx, self.vy    = vx, vy
        self.level          = level
        self.damage         = BULLET_LEVEL_DAMAGE[level - 1]
        self.radius         = BULLET_LEVEL_RADIUS[level - 1]
        self.color          = BULLET_LEVEL_COLOR[level - 1]
        self.alive          = True
        self._trail         = []
        self._dist_traveled = 0.0

    def update(self, dt):
        self._trail.append((self.x, self.y))
        if len(self._trail) > 6:
            self._trail.pop(0)
        step_x = self.vx * dt * 60
        step_y = self.vy * dt * 60
        self.x += step_x
        self.y += step_y
        self._dist_traveled += math.hypot(step_x, step_y)
        if self._dist_traveled > BULLET_MAX_RANGE:
            self.alive = False

    def draw(self, surface, cam_x=0, cam_y=0):
        for i, (wx, wy) in enumerate(self._trail):
            alpha = int(80 * i / max(1, len(self._trail)))
            r     = max(1, self.radius - (len(self._trail) - i))
            draw_circle_alpha(surface, self.color,
                              (int(wx - cam_x), int(wy - cam_y)), r, alpha)
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        pygame.draw.circle(surface, self.color, (sx, sy), self.radius)
        pygame.draw.circle(surface, C_WHITE,    (sx, sy), max(1, self.radius - 2))


# ───────────────────────────────────────────────
#  Player
# ───────────────────────────────────────────────
class Player:
    """
    Player character with bullet-level system, rapid-fire buff,
    power-up invincibility, and damage invincibility.
    """

    def __init__(self):
        self.x: float = float(WORLD_W // 2)
        self.y: float = float(WORLD_H // 2)
        self.hp: int  = PLAYER_MAX_HP

        self.angle: float = 0.0   # facing direction in radians

        # ── Timers ────────────────────────────
        self.invincible_timer:   float = 0.0   # damage invincibility
        self.powerup_inv_timer:  float = 0.0   # power-up invincibility
        self.rapidfire_timer:    float = 0.0   # rapid-fire buff
        self.bullet_timer:       float = 0.0   # auto-shoot cooldown

        # ── Bullet level ──────────────────────
        self.bullet_level: int = 1

        self.alive = True
        self._move_trail  = []
        self._trail_timer = 0.0

    # ── Properties ────────────────────────────
    @property
    def invincible(self) -> bool:
        """True when either invincibility is active."""
        return self.invincible_timer > 0 or self.powerup_inv_timer > 0

    @property
    def powerup_invincible(self) -> bool:
        """True only during power-up invincibility (score-granting)."""
        return self.powerup_inv_timer > 0

    @property
    def damage_invincible(self) -> bool:
        """True only during post-damage invincibility (no score)."""
        return self.invincible_timer > 0 and self.powerup_inv_timer <= 0

    @property
    def current_cooldown(self) -> float:
        return RAPIDFIRE_COOLDOWN if self.rapidfire_timer > 0 else BULLET_COOLDOWN

    # ── Damage ────────────────────────────────
    def take_damage(self) -> bool:
        """
        Apply 1 HP damage.  Returns True if damage was taken.
        Also reduces bullet level by 1 (min Lv1).
        """
        if self.invincible:
            return False
        self.hp -= 1
        self.invincible_timer = INVINCIBLE_TIME
        # Bullet level penalty
        if self.bullet_level > 1:
            self.bullet_level -= 1
        if self.hp <= 0:
            self.alive = False
        return True

    # ── Power-up application ──────────────────
    def apply_bullet_up(self) -> bool:
        """
        Increase bullet level by 1.
        Returns False if already at max level (caller should give coin score).
        """
        if self.bullet_level >= BULLET_MAX_LEVEL:
            return False   # treat as coin
        self.bullet_level += 1
        return True

    def apply_rapidfire(self):
        """Start or reset the rapid-fire timer."""
        self.rapidfire_timer = 5.0

    def apply_heal(self) -> bool:
        """
        Restore 1 HP.
        Returns False if already at full HP (caller should give coin score).
        """
        if self.hp >= PLAYER_MAX_HP:
            return False   # treat as coin
        self.hp += 1
        return True

    def apply_powerup_invincible(self):
        """Start or reset the power-up invincibility timer."""
        self.powerup_inv_timer = 5.0

    # ── Per-frame update ──────────────────────
    def update(self, keys, dt: float, cam_x: float = 0, cam_y: float = 0):
        """
        Move, update timers, auto-fire.
        cam_x / cam_y: current camera offset, needed to convert mouse
        screen coordinates to world coordinates for aiming.
        Returns a new Bullet if fired this frame, else None.
        """
        dx, dy = 0, 0
        if keys[pygame.K_w] or keys[pygame.K_UP]:    dy -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:  dy += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:  dx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]: dx += 1

        ndx, ndy = normalize(dx, dy)
        self.x = max(PLAYER_RADIUS,
                     min(WORLD_W - PLAYER_RADIUS,
                         self.x + ndx * PLAYER_SPEED * dt * 60))
        self.y = max(PLAYER_RADIUS,
                     min(WORLD_H - PLAYER_RADIUS,
                         self.y + ndy * PLAYER_SPEED * dt * 60))

        # Facing angle always points toward the mouse cursor (world space)
        mx, my = pygame.mouse.get_pos()
        world_mx = mx + cam_x
        world_my = my + cam_y
        self.angle = math.atan2(world_my - self.y, world_mx - self.x)

        # Tick timers
        if self.invincible_timer  > 0: self.invincible_timer  -= dt
        if self.powerup_inv_timer > 0: self.powerup_inv_timer -= dt
        if self.rapidfire_timer   > 0: self.rapidfire_timer   -= dt

        # Auto-shoot
        self.bullet_timer -= dt
        new_bullet = None
        if self.bullet_timer <= 0:
            self.bullet_timer = self.current_cooldown
            new_bullet = self._make_bullet()

        # Movement trail
        self._trail_timer += dt
        if self._trail_timer > 0.04 and (ndx != 0 or ndy != 0):
            self._move_trail.append((self.x, self.y))
            if len(self._move_trail) > 8:
                self._move_trail.pop(0)
            self._trail_timer = 0.0

        return new_bullet

    def _make_bullet(self) -> Bullet:
        vx = math.cos(self.angle) * BULLET_SPEED
        vy = math.sin(self.angle) * BULLET_SPEED
        sx = self.x + math.cos(self.angle) * (PLAYER_RADIUS + BULLET_LEVEL_RADIUS[self.bullet_level - 1] + 2)
        sy = self.y + math.sin(self.angle) * (PLAYER_RADIUS + BULLET_LEVEL_RADIUS[self.bullet_level - 1] + 2)
        return Bullet(sx, sy, vx, vy, level=self.bullet_level)

    # ── Draw ──────────────────────────────────
    def draw(self, surface, cam_x=0, cam_y=0):
        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y)

        # Movement trail
        for i, (wx, wy) in enumerate(self._move_trail):
            alpha = int(60 * i / max(1, len(self._move_trail)))
            draw_circle_alpha(surface, C_BLUE,
                              (int(wx - cam_x), int(wy - cam_y)),
                              max(2, PLAYER_RADIUS - 8), alpha)

        # Power-up invincibility halo (pink)
        if self.powerup_inv_timer > 0:
            pulse = abs(math.sin(pygame.time.get_ticks() * 0.008))
            draw_circle_alpha(surface, C_PINK, (cx, cy),
                              PLAYER_RADIUS + 14 + int(pulse * 7),
                              int(140 * (self.powerup_inv_timer / 5.0)))

        # Damage invincibility halo (cyan)
        elif self.invincible_timer > 0:
            t     = self.invincible_timer / INVINCIBLE_TIME
            pulse = abs(math.sin(pygame.time.get_ticks() * 0.01))
            draw_circle_alpha(surface, C_INVINCIBLE, (cx, cy),
                              PLAYER_RADIUS + 12 + int(pulse * 6),
                              int(120 * t))

        # Rapid-fire indicator ring (teal)
        if self.rapidfire_timer > 0:
            rf_alpha = int(80 + 40 * abs(math.sin(pygame.time.get_ticks() * 0.015)))
            draw_circle_alpha(surface, (0, 200, 180), (cx, cy),
                              PLAYER_RADIUS + 4, rf_alpha)

        # Glow
        draw_circle_alpha(surface, C_BLUE, (cx, cy), PLAYER_RADIUS + 6, 80)

        # Body triangle
        a   = self.angle
        # Colour shifts with bullet level
        body_color = BULLET_LEVEL_COLOR[self.bullet_level - 1] if not self.powerup_invincible else C_PINK
        pts = [
            (cx + PLAYER_RADIUS * math.cos(a),
             cy + PLAYER_RADIUS * math.sin(a)),
            (cx + PLAYER_RADIUS * math.cos(a + 2.4),
             cy + PLAYER_RADIUS * math.sin(a + 2.4)),
            (cx + PLAYER_RADIUS * math.cos(a - 2.4),
             cy + PLAYER_RADIUS * math.sin(a - 2.4)),
        ]
        pygame.draw.polygon(surface, body_color, pts)
        pygame.draw.polygon(surface, C_WHITE, pts, 2)

        # Centre dot
        pygame.draw.circle(surface, C_WHITE, (cx, cy), 4)

        # Direction indicator
        tip_x = cx + int((PLAYER_RADIUS + 8) * math.cos(a))
        tip_y = cy + int((PLAYER_RADIUS + 8) * math.sin(a))
        pygame.draw.line(surface, C_CYAN, (cx, cy), (tip_x, tip_y), 2)
