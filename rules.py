"""
rules.py
────────
Game rules, UI rendering, and the main logic controller.

Stage / Phase system
────────────────────
  stage       : current stage number (starts at 1)
  stage_timer : elapsed seconds within the current stage
  boss        : Boss instance (None when no Boss is active)

  Flow within each stage:
    1. Normal waves spawn every WAVE_INTERVAL seconds.
    2. After BOSS_SPAWN_AFTER seconds, a Boss spawns.
    3. Player must kill the Boss to advance to the next stage.
    4. On Boss death → stage += 1, monster speed multiplier increases,
       all remaining monsters are cleared, a new stage begins.

Monster speed scaling
─────────────────────
  effective_speed = base_speed * speed_mult
  speed_mult = 1.0 + (stage - 1) * STAGE_SPEED_BONUS

Boss HP bar
───────────
  Drawn at the bottom-centre of the screen by Boss.draw_hp_bar().
  The mini-map is shifted up when the Boss bar is visible to avoid overlap.
"""

import math
import random
import pygame

from constants import (
    SCREEN_W, SCREEN_H,
    WORLD_W, WORLD_H,
    MINIMAP_W, MINIMAP_H, MINIMAP_X, MINIMAP_Y,
    PLAYER_RADIUS, BULLET_RADIUS,
    MONSTER_DEFS,
    MONSTER_SPAWN_MIN_DIST, MONSTER_SPAWN_MAX_DIST,
    MONSTER_SPAWN_START, MONSTER_SPAWN_MIN,
    WAVE_INTERVAL,
    BOSS_SPAWN_AFTER, STAGE_SPEED_BONUS,
    BOSS_BULLET_RADIUS, BOSS_BULLET_DAMAGE,
    COIN_RADIUS, COIN_SCORE,
    POWERUP_RADIUS,
    POWERUP_INVINCIBLE_SCORE,
    BULLET_MAX_LEVEL, BULLET_LEVEL_COLOR,
    C_BG, C_GRID, C_WHITE, C_BLACK, C_RED, C_GREEN, C_BLUE,
    C_YELLOW, C_ORANGE, C_CYAN, C_GRAY, C_PURPLE,
    C_HP_BG, C_HP_HIGH, C_INVINCIBLE, C_PINK, C_TEAL, C_LIME, C_GOLD,
    C_BOSS, C_BOSS_BULLET,
    lerp_color, draw_circle_alpha, load_font, dist,
)
from player import (
    Player, Bullet,
    Particle, FloatText,
    spawn_explosion, spawn_coin_pickup,
)
from monster import Monster, Coin
from powerup import PowerUp
from boss import Boss
import qlearning as ql


# ═══════════════════════════════════════════════
#  Camera
# ═══════════════════════════════════════════════
class Camera:
    def __init__(self):
        self.x: float = 0.0
        self.y: float = 0.0

    def update(self, px: float, py: float):
        self.x = max(0, min(WORLD_W - SCREEN_W, px - SCREEN_W / 2))
        self.y = max(0, min(WORLD_H - SCREEN_H, py - SCREEN_H / 2))


# ═══════════════════════════════════════════════
#  Background
# ═══════════════════════════════════════════════
def draw_background(surface, cam_x, cam_y):
    surface.fill(C_BG)
    grid = 80
    ox   = int(-cam_x % grid)
    oy   = int(-cam_y % grid)
    for x in range(ox, SCREEN_W + grid, grid):
        pygame.draw.line(surface, C_GRID, (x, 0), (x, SCREEN_H))
    for y in range(oy, SCREEN_H + grid, grid):
        pygame.draw.line(surface, C_GRID, (0, y), (SCREEN_W, y))
    wall_color = (60, 60, 90)
    wall_w     = 6
    left   = int(0       - cam_x)
    top    = int(0       - cam_y)
    right  = int(WORLD_W - cam_x)
    bottom = int(WORLD_H - cam_y)
    pygame.draw.line(surface, wall_color, (left,  top),    (right, top),    wall_w)
    pygame.draw.line(surface, wall_color, (left,  bottom), (right, bottom), wall_w)
    pygame.draw.line(surface, wall_color, (left,  top),    (left,  bottom), wall_w)
    pygame.draw.line(surface, wall_color, (right, top),    (right, bottom), wall_w)


# ═══════════════════════════════════════════════
#  HUD
# ═══════════════════════════════════════════════
def draw_hud(surface, player: Player, score: int,
             elapsed: float, stage: int,
             kill_count: int, fonts, boss_alive: bool):
    font_lg, font_md, font_sm = fonts

    # ── HP bar (top-left) ─────────────────────
    bar_w, bar_h = 220, 22
    bx, by       = 20, 20

    panel = pygame.Surface((bar_w + 24, 130), pygame.SRCALPHA)
    panel.fill((0, 0, 0, 150))
    surface.blit(panel, (bx - 12, by - 8))

    hp_label = font_sm.render("HP", True, C_WHITE)
    surface.blit(hp_label, (bx, by))

    pygame.draw.rect(surface, C_HP_BG,
                     (bx, by + 20, bar_w, bar_h), border_radius=4)
    hp_ratio  = player.hp / 10
    bar_color = lerp_color(C_RED, C_HP_HIGH, hp_ratio)
    if player.powerup_invincible:
        bar_color = C_PINK
    elif player.damage_invincible:
        bar_color = C_INVINCIBLE
    filled_w = max(0, int(bar_w * hp_ratio))
    if filled_w > 0:
        pygame.draw.rect(surface, bar_color,
                         (bx, by + 20, filled_w, bar_h), border_radius=4)
    pygame.draw.rect(surface, C_WHITE,
                     (bx, by + 20, bar_w, bar_h), 2, border_radius=4)
    hp_txt = font_sm.render(f"{player.hp} / 10", True, C_WHITE)
    surface.blit(hp_txt, (bx + bar_w // 2 - hp_txt.get_width() // 2,
                           by + 22))

    # ── Bullet level (below HP bar, top-left) ────────
    lv_color = BULLET_LEVEL_COLOR[player.bullet_level - 1]
    bl_txt = font_sm.render(
        f"Bullet Lv: {player.bullet_level} / {BULLET_MAX_LEVEL}", True, lv_color)
    surface.blit(bl_txt, (bx, by + 48))

    status_y = by + 70
    if player.powerup_invincible:
        inv = font_sm.render(
            f"INVINCIBLE  {player.powerup_inv_timer:.1f}s", True, C_PINK)
        surface.blit(inv, (bx, status_y))
        status_y += 22
    elif player.damage_invincible:
        inv = font_sm.render(
            f"Invincible  {player.invincible_timer:.1f}s", True, C_INVINCIBLE)
        surface.blit(inv, (bx, status_y))
        status_y += 22
    if player.rapidfire_timer > 0:
        rf = font_sm.render(
            f"Rapid Fire  {player.rapidfire_timer:.1f}s", True, C_TEAL)
        surface.blit(rf, (bx, status_y))

    # ── Level display (top-centre) ────────────────────
    if not boss_alive:
        lv_surf = font_md.render(f"Level  {stage}", True, C_GREEN)
        lx = SCREEN_W // 2 - lv_surf.get_width() // 2
        panel_lv = pygame.Surface((lv_surf.get_width() + 24, lv_surf.get_height() + 12),
                                   pygame.SRCALPHA)
        panel_lv.fill((0, 0, 0, 150))
        surface.blit(panel_lv, (lx - 12, 8))
        surface.blit(lv_surf, (lx, 14))
    else:
        # Boss active: show warning at top-centre instead
        t = pygame.time.get_ticks()
        if (t // 400) % 2 == 0:
            warn = font_md.render("! BOSS ACTIVE !", True, C_BOSS)
            surface.blit(warn, (SCREEN_W // 2 - warn.get_width() // 2, 14))

    # ── Score & Time panel (top-right) ────────────────
    mins = int(elapsed) // 60
    secs = int(elapsed) % 60
    info = [
        (f"Score: {score}",          C_YELLOW),
        (f"Time:  {mins:02d}:{secs:02d}", C_CYAN),
    ]
    panel2 = pygame.Surface((190, len(info) * 30 + 20), pygame.SRCALPHA)
    panel2.fill((0, 0, 0, 150))
    surface.blit(panel2, (SCREEN_W - 205, 10))
    for i, (text, color) in enumerate(info):
        t = font_md.render(text, True, color)
        surface.blit(t, (SCREEN_W - 195, 20 + i * 30))

    # ── Bottom hint ───────────────────────────
    hint = font_sm.render(
        "WASD  Move     Mouse  Aim     Auto-fire active     P  Pause     ESC  Menu",
        True, C_GRAY)
    surface.blit(hint, (SCREEN_W // 2 - hint.get_width() // 2,
                        SCREEN_H - 26))


# ═══════════════════════════════════════════════
#  Mini-map
# ═══════════════════════════════════════════════
def draw_minimap(surface, player: Player, monsters: list,
                 coins: list, powerups: list, boss,
                 cam_x: float, cam_y: float, font_sm,
                 offset_y: int = 0):
    """
    offset_y > 0 shifts the minimap upward (used when Boss bar is visible).
    """
    mx = MINIMAP_X
    my = MINIMAP_Y - offset_y
    mw = MINIMAP_W
    mh = MINIMAP_H

    bg = pygame.Surface((mw + 4, mh + 4), pygame.SRCALPHA)
    bg.fill((0, 0, 0, 180))
    surface.blit(bg, (mx - 2, my - 2))
    pygame.draw.rect(surface, C_GRAY, (mx - 2, my - 2, mw + 4, mh + 4), 1)

    sx = mw / WORLD_W
    sy = mh / WORLD_H

    def to_mm(wx, wy):
        return int(mx + wx * sx), int(my + wy * sy)

    for c in coins:
        if c.alive:
            pygame.draw.circle(surface, C_YELLOW, to_mm(c.x, c.y), 2)
    for p in powerups:
        if p.alive:
            pygame.draw.circle(surface, p.color, to_mm(p.x, p.y), 2)
    for m in monsters:
        if m.alive:
            pygame.draw.circle(surface, MONSTER_DEFS[m.kind]["color"],
                               to_mm(m.x, m.y), 2)
    if boss and boss.alive:
        pygame.draw.circle(surface, C_BOSS, to_mm(boss.x, boss.y), 4)

    px_mm, py_mm = to_mm(player.x, player.y)
    pygame.draw.circle(surface, C_CYAN, (px_mm, py_mm), 3)

    vx1, vy1 = to_mm(cam_x,            cam_y)
    vx2, vy2 = to_mm(cam_x + SCREEN_W, cam_y + SCREEN_H)
    pygame.draw.rect(surface, C_WHITE,
                     (vx1, vy1, max(2, vx2 - vx1), max(2, vy2 - vy1)), 1)

    lbl = font_sm.render("MAP", True, C_GRAY)
    surface.blit(lbl, (mx, my - 18))


# ═══════════════════════════════════════════════
#  Main Menu
# ═══════════════════════════════════════════════
def draw_menu(surface, fonts, high_score: int, best_time: float):
    font_lg, font_md, font_sm = fonts
    draw_background(surface, 0, 0)

    # Title
    title = font_lg.render("Extreme Survival", True, C_CYAN)
    surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 160))
    pygame.draw.line(surface, C_GRAY,
                     (160, 228), (SCREEN_W - 160, 228), 1)

    # Controls
    ctrl_lines = [
        ("WASD", "Move"),
        ("Mouse", "Aim & auto-fire toward cursor"),
        ("P", "Pause"),
        ("ESC", "Return to menu"),
    ]
    y = 252
    for key, desc in ctrl_lines:
        key_surf = font_md.render(f"[ {key} ]", True, C_YELLOW)
        desc_surf = font_sm.render(desc, True, C_WHITE)
        total_w = key_surf.get_width() + 14 + desc_surf.get_width()
        ox = SCREEN_W // 2 - total_w // 2
        surface.blit(key_surf,  (ox, y))
        surface.blit(desc_surf, (ox + key_surf.get_width() + 14,
                                  y + (key_surf.get_height() - desc_surf.get_height()) // 2))
        y += 44

    pygame.draw.line(surface, C_GRAY,
                     (160, y + 8), (SCREEN_W - 160, y + 8), 1)

    if (pygame.time.get_ticks() // 500) % 2 == 0:
        start = font_md.render("Press  ENTER  to Start", True, C_GREEN)
        surface.blit(start,
                     (SCREEN_W // 2 - start.get_width() // 2, y + 26))


# ═══════════════════════════════════════════════
#  Pause / Game Over
# ═══════════════════════════════════════════════
def draw_pause(surface, fonts):
    font_lg, font_md, _ = fonts
    overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 160))
    surface.blit(overlay, (0, 0))
    p = font_lg.render("PAUSED", True, C_WHITE)
    surface.blit(p, (SCREEN_W // 2 - p.get_width() // 2, SCREEN_H // 2 - 60))
    r = font_md.render("P  Resume     ESC  Main Menu", True, C_GRAY)
    surface.blit(r, (SCREEN_W // 2 - r.get_width() // 2, SCREEN_H // 2 + 10))


def draw_game_over(surface, fonts, score, elapsed, stage, kill_count, is_high_score):
    font_lg, font_md, font_sm = fonts
    overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 190))
    surface.blit(overlay, (0, 0))

    title = font_lg.render("GAME  OVER", True, C_RED)
    surface.blit(title, (SCREEN_W // 2 - title.get_width() // 2, 160))

    if is_high_score:
        hs_txt = font_md.render("*  New Record!  *", True, C_YELLOW)
        surface.blit(hs_txt, (SCREEN_W // 2 - hs_txt.get_width() // 2, 230))

    mins = int(elapsed) // 60
    secs = int(elapsed) % 60
    stats = [
        ("Final Score",   f"{score}",              C_YELLOW),
        ("Kills",         f"{kill_count}",          C_ORANGE),
        ("Time Alive",    f"{mins:02d}:{secs:02d}", C_CYAN),
        ("Stage Reached", f"{stage}",               C_GREEN),
    ]
    for i, (label, val, color) in enumerate(stats):
        l_s = font_md.render(f"{label}:", True, C_GRAY)
        v_s = font_md.render(val,         True, color)
        surface.blit(l_s, (SCREEN_W // 2 - 180, 290 + i * 52))
        surface.blit(v_s, (SCREEN_W // 2 + 30,  290 + i * 52))

    if (pygame.time.get_ticks() // 500) % 2 == 0:
        hint = font_md.render(
            "ENTER  Restart     ESC  Main Menu", True, C_WHITE)
        surface.blit(hint, (SCREEN_W // 2 - hint.get_width() // 2, 510))


# ═══════════════════════════════════════════════
#  GameRules
# ═══════════════════════════════════════════════
class GameRules:
    def __init__(self, screen, fonts):
        self.screen = screen
        self.fonts  = fonts
        self.camera = Camera()
        self.high_score: int   = 0
        self.best_time:  float = 0.0
        self.state = "menu"
        self._reset()

    def _reset(self):
        self.player        = Player()
        self.bullets:  list = []
        self.monsters: list = []
        self.coins:    list = []
        self.powerups: list = []
        self.particles:list = []
        self.float_texts: list = []

        # Stage / Boss
        self.stage:        int   = 1
        self.boss:         Boss  = None
        self._boss_spawned: bool = False
        self._stage_timer: float = 0.0   # elapsed seconds in current stage
        self._speed_mult:  float = 1.0   # monster speed multiplier

        # Unlocked monster kinds: starts with only Normal;
        # each boss kill unlocks the next type in order.
        # Once all 3 are unlocked, spawn count increases instead.
        self._unlock_order = ["normal", "speedy", "tank"]
        self._allowed_kinds: list = ["normal"]   # grows with stage
        self._spawn_count_bonus: int = 0          # extra monsters per batch

        self.score:       int   = 0
        self.kill_count:  int   = 0
        self.elapsed:     float = 0.0
        self.wave:        int   = 1
        self._wave_timer: float = 0.0
        self._spawn_timer:float = 0.0
        self._spawn_interval: float = MONSTER_SPAWN_START
        self._is_high_score: bool = False

        # Q-Learning training counter
        self._ql_train_interval: int = 4   # train every N game steps
        self._ql_step_counter:   int = 0

        self.camera.update(self.player.x, self.player.y)

    # ── Stage advance ─────────────────────────
    def _advance_stage(self):
        self.stage        += 1
        self._stage_timer  = 0.0
        self._boss_spawned = False
        self._speed_mult   = 1.0 + (self.stage - 1) * STAGE_SPEED_BONUS
        self.boss          = None

        # Clear all remaining monsters (fresh start for new stage)
        self.monsters.clear()
        self.wave         = 1
        self._wave_timer  = 0.0
        self._spawn_timer = 0.0
        self._spawn_interval = MONSTER_SPAWN_START

        # Unlock next monster type, or increase spawn count if all unlocked
        all_kinds = self._unlock_order
        if len(self._allowed_kinds) < len(all_kinds):
            next_kind = all_kinds[len(self._allowed_kinds)]
            self._allowed_kinds.append(next_kind)
            unlock_msg = f"Level {self.stage}!  {next_kind.upper()} unlocked!"
        else:
            self._spawn_count_bonus += 1
            unlock_msg = f"Level {self.stage}!  More monsters!"

        self.float_texts.append(FloatText(
            self.player.x, self.player.y - 100,
            unlock_msg,
            C_BOSS, self.fonts[0], life=3.0,
        ))

    # ── Spawn helpers ─────────────────────────
    def _spawn_monster(self):
        px, py = self.player.x, self.player.y
        angle  = random.uniform(0, math.pi * 2)
        d      = random.uniform(MONSTER_SPAWN_MIN_DIST, MONSTER_SPAWN_MAX_DIST)
        mx     = max(30, min(WORLD_W - 30, px + math.cos(angle) * d))
        my     = max(30, min(WORLD_H - 30, py + math.sin(angle) * d))
        m      = Monster.create(mx, my, self.wave,
                                allowed_kinds=self._allowed_kinds)
        # Apply stage speed multiplier
        m.base_speed *= self._speed_mult
        self.monsters.append(m)

    def _spawn_boss(self):
        px, py = self.player.x, self.player.y
        angle  = random.uniform(0, math.pi * 2)
        d      = MONSTER_SPAWN_MAX_DIST + 60
        bx     = max(60, min(WORLD_W - 60, px + math.cos(angle) * d))
        by_    = max(60, min(WORLD_H - 60, py + math.sin(angle) * d))
        self.boss = Boss(bx, by_, self.stage)
        self._boss_spawned = True
        self.float_texts.append(FloatText(
            self.player.x, self.player.y - 80,
            "! BOSS INCOMING !", C_BOSS, self.fonts[0], life=3.0,
        ))

    # ── Update ────────────────────────────────
    def update(self, dt: float):
        if self.state != "playing":
            return

        self.elapsed      += dt
        self._wave_timer  += dt
        self._stage_timer += dt
        self._spawn_timer += dt

        # Wave progression (within stage)
        if self._wave_timer >= WAVE_INTERVAL:
            self.wave        += 1
            self._wave_timer  = 0.0
            self._spawn_interval = max(
                MONSTER_SPAWN_MIN,
                MONSTER_SPAWN_START - self.wave * 0.12,
            )
            pass  # wave counter updated silently (no on-screen popup)

        # Boss spawn trigger
        if not self._boss_spawned and self._stage_timer >= BOSS_SPAWN_AFTER:
            self._spawn_boss()

        # Monster spawning — always active, even during Boss fight
        if self._spawn_timer >= self._spawn_interval:
            self._spawn_timer = 0.0
            base_count = 1 + (self.wave - 1) // 3
            count = base_count + self._spawn_count_bonus
            for _ in range(count):
                self._spawn_monster()

        # Player update
        keys       = pygame.key.get_pressed()
        new_bullet = self.player.update(keys, dt,
                                        self.camera.x, self.camera.y)
        if new_bullet:
            self.bullets.append(new_bullet)

        self.camera.update(self.player.x, self.player.y)

        # Update game objects
        for b  in self.bullets:   b.update(dt)
        for m  in self.monsters:  m.update(self.player.x, self.player.y,
                                           self.elapsed, dt)
        for c  in self.coins:     c.update(dt)
        for pu in self.powerups:  pu.update(dt)
        for p  in self.particles: p.update(dt)
        for ft in self.float_texts: ft.update(dt)

        # Boss update
        if self.boss and self.boss.alive:
            self.boss.update(self.player.x, self.player.y, dt)

        # ── Collision: Player bullet vs Monster ──
        for b in self.bullets:
            if not b.alive:
                continue
            for m in self.monsters:
                if not m.alive:
                    continue
                if dist((b.x, b.y), (m.x, m.y)) < m.radius + b.radius:
                    b.alive = False
                    m.take_damage(b.damage)
                    spawn_explosion(self.particles, m.x, m.y, m.color, 8)
                    if not m.alive:
                        self._on_monster_killed(m)
                    break

        # ── Collision: Player bullet vs Boss ─────
        if self.boss and self.boss.alive:
            for b in self.bullets:
                if not b.alive:
                    continue
                if dist((b.x, b.y), (self.boss.x, self.boss.y)) \
                        < self.boss.radius + b.radius:
                    b.alive = False
                    self.boss.take_damage(b.damage)
                    spawn_explosion(self.particles,
                                    self.boss.x, self.boss.y, C_BOSS, 6)
                    if not self.boss.alive:
                        self._on_boss_killed()
                    break

        # ── Collision: Boss bullet vs Player ─────
        if self.boss and self.boss.alive:
            for bb in self.boss._bullets:
                if not bb.alive:
                    continue
                if dist((self.player.x, self.player.y),
                        (bb.x, bb.y)) < PLAYER_RADIUS + bb.radius:
                    bb.alive = False
                    if not self.player.invincible:
                        hit = self.player.take_damage()
                        if hit:
                            spawn_explosion(self.particles,
                                            self.player.x, self.player.y,
                                            C_BOSS_BULLET, 14)
                            self.float_texts.append(FloatText(
                                self.player.x, self.player.y - 34,
                                "-1 HP (Boss)", C_BOSS_BULLET, self.fonts[1],
                            ))

        # ── Collision: Player vs Monster ─────────
        for m in self.monsters:
            if not m.alive:
                continue
            if dist((self.player.x, self.player.y),
                    (m.x, m.y)) < PLAYER_RADIUS + m.radius:
                if self.player.powerup_invincible:
                    m.alive = False
                    gain    = COIN_SCORE * m.score_mult
                    self.score += gain
                    spawn_explosion(self.particles, m.x, m.y, C_PINK, 18)
                    self.float_texts.append(FloatText(
                        m.x, m.y - 24, f"+{gain}", C_PINK, self.fonts[1]))
                elif self.player.damage_invincible:
                    m.alive = False
                    spawn_explosion(self.particles, m.x, m.y, C_INVINCIBLE, 14)
                    self.float_texts.append(FloatText(
                        m.x, m.y - 24, "Invincible!", C_INVINCIBLE, self.fonts[2]))
                else:
                    hit = self.player.take_damage()
                    if hit:
                        m.on_player_hit()   # Q-Learning: reward for contact
                        spawn_explosion(self.particles,
                                        self.player.x, self.player.y, C_RED, 18)
                        self.float_texts.append(FloatText(
                            self.player.x, self.player.y - 34,
                            "-1 HP", C_RED, self.fonts[1]))

        # ── Collision: Player vs Coin ─────────────
        for c in self.coins:
            if not c.alive:
                continue
            if dist((self.player.x, self.player.y),
                    (c.x, c.y)) < PLAYER_RADIUS + COIN_RADIUS + 6:
                c.alive = False
                self.score += c.score_value
                spawn_coin_pickup(self.particles, c.x, c.y)
                self.float_texts.append(FloatText(
                    c.x, c.y - 20,
                    f"+{c.score_value}", C_YELLOW, self.fonts[2]))

        # ── Collision: Player vs PowerUp ──────────
        for pu in self.powerups:
            if not pu.alive:
                continue
            if dist((self.player.x, self.player.y),
                    (pu.x, pu.y)) < PLAYER_RADIUS + POWERUP_RADIUS + 4:
                pu.alive = False
                self._apply_powerup(pu)

        # ── Q-Learning: trigger training step ────────────────────────────
        self._ql_step_counter += 1
        if self._ql_step_counter >= self._ql_train_interval:
            self._ql_step_counter = 0
            ql.agent.train_step()

        # Purge dead objects
        self.bullets     = [b  for b  in self.bullets     if b.alive]
        self.monsters    = [m  for m  in self.monsters     if m.alive]
        self.coins       = [c  for c  in self.coins        if c.alive]
        self.powerups    = [pu for pu in self.powerups     if pu.alive]
        self.particles   = [p  for p  in self.particles    if p.alive]
        self.float_texts = [ft for ft in self.float_texts  if ft.alive]

        # Death check
        if not self.player.alive:
            self._is_high_score = self.score > self.high_score
            if self._is_high_score:
                self.high_score = self.score
            if self.elapsed > self.best_time:
                self.best_time = self.elapsed
            self.state = "gameover"

    # ── Monster killed ────────────────────────
    def _on_monster_killed(self, m: Monster):
        m.on_kill()   # Q-Learning: terminal death penalty
        self.kill_count += 1
        spawn_explosion(self.particles, m.x, m.y, m.color, 22)
        drop = m.get_drop()
        if isinstance(drop, PowerUp):
            self.powerups.append(drop)
        elif drop is not None:
            self.coins.append(drop)
            gain = drop.score_value
            self.score += gain
            self.float_texts.append(FloatText(
                m.x, m.y - 24, f"+{gain}", C_YELLOW, self.fonts[1]))

    # ── Boss killed ───────────────────────────
    def _on_boss_killed(self):
        self.kill_count += 1
        spawn_explosion(self.particles,
                        self.boss.x, self.boss.y, C_BOSS, 50)
        self.score += self.boss.score_value
        self.float_texts.append(FloatText(
            self.boss.x, self.boss.y - 40,
            f"BOSS DOWN! +{self.boss.score_value}",
            C_BOSS, self.fonts[0], life=3.0,
        ))
        # Drop several coins in a scatter
        for _ in range(6):
            ox = random.uniform(-50, 50)
            oy = random.uniform(-50, 50)
            self.coins.append(Coin(self.boss.x + ox, self.boss.y + oy,
                                   score_mult=2))
        # Advance to next stage after a short delay (handled immediately)
        self._advance_stage()

    # ── Apply power-up ────────────────────────
    def _apply_powerup(self, pu: PowerUp):
        p    = self.player
        kind = pu.kind
        if kind == "bullet_up":
            applied = p.apply_bullet_up()
            if applied:
                self.float_texts.append(FloatText(
                    p.x, p.y - 40,
                    f"Bullet Lv {p.bullet_level}!", C_GOLD, self.fonts[1]))
                spawn_explosion(self.particles, pu.x, pu.y, C_GOLD, 14)
            else:
                self.score += COIN_SCORE
                spawn_coin_pickup(self.particles, pu.x, pu.y)
                self.float_texts.append(FloatText(
                    p.x, p.y - 40,
                    f"MAX LV! +{COIN_SCORE}", C_YELLOW, self.fonts[2]))
        elif kind == "rapidfire":
            p.apply_rapidfire()
            self.float_texts.append(FloatText(
                p.x, p.y - 40, "Rapid Fire! 5s", C_TEAL, self.fonts[1]))
            spawn_explosion(self.particles, pu.x, pu.y, C_TEAL, 14)
        elif kind == "heal":
            applied = p.apply_heal()
            if applied:
                self.float_texts.append(FloatText(
                    p.x, p.y - 40, "+1 HP", C_LIME, self.fonts[1]))
                spawn_explosion(self.particles, pu.x, pu.y, C_LIME, 14)
            else:
                self.score += COIN_SCORE
                spawn_coin_pickup(self.particles, pu.x, pu.y)
                self.float_texts.append(FloatText(
                    p.x, p.y - 40,
                    f"Full HP! +{COIN_SCORE}", C_YELLOW, self.fonts[2]))
        elif kind == "invincible":
            p.apply_powerup_invincible()
            self.float_texts.append(FloatText(
                p.x, p.y - 40, "INVINCIBLE! 5s", C_PINK, self.fonts[0]))
            spawn_explosion(self.particles, pu.x, pu.y, C_PINK, 20)

    # ── Q-Learning stats (for HUD overlay) ────
    @property
    def ql_info(self):
        """Return a short string summarising Q-Learning status."""
        return (f"QL  ε={ql.agent.epsilon:.2f}  "
                f"steps={ql.agent.step_count}  "
                f"avgQ={ql.agent.avg_q_value:.2f}")

    # ── Draw ──────────────────────────────────
    def draw(self):
        cam_x = self.camera.x
        cam_y = self.camera.y

        if self.state == "menu":
            draw_menu(self.screen, self.fonts,
                      self.high_score, self.best_time)
            return

        draw_background(self.screen, cam_x, cam_y)

        # World objects (back to front)
        for c  in self.coins:       c.draw(self.screen, cam_x, cam_y)
        for pu in self.powerups:    pu.draw(self.screen, cam_x, cam_y)
        for m  in self.monsters:    m.draw(self.screen, cam_x, cam_y)
        if self.boss:               self.boss.draw(self.screen, cam_x, cam_y)
        for b  in self.bullets:     b.draw(self.screen, cam_x, cam_y)
        for p  in self.particles:   p.draw(self.screen, cam_x, cam_y)
        self.player.draw(self.screen, cam_x, cam_y)
        for ft in self.float_texts: ft.draw(self.screen, cam_x, cam_y)

        # Screen-space UI
        boss_alive = self.boss is not None and self.boss.alive
        draw_hud(self.screen, self.player, self.score,
                 self.elapsed, self.stage,
                 self.kill_count, self.fonts, boss_alive)

        # Q-Learning stats overlay (bottom-right)
        ql_surf = self.fonts[2].render(self.ql_info, True, (120, 220, 120))
        self.screen.blit(ql_surf, (SCREEN_W - ql_surf.get_width() - 12,
                                   SCREEN_H - 46))

        # Boss HP bar at bottom-centre
        if boss_alive:
            Boss.draw_hp_bar(self.screen, self.boss, self.fonts)

        # Mini-map (shift up when Boss bar is visible)
        mm_offset = 70 if boss_alive else 0
        draw_minimap(self.screen, self.player, self.monsters,
                     self.coins, self.powerups, self.boss,
                     cam_x, cam_y, self.fonts[2],
                     offset_y=mm_offset)

        if self.state == "paused":
            draw_pause(self.screen, self.fonts)
        elif self.state == "gameover":
            draw_game_over(
                self.screen, self.fonts,
                self.score, self.elapsed, self.stage,
                self.kill_count, self._is_high_score,
            )

    # ── Event handling ────────────────────────
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if self.state == "menu":
                if event.key == pygame.K_RETURN:
                    self._reset()
                    self.state = "playing"
            elif self.state == "playing":
                if event.key == pygame.K_ESCAPE:
                    self.state = "menu"
                elif event.key == pygame.K_p:
                    self.state = "paused"
            elif self.state == "paused":
                if event.key == pygame.K_p:
                    self.state = "playing"
                elif event.key == pygame.K_ESCAPE:
                    self.state = "menu"
            elif self.state == "gameover":
                if event.key == pygame.K_RETURN:
                    self._reset()
                    self.state = "playing"
                elif event.key == pygame.K_ESCAPE:
                    self.state = "menu"
