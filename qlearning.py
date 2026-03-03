"""
qlearning.py
────────────
Shared Q-Learning agent for monster movement decisions.

Design
──────
State space (discrete):
  The relative position of a monster to the player is bucketed into an
  (N_BINS × N_BINS) grid based on angle and distance.
    - angle_bin  : 0..7  (8 directions, each 45°)
    - dist_bin   : 0..3  (4 distance bands: very close / close / medium / far)
  Combined state index = angle_bin * N_DIST + dist_bin
  Total states = 8 × 4 = 32

Action space (discrete):
  8 movement directions (N, NE, E, SE, S, SW, W, NW) → indices 0..7
  Each action maps to a unit direction vector.

Q-table:
  Shape: (N_STATES, N_ACTIONS) = (32, 8)
  Pre-warmed with optimistic initial values so monsters approach the
  player from the very first frame.

Exploration strategy (guided ε-greedy):
  Instead of pure random exploration, the "explore" branch picks a
  direction that is biased toward the player with some noise.  This
  ensures monsters always show aggressive behaviour even when ε is high.

Learning parameters:
  alpha  (learning rate)   = 0.15
  gamma  (discount factor) = 0.90
  epsilon (exploration)    = starts at 0.3, decays to EPSILON_MIN=0.05

Reward signal:
  +1.0  per step alive (survival)
  +5.0  when the monster moves closer to the player than last step
  -2.0  when the monster moves further from the player
  -10.0 when the monster is killed by a bullet (terminal)
  +3.0  when the monster successfully damages the player (contact)

All monster instances share the SAME Q-table so that experience from
every monster contributes to collective learning.  A simple experience
replay buffer (capacity 2000) is maintained; a mini-batch of 32
transitions is sampled each training step to stabilise updates.
"""

import math
import random
import numpy as np
from collections import deque

# ── Hyper-parameters ──────────────────────────────────────────────────────
ALPHA         = 0.15    # learning rate
GAMMA         = 0.90    # discount factor
EPSILON_START = 0.30    # start with modest exploration (not 1.0)
EPSILON_MIN   = 0.05    # minimum exploration rate
EPSILON_DECAY = 0.9995  # multiplied each training step

N_ANGLE   = 8                   # angle bins (0-7, each 45°)
N_DIST    = 4                   # distance bins
N_STATES  = N_ANGLE * N_DIST    # 32
N_ACTIONS = 8                   # 8 movement directions

REPLAY_CAPACITY = 2000
BATCH_SIZE      = 32

# Distance thresholds for bucketing (in world pixels)
DIST_THRESHOLDS = [80, 200, 400]   # <80→0, <200→1, <400→2, else→3

# Action → direction vector mapping (dx, dy)
_RAW_DIRS = [
    ( 0, -1),   # 0: N
    ( 1, -1),   # 1: NE
    ( 1,  0),   # 2: E
    ( 1,  1),   # 3: SE
    ( 0,  1),   # 4: S
    (-1,  1),   # 5: SW
    (-1,  0),   # 6: W
    (-1, -1),   # 7: NW
]
ACTION_DIRS = [
    (dx / math.hypot(dx, dy) if math.hypot(dx, dy) > 0 else dx,
     dy / math.hypot(dx, dy) if math.hypot(dx, dy) > 0 else dy)
    for dx, dy in _RAW_DIRS
]


# ── State encoding ────────────────────────────────────────────────────────
def encode_state(mx: float, my: float, px: float, py: float) -> int:
    """
    Encode the relative position of a monster (mx, my) to the player (px, py)
    as a single integer state index.
    """
    dx = px - mx
    dy = py - my
    dist = math.hypot(dx, dy)

    # Angle bin: 0 = North, clockwise
    angle_rad = math.atan2(dy, dx)          # -π .. π  (0 = East)
    angle_deg = math.degrees(angle_rad) % 360
    # Rotate so that 0° = North
    angle_deg = (angle_deg + 90) % 360
    angle_bin = int(angle_deg / 45) % N_ANGLE

    # Distance bin
    dist_bin = N_DIST - 1
    for i, threshold in enumerate(DIST_THRESHOLDS):
        if dist < threshold:
            dist_bin = i
            break

    return angle_bin * N_DIST + dist_bin


def best_approach_action(mx: float, my: float, px: float, py: float) -> int:
    """
    Return the action index whose direction vector is closest to the
    direct line from the monster toward the player.
    Used for guided exploration so monsters always tend to approach.
    """
    dx = px - mx
    dy = py - my
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return random.randrange(N_ACTIONS)
    nx, ny = dx / dist, dy / dist
    best_a, best_dot = 0, -999.0
    for a, (adx, ady) in enumerate(ACTION_DIRS):
        dot = adx * nx + ady * ny
        if dot > best_dot:
            best_dot = dot
            best_a = a
    return best_a


def _build_initial_qtable() -> np.ndarray:
    """
    Pre-warm the Q-table with optimistic values that favour moving
    toward the player.  For each state (angle_bin, dist_bin), the
    action that directly approaches the player gets a high initial
    Q-value; other actions get lower values.

    This ensures that even before any learning has occurred, the
    greedy policy already produces sensible approach behaviour.
    """
    q = np.zeros((N_STATES, N_ACTIONS), dtype=np.float32)
    for angle_bin in range(N_ANGLE):
        # The player is in the direction corresponding to angle_bin.
        # Compute a unit vector pointing FROM monster TOWARD player.
        # angle_bin 0 = player is North of monster → monster should go North.
        angle_deg = angle_bin * 45.0   # 0=N,45=NE,90=E,...
        # Convert back to standard math angle (East=0, CCW positive)
        math_angle = math.radians(angle_deg - 90)
        toward_px = math.cos(math_angle)
        toward_py = math.sin(math_angle)

        for dist_bin in range(N_DIST):
            state = angle_bin * N_DIST + dist_bin
            for a, (adx, ady) in enumerate(ACTION_DIRS):
                dot = adx * toward_px + ady * toward_py
                # Scale: best direction gets ~20, opposite gets ~0
                q[state, a] = max(0.0, (dot + 1.0) * 10.0)
    return q


# ── Q-Learning Agent (singleton-style, shared across all monsters) ────────
class QLearningAgent:
    """
    Shared tabular Q-Learning agent.
    All Monster instances query and update this single agent so that
    experience is pooled across the entire monster population.
    """

    def __init__(self):
        # Pre-warm Q-table so greedy policy already chases the player
        self.q_table    = _build_initial_qtable()
        self.epsilon    = EPSILON_START
        self.replay     = deque(maxlen=REPLAY_CAPACITY)
        self.step_count = 0
        # Statistics for HUD / debugging
        self.total_updates = 0
        self.avg_q_value   = float(np.mean(np.max(self.q_table, axis=1)))

    # ── Action selection ─────────────────────────────────────────────────
    def select_action(self, state: int,
                      mx: float = 0.0, my: float = 0.0,
                      px: float = 0.0, py: float = 0.0) -> int:
        """
        Guided ε-greedy action selection.

        Explore branch: with probability EXPLORE_RANDOM (20%) pick a
        truly random direction; otherwise pick the direction that most
        directly approaches the player (with a small angular noise of
        ±1 action).  This keeps monsters aggressive during exploration.

        Exploit branch: pick argmax Q(state, ·) as usual.
        """
        if random.random() < self.epsilon:
            # 20% chance: pure random (maintains some unpredictability)
            if random.random() < 0.20:
                return random.randrange(N_ACTIONS)
            # 80% chance: approach player ± small noise
            best = best_approach_action(mx, my, px, py)
            noise = random.choice([-1, 0, 0, 1])   # mostly straight
            return (best + noise) % N_ACTIONS
        return int(np.argmax(self.q_table[state]))

    def action_to_dir(self, action: int):
        """Return (dx, dy) unit vector for the given action index."""
        return ACTION_DIRS[action]

    # ── Experience storage ───────────────────────────────────────────────
    def store(self, state: int, action: int, reward: float,
              next_state: int, done: bool):
        self.replay.append((state, action, reward, next_state, done))

    # ── Training step ────────────────────────────────────────────────────
    def train_step(self):
        """
        Sample a mini-batch from the replay buffer and perform a
        batch Q-table update using the Bellman equation:

            Q(s, a) ← Q(s, a) + α · [ r + γ · max_a' Q(s', a') − Q(s, a) ]
        """
        if len(self.replay) < BATCH_SIZE:
            return

        batch = random.sample(self.replay, BATCH_SIZE)
        for state, action, reward, next_state, done in batch:
            current_q = self.q_table[state, action]
            if done:
                target_q = reward
            else:
                target_q = reward + GAMMA * float(np.max(self.q_table[next_state]))
            self.q_table[state, action] += ALPHA * (target_q - current_q)

        # Decay epsilon
        self.epsilon = max(EPSILON_MIN, self.epsilon * EPSILON_DECAY)
        self.step_count += 1
        self.total_updates += BATCH_SIZE

        # Rolling average Q-value for diagnostics
        self.avg_q_value = float(np.mean(np.max(self.q_table, axis=1)))

    # ── Persistence (optional save/load) ─────────────────────────────────
    def save(self, path: str = "qtable.npy"):
        np.save(path, self.q_table)

    def load(self, path: str = "qtable.npy"):
        try:
            self.q_table = np.load(path)
            self.epsilon = EPSILON_MIN   # exploit learned policy
            print(f"[Q-Learning] Q-table loaded from {path}")
        except FileNotFoundError:
            print(f"[Q-Learning] No saved Q-table found at {path}, starting fresh.")


# ── Global shared agent instance ─────────────────────────────────────────
agent = QLearningAgent()
