"""
monster.py
──────────
All monster and coin classes:
  - Monster   Base class + factory method (Normal / Speedy / Tank)
  - Coin      Gold coin dropped on kill; collected by walking over it

Monster types
─────────────
  Normal  medium size  medium speed  medium HP   ×1 score
  Speedy  small size   high speed    low HP      ×1 score
  Tank    large size   low speed     high HP     ×3 score

Movement AI
───────────
  Each monster uses the shared Q-Learning agent (qlearning.agent) to
  decide its movement direction each frame.  The agent observes the
  monster's discretised relative position to the player (state), selects
  an action (one of 8 directions) via ε-greedy, and the monster moves
  accordingly.  After each step the transition (s, a, r, s', done) is
  stored in the replay buffer.  Training (Q-table update) is triggered
  externally by rules.py every N game steps.

On death, each monster may drop either a Coin or a PowerUp item
(decided by powerup.roll_drop).  The caller (rules.py) handles the
actual drop by calling monster.get_drop() after confirming death.

All draw() methods accept a camera offset (cam_x, cam_y).
"""

import math
import random
import pygame

from constants import (
    MONSTER_DEFS,
    COIN_RADIUS, COIN_LIFETIME, COIN_SCORE,
    C_WHITE, C_BLACK, C_YELLOW, C_GREEN, C_RED, C_HP_BG,
    normalize, lerp_color, draw_circle_alpha,
)
import qlearning as ql


# ───────────────────────────────────────────────
#  Monster
# ───────────────────────────────────────────────
class Monster:
    def __init__(self, x: float, y: float, kind: str, wave: int = 1):
        defn = MONSTER_DEFS[kind]
        self.kind        = kind
        self.x, self.y   = float(x), float(y)
        self.name        = defn["name"]
        self.color       = defn["color"]
        self.radius      = defn["radius"]
        self.base_speed  = defn["base_speed"]
        self.score_mult  = defn["score_mult"]
        self.sides       = defn["sides"]
        self.max_hp      = max(1, int(defn["base_hp"] * (1 + (wave - 1) * 0.2)))
        self.hp          = self.max_hp
        self.alive       = True
        self._flash_timer = 0.0
        self._angle       = random.uniform(0, 360)

        # ── Q-Learning state tracking ──────────────
        # Cached state/action from the previous step, used to compute
        # the reward and store the transition after the next step.
        self._ql_state:  int   = 0
        self._ql_action: int   = 0
        self._ql_prev_dist: float = float("inf")  # distance to player last step
        self._ql_pending: bool = False             # True when a transition is ready

    @staticmethod
    def create(x: float, y: float, wave: int = 1,
               allowed_kinds: list = None) -> "Monster":
        """
        allowed_kinds: list of kind strings that may spawn this stage.
        If None, defaults to legacy wave-based logic.
        Weight table: normal=5, speedy=3, tank=2 (only for unlocked kinds).
        """
        _weights = {"normal": 5, "speedy": 3, "tank": 2}
        if allowed_kinds is None:
            if wave <= 2:
                allowed_kinds = ["normal"]
            elif wave <= 4:
                allowed_kinds = ["normal", "speedy"]
            else:
                allowed_kinds = ["normal", "speedy", "tank"]
        weights = [_weights.get(k, 1) for k in allowed_kinds]
        kind = random.choices(allowed_kinds, weights=weights)[0]
        return Monster(x, y, kind, wave)

    def current_speed(self, elapsed: float = 0) -> float:
        return self.base_speed

    def take_damage(self, dmg: int = 1):
        self.hp -= dmg
        self._flash_timer = 0.1
        if self.hp <= 0:
            self.hp    = 0
            self.alive = False

    def get_drop(self, x: float = None, y: float = None):
        """
        Decide and return the drop for this monster's death.
        Returns a PowerUp instance, a Coin instance, or None.
        """
        from powerup import roll_drop
        dx = x if x is not None else self.x
        dy = y if y is not None else self.y
        pu = roll_drop(self.kind, dx, dy)
        if pu is not None:
            return pu
        return Coin(dx, dy, self.score_mult)

    # ── Q-Learning movement ───────────────────────────────────────────────
    def update(self, px: float, py: float, elapsed: float = 0, dt: float = 0.016):
        """
        Move the monster using the shared Q-Learning agent.

        Each call:
          1. Compute the current state s' (relative position to player).
          2. If a previous transition is pending, compute its reward and
             store (s, a, r, s', done=False) in the replay buffer.
          3. Select the next action a' via ε-greedy from state s'.
          4. Move the monster in the chosen direction.
          5. Cache (s', a') for the next step.
        """
        spd = self.current_speed()

        # Current distance to player
        cur_dist = math.hypot(px - self.x, py - self.y)

        # Encode current state
        cur_state = ql.encode_state(self.x, self.y, px, py)

        # Store previous transition with reward
        if self._ql_pending:
            reward = self._compute_reward(cur_dist)
            ql.agent.store(
                self._ql_state,
                self._ql_action,
                reward,
                cur_state,
                done=False,   # done=True is set externally on death
            )

        # Select action for this step (pass player coords for guided exploration)
        action = ql.agent.select_action(cur_state, self.x, self.y, px, py)
        dx, dy = ql.agent.action_to_dir(action)

        # Move
        self.x += dx * spd * dt * 60
        self.y += dy * spd * dt * 60

        # Cache for next step
        self._ql_state    = cur_state
        self._ql_action   = action
        self._ql_prev_dist = cur_dist
        self._ql_pending  = True

        # Cosmetic rotation
        rot_speed = 4 if self.kind == "speedy" else 1.5
        self._angle += rot_speed * dt * 60
        if self._flash_timer > 0:
            self._flash_timer -= dt

    def _compute_reward(self, new_dist: float) -> float:
        """
        Compute the step reward based on distance change.
          +1.0  survival per step
          +5.0  moved closer to player
          -2.0  moved further from player
        Terminal rewards (+3 contact, -10 death) are added externally.
        """
        reward = 1.0  # survival reward
        if new_dist < self._ql_prev_dist:
            reward += 5.0   # approaching player
        else:
            reward -= 2.0   # moving away
        return reward

    def on_kill(self):
        """
        Call this when the monster is killed by a bullet.
        Stores a terminal transition with a large negative reward.
        """
        if self._ql_pending:
            ql.agent.store(
                self._ql_state,
                self._ql_action,
                -10.0,          # death penalty
                self._ql_state, # next state irrelevant (terminal)
                done=True,
            )
            self._ql_pending = False

    def on_player_hit(self):
        """
        Call this when the monster successfully damages the player.
        Stores a positive reward transition.
        """
        if self._ql_pending:
            ql.agent.store(
                self._ql_state,
                self._ql_action,
                3.0,            # contact reward
                self._ql_state,
                done=False,
            )

    def draw(self, surface, cam_x=0, cam_y=0):
        cx = int(self.x - cam_x)
        cy = int(self.y - cam_y)
        r  = self.radius

        draw_circle_alpha(surface, self.color, (cx, cy), r + 7, 55)

        body_color = C_WHITE if self._flash_timer > 0 else self.color
        pts = []
        for i in range(self.sides):
            a = math.radians(self._angle + i * 360 / self.sides)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        pygame.draw.polygon(surface, body_color, pts)
        pygame.draw.polygon(surface, C_WHITE, pts, 2)

        if self.kind == "tank":
            inner = []
            for i in range(self.sides):
                a = math.radians(self._angle + i * 360 / self.sides + 30)
                inner.append((cx + (r * 0.55) * math.cos(a),
                               cy + (r * 0.55) * math.sin(a)))
            pygame.draw.polygon(surface, self.color, inner, 2)

        if self.kind == "speedy":
            for i in range(3):
                a  = math.radians(self._angle + i * 120 + 180)
                x1 = cx + r * math.cos(math.radians(self._angle + i * 120))
                y1 = cy + r * math.sin(math.radians(self._angle + i * 120))
                x2 = x1 + 14 * math.cos(a)
                y2 = y1 + 14 * math.sin(a)
                pygame.draw.line(surface, (*self.color, 140),
                                 (int(x1), int(y1)), (int(x2), int(y2)), 2)

        if self.hp < self.max_hp:
            bar_w = r * 2
            bar_h = 5
            bx    = cx - r
            by    = cy - r - 10
            pygame.draw.rect(surface, C_HP_BG, (bx, by, bar_w, bar_h),
                             border_radius=2)
            ratio = self.hp / self.max_hp
            fc    = lerp_color(C_RED, C_GREEN, ratio)
            pygame.draw.rect(surface, fc,
                             (bx, by, max(1, int(bar_w * ratio)), bar_h),
                             border_radius=2)

        if self.kind == "tank":
            font = pygame.font.Font(None, 16)
            lbl  = font.render("TANK", True, C_WHITE)
            surface.blit(lbl, (cx - lbl.get_width() // 2, cy - r - 22))


# ───────────────────────────────────────────────
#  Coin
# ───────────────────────────────────────────────
class Coin:
    def __init__(self, x: float, y: float, score_mult: int = 1):
        self.x, self.y  = float(x), float(y)
        self.score_mult = score_mult
        self.alive      = True
        self.lifetime   = COIN_LIFETIME
        self._bob       = random.uniform(0, math.pi * 2)

    @property
    def score_value(self) -> int:
        return COIN_SCORE * self.score_mult

    def update(self, dt: float):
        self.lifetime -= dt
        self._bob     += dt * 3
        if self.lifetime <= 0:
            self.alive = False

    def draw(self, surface, cam_x=0, cam_y=0):
        if not self.alive:
            return
        alpha = 255 if self.lifetime > 2.0 else int(255 * self.lifetime / 2.0)
        bob   = math.sin(self._bob) * 3
        cx    = int(self.x - cam_x)
        cy    = int(self.y - cam_y + bob)

        draw_circle_alpha(surface, C_YELLOW, (cx, cy), COIN_RADIUS + 5, 55)
        draw_circle_alpha(surface, C_YELLOW, (cx, cy), COIN_RADIUS, alpha)
        draw_circle_alpha(surface, C_WHITE,  (cx, cy), COIN_RADIUS - 4, alpha)

        font = pygame.font.Font(None, 16)
        txt  = font.render("$", True, C_BLACK)
        txt.set_alpha(alpha)
        surface.blit(txt, (cx - txt.get_width() // 2,
                           cy - txt.get_height() // 2))

        if self.score_mult > 1:
            mf = pygame.font.Font(None, 14)
            mt = mf.render(f"x{self.score_mult}", True, C_YELLOW)
            mt.set_alpha(alpha)
            surface.blit(mt, (cx + COIN_RADIUS, cy - COIN_RADIUS))
