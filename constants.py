"""
constants.py
────────────
Global constants and shared utility functions.
All other modules import from here to avoid magic numbers.
"""

import math
import pygame

# ═══════════════════════════════════════════════
#  Screen & Frame Rate
# ═══════════════════════════════════════════════
SCREEN_W  = 1024
SCREEN_H  = 768
FPS       = 60
TITLE     = "Shoot & Survive"

# ═══════════════════════════════════════════════
#  World Map
# ═══════════════════════════════════════════════
WORLD_W   = 3200
WORLD_H   = 2400

# ═══════════════════════════════════════════════
#  Mini-map  (bottom-left corner)
# ═══════════════════════════════════════════════
MINIMAP_W      = 200
MINIMAP_H      = 150
MINIMAP_X      = 16
MINIMAP_Y      = SCREEN_H - MINIMAP_H - 16
MINIMAP_SCALE  = MINIMAP_W / WORLD_W

# ═══════════════════════════════════════════════
#  Colour Palette
# ═══════════════════════════════════════════════
C_BG         = (18,  18,  30)
C_GRID       = (30,  30,  50)
C_WHITE      = (255, 255, 255)
C_BLACK      = (0,   0,   0)
C_RED        = (220, 50,  50)
C_GREEN      = (60,  200, 80)
C_BLUE       = (60,  120, 220)
C_YELLOW     = (255, 215, 0)
C_ORANGE     = (255, 140, 0)
C_PURPLE     = (160, 60,  220)
C_CYAN       = (0,   220, 220)
C_GRAY       = (120, 120, 140)
C_DARKGRAY   = (50,  50,  65)
C_HP_BG      = (80,  20,  20)
C_HP_FG      = (220, 50,  50)
C_HP_HIGH    = (60,  200, 80)
C_INVINCIBLE = (100, 200, 255)
C_PINK       = (255, 100, 180)
C_LIME       = (150, 255, 80)
C_TEAL       = (0,   200, 180)
C_GOLD       = (255, 200, 0)
C_BOSS       = (180, 0,   255)   # Boss body colour
C_BOSS_BULLET= (255, 80,  200)   # Boss bullet colour

# ═══════════════════════════════════════════════
#  Player
# ═══════════════════════════════════════════════
PLAYER_SPEED       = 4
PLAYER_RADIUS      = 18
PLAYER_MAX_HP      = 10
INVINCIBLE_TIME    = 1.0

BULLET_SPEED       = 9
BULLET_RADIUS      = 5
BULLET_COOLDOWN    = 0.25
BULLET_DAMAGE      = 1
BULLET_MAX_RANGE   = 900

BULLET_MAX_LEVEL     = 4
BULLET_LEVEL_DAMAGE  = [1, 2, 3, 4]
BULLET_LEVEL_RADIUS  = [5, 6, 7, 9]
BULLET_LEVEL_COLOR   = [
    (0,   220, 220),
    (80,  200, 255),
    (255, 200, 60),
    (255, 80,  80),
]

RAPIDFIRE_COOLDOWN          = 0.10
RAPIDFIRE_DURATION          = 5.0
POWERUP_INVINCIBLE_DURATION = 5.0
POWERUP_INVINCIBLE_SCORE    = 5

# ═══════════════════════════════════════════════
#  Stage / Phase system
# ═══════════════════════════════════════════════
# Stage 1 starts at phase=1.  A Boss appears at the end of each stage.
# After killing the Boss, phase increments and monster speed multiplier increases.
STAGE_SPEED_BONUS = 0.12   # speed multiplier added per completed stage
#   phase 1 → mult = 1.00
#   phase 2 → mult = 1.12
#   phase 3 → mult = 1.24  … etc.

# Boss appears after this many seconds of play within each stage
BOSS_SPAWN_AFTER  = 40.0   # seconds into each stage before Boss spawns

# ═══════════════════════════════════════════════
#  Monsters  (base speeds are for Stage 1 / phase 1)
# ═══════════════════════════════════════════════
MONSTER_SPAWN_MIN_DIST = 380
MONSTER_SPAWN_MAX_DIST = 560
# MONSTER_SPEED_SCALE removed — speed now scales with stage only

MONSTER_DEFS = {
    "normal": {
        "name":       "Normal",
        "color":      C_RED,
        "radius":     20,
        "base_speed": 0.9,    # was 1.2 — slower start
        "base_hp":    3,
        "score_mult": 1,
        "sides":      4,
    },
    "speedy": {
        "name":       "Speedy",
        "color":      C_ORANGE,
        "radius":     13,
        "base_speed": 1.9,    # was 2.4 — slower start
        "base_hp":    1,
        "score_mult": 1,
        "sides":      3,
    },
    "tank": {
        "name":       "Tank",
        "color":      C_PURPLE,
        "radius":     32,
        "base_speed": 0.50,   # was 0.65 — slower start
        "base_hp":    8,
        "score_mult": 3,
        "sides":      6,
    },
}

# ── Power-up drop table ────────────────────────
POWERUP_DROP_TABLE = {
    "normal": [("none", 55), ("bullet_up", 12), ("rapidfire", 12),
               ("heal", 12), ("invincible", 9)],
    "speedy": [("none", 60), ("bullet_up", 10), ("rapidfire", 15),
               ("heal", 10), ("invincible", 5)],
    "tank":   [("none", 40), ("bullet_up", 18), ("rapidfire", 12),
               ("heal", 18), ("invincible", 12)],
}

# ═══════════════════════════════════════════════
#  Boss
# ═══════════════════════════════════════════════
BOSS_RADIUS          = 52     # body radius (px) — largest entity
BOSS_BASE_HP         = 80     # HP at stage 1; scales with stage
BOSS_HP_PER_STAGE    = 30     # extra HP per stage beyond 1
BOSS_BASE_SPEED      = 0.55   # movement speed (px/frame at 60 fps)
BOSS_SPEED_PER_STAGE = 0.08   # extra speed per stage

# Radial bullet burst
BOSS_BULLET_COUNT    = 12     # bullets per burst
BOSS_BULLET_SPEED    = 2.8    # px/frame at 60 fps (slow)
BOSS_BULLET_RADIUS   = 9
BOSS_BULLET_DAMAGE   = 1
BOSS_BULLET_RANGE    = 700    # max travel distance
BOSS_FIRE_INTERVAL   = 2.2    # base seconds between bursts (stage 1)
BOSS_FIRE_INTERVAL_MIN = 0.8  # minimum interval (hard cap)
BOSS_FIRE_REDUCTION  = 0.18   # seconds reduced per stage beyond 1
BOSS_SCORE           = 200    # score awarded on kill (flat)

# ═══════════════════════════════════════════════
#  Coins
# ═══════════════════════════════════════════════
COIN_RADIUS   = 10
COIN_LIFETIME = 8.0
COIN_SCORE    = 10

# ═══════════════════════════════════════════════
#  Power-up items
# ═══════════════════════════════════════════════
POWERUP_RADIUS   = 12
POWERUP_LIFETIME = 10.0

# ═══════════════════════════════════════════════
#  Wave System  (within a stage)
# ═══════════════════════════════════════════════
WAVE_INTERVAL         = 20.0
MONSTER_SPAWN_START   = 2.5   # slightly slower initial spawn
MONSTER_SPAWN_MIN     = 0.50


# ═══════════════════════════════════════════════
#  Utility Functions
# ═══════════════════════════════════════════════

def dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def normalize(dx: float, dy: float):
    d = math.hypot(dx, dy)
    if d == 0:
        return 0.0, 0.0
    return dx / d, dy / d


def lerp_color(c1, c2, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def draw_circle_alpha(surface, color, center, radius: int, alpha: int = 180):
    if radius <= 0:
        return
    s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*color[:3], max(0, min(255, alpha))),
                       (radius, radius), radius)
    surface.blit(s, (center[0] - radius, center[1] - radius))


def load_font(size: int, bold: bool = False) -> pygame.font.Font:
    candidates = [
        "Arial", "Helvetica", "Verdana", "Tahoma",
        "DejaVu Sans", "Liberation Sans",
    ]
    for name in candidates:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            f.render("A", True, (255, 255, 255))
            return f
        except Exception:
            continue
    return pygame.font.Font(None, size)
