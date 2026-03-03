"""
main.py
───────
Game entry point.

Run from the project directory:
    python main.py

Requirements:
    pip install pygame

Project layout:
    shooter_project/
    ├── main.py         <- Entry point (this file)
    ├── constants.py    <- Global constants and utility functions
    ├── player.py       <- Player, Bullet, Particle, FloatText
    ├── monster.py      <- Monster types (Normal / Speedy / Tank) and Coin
    └── rules.py        <- Game rules, camera, mini-map, HUD, menus
"""

import sys
import pygame

from constants import SCREEN_W, SCREEN_H, FPS, TITLE, load_font
from rules import GameRules


def main():
    pygame.init()
    pygame.display.set_caption(TITLE)
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    clock  = pygame.time.Clock()

    # Three font sizes: large (titles), medium (HUD), small (labels/hints)
    fonts = (
        load_font(52, bold=True),   # font_lg
        load_font(28, bold=True),   # font_md
        load_font(20),              # font_sm
    )

    game = GameRules(screen, fonts)

    while True:
        dt = clock.tick(FPS) / 1000.0
        dt = min(dt, 0.05)   # cap to avoid physics tunnelling on lag spikes

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            game.handle_event(event)

        game.update(dt)
        game.draw()
        pygame.display.flip()


if __name__ == "__main__":
    main()
