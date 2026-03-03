# Extreme Survival

A top-down 2D shooter built with Python and Pygame, featuring an adaptive enemy AI powered by Q-Learning.

![Gameplay Screenshot](/home/ubuntu/screenshot_gameplay.png)

## Features

- **Endless Survival:** Face off against increasingly difficult waves of enemies on a large, scrolling map.
- **Adaptive AI:** Enemies are controlled by a real-time Q-Learning agent that learns and adapts its pursuit strategy as you play. Watch the AI\\'s learning status in the bottom-right corner!
- **Three Monster Types:** Battle against Normal, fast-moving Speedy, and durable Tank monsters.
- **Epic Boss Fights:** At the end of each level, a massive Boss with unique attack patterns will appear.
- **Four Power-ups:** Collect drops to upgrade your bullets, boost your fire rate, heal, or become invincible.
- **Dynamic Progression:** Defeating a boss advances the level, unlocking new monster types and increasing enemy speed.
- **Comprehensive HUD:** Keep track of your health, bullet level, score, time, and active buffs. A minimap provides crucial spatial awareness.

## How to Run

### 1. Prerequisites

- Python 3.8+
- Pygame
- NumPy

### 2. Installation

Install the required libraries using pip:

```bash
pip install pygame numpy
```

### 3. Launching the Game

Navigate to the project directory and run `main.py`:

```bash
python main.py
```

## Controls

| Key | Action |
|:---:|:---|
| **WASD** | Move the player character |
| **Mouse** | Aim (character auto-fires toward the cursor) |
| **P** | Pause / Resume the game |
| **ESC** | Return to the main menu from the pause screen |
| **ENTER** | Start the game from the main menu |

## Project Structure

The project is organized into seven modules for clarity and maintainability:

```
shooter_project/
├── main.py           # Main game loop and entry point
├── rules.py          # Game logic, HUD, camera, collision detection
├── player.py         # Player class, bullet logic, particles
├── monster.py        # Base monster classes and Q-Learning integration
├── boss.py           # Boss enemy logic and attack patterns
├── powerup.py        # Power-up item classes and drop logic
├── qlearning.py      # Q-Learning agent, Q-table, and training logic
└── constants.py      # All game constants (colors, speeds, sizes, etc.)
```
