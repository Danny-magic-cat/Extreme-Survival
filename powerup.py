"""
powerup.py
──────────
Power-up items that monsters may drop on death.

Four types
──────────
  BulletUpgrade  "bullet_up"   Increases bullet level by 1 (max Lv4).
                               At max level, acts like a coin instead.
                               Taking damage reduces bullet level by 1
                               (but never below Lv1) — handled in rules.py.

  RapidFire      "rapidfire"   Reduces shoot cooldown for 5 s.
                               Picking up again resets the timer.

  Heal           "heal"        Restores 1 HP.
                               At full HP, acts like a coin instead.

  Invincible     "invincible"  Grants 5 s of power-up invincibility.
                               While active, touching a monster destroys
                               it and awards score (unlike damage-invincibility
                               which does NOT award score).
                               Picking up again resets the timer.

All items despawn after POWERUP_LIFETIME seconds if not collected.
They bob up and down and pulse with a glow to attract attention.

draw() accepts (cam_x, cam_y) camera offsets, same as other world objects.
"""

import math
import random
import pygame

from constants import (
    POWERUP_RADIUS, POWERUP_LIFETIME, COIN_SCORE,
    POWERUP_DROP_TABLE,
    C_WHITE, C_BLACK, C_YELLOW, C_GOLD, C_TEAL, C_LIME, C_PINK,
    C_GRAY, C_GREEN,
    draw_circle_alpha,
)

# ── Visual config per type ─────────────────────
_TYPE_CFG = {
    "bullet_up":  {"color": C_GOLD,  "label": "B+",  "glow": (255, 220, 80)},
    "rapidfire":  {"color": C_TEAL,  "label": "RF",  "glow": (0,  230, 210)},
    "heal":       {"color": C_LIME,  "label": "+HP", "glow": (130, 255, 80)},
    "invincible": {"color": C_PINK,  "label": "INV", "glow": (255, 130, 200)},
}


class PowerUp:
    """
    A ground-level pickup item dropped by a monster.

    Attributes
    ──────────
    kind      : "bullet_up" | "rapidfire" | "heal" | "invincible"
    x, y      : world-space position
    alive     : False once collected or expired
    """

    def __init__(self, x: float, y: float, kind: str):
        self.x, self.y  = float(x), float(y)
        self.kind       = kind
        self.alive      = True
        self.lifetime   = POWERUP_LIFETIME
        self._bob       = random.uniform(0, math.pi * 2)
        self._pulse     = random.uniform(0, math.pi * 2)

        cfg = _TYPE_CFG[kind]
        self.color      = cfg["color"]
        self.label      = cfg["label"]
        self.glow_color = cfg["glow"]

    def update(self, dt: float):
        self.lifetime -= dt
        self._bob     += dt * 2.5
        self._pulse   += dt * 4.0
        if self.lifetime <= 0:
            self.alive = False

    def draw(self, surface, cam_x: float = 0, cam_y: float = 0):
        if not self.alive:
            return

        # Fade out during the last 2 seconds
        alpha = 255 if self.lifetime > 2.0 else int(255 * self.lifetime / 2.0)
        bob   = math.sin(self._bob) * 4
        pulse = 0.5 + 0.5 * math.sin(self._pulse)   # 0 → 1

        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y + bob)
        r  = POWERUP_RADIUS

        # Outer glow (pulsing)
        glow_r = r + 6 + int(pulse * 5)
        draw_circle_alpha(surface, self.glow_color, (cx, cy),
                          glow_r, int(70 * pulse))

        # Main circle
        draw_circle_alpha(surface, self.color, (cx, cy), r, alpha)

        # White inner highlight
        draw_circle_alpha(surface, C_WHITE, (cx, cy), r - 4, int(alpha * 0.5))

        # Label text
        font = pygame.font.Font(None, 16)
        txt  = font.render(self.label, True, C_BLACK)
        txt.set_alpha(alpha)
        surface.blit(txt, (cx - txt.get_width() // 2,
                           cy - txt.get_height() // 2))

        # Countdown ring: shrinks as lifetime decreases
        if self.lifetime < POWERUP_LIFETIME:
            ratio = max(0.0, self.lifetime / POWERUP_LIFETIME)
            arc_r = r + 3
            rect  = pygame.Rect(cx - arc_r, cy - arc_r, arc_r * 2, arc_r * 2)
            end_angle = -math.pi / 2 + 2 * math.pi * ratio
            try:
                pygame.draw.arc(surface, (*self.color, alpha),
                                rect, -math.pi / 2, end_angle, 2)
            except Exception:
                pass


# ── Factory: decide what to drop ──────────────
def roll_drop(monster_kind: str, x: float, y: float):
    """
    Roll for a power-up drop based on the monster type's drop table.
    Returns a PowerUp instance, or None if the roll yields no drop.
    """
    table   = POWERUP_DROP_TABLE.get(monster_kind, [("none", 100)])
    kinds   = [k for k, _ in table]
    weights = [w for _, w in table]
    result  = random.choices(kinds, weights=weights, k=1)[0]
    if result == "none":
        return None
    return PowerUp(x, y, result)
