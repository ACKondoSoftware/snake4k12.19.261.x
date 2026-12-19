"""
Snake Engine 0.1.1.x
Nokia-style Snake • pygame-ce • 60 FPS • procedural audio

Run:
    pip install pygame-ce
    python snake_engine.py
"""

import pygame
import sys
import array
import math
import random
from collections import deque

# ------------------------------------------------------------
# Config
# ------------------------------------------------------------
WIDTH, HEIGHT   = 640, 720
GRID_W, GRID_H  = 20, 20
CELL            = 28
PLAY_X          = (WIDTH - GRID_W * CELL) // 2
PLAY_Y          = 100
FPS             = 60

# ------------------------------------------------------------
# Init
# ------------------------------------------------------------
pygame.mixer.pre_init(44100, -16, 1, 512)
pygame.init()

try:
    if not pygame.mixer.get_init():
        pygame.mixer.init(44100, -16, 1, 512)
except Exception as e:
    print("Mixer unavailable:", e)

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Snake Engine 0.1.1.x")
clock = pygame.time.Clock()

# ------------------------------------------------------------
# Colors
# ------------------------------------------------------------
BG          = (18, 18, 24)
PLAY_BG     = (26, 30, 38)
GRID_LINE   = (36, 42, 52)
SNAKE_HEAD  = (120, 230, 120)
SNAKE_BODY  = (70, 180, 90)
SNAKE_TAIL  = (40, 130, 60)
FOOD_COLOR  = (240, 90, 90)
TEXT        = (230, 230, 240)
MUTED       = (140, 140, 160)
ACCENT      = (120, 230, 120)
BUTTON_BG   = (30, 40, 34)

# ------------------------------------------------------------
# Fonts
# ------------------------------------------------------------
try:
    font_big   = pygame.font.SysFont("consolas", 56, bold=True)
    font_med   = pygame.font.SysFont("consolas", 28, bold=True)
    font_small = pygame.font.SysFont("consolas", 18)
except Exception:
    font_big   = pygame.font.Font(None, 56)
    font_med   = pygame.font.Font(None, 28)
    font_small = pygame.font.Font(None, 18)

# ------------------------------------------------------------
# Procedural Audio
# ------------------------------------------------------------
def mixer_format(sample_rate=None):
    """Return (rate, channels) the mixer actually opened with.
    SDL may hand back 48000 Hz and/or stereo even after pre_init(44100, mono);
    buffers must match or pitch/length come out wrong."""
    init = pygame.mixer.get_init()
    if not init:
        raise pygame.error("mixer not initialized")
    rate, _size, channels = init
    return (sample_rate or rate), max(1, channels)

def make_tone(freq, duration, volume=0.25, sample_rate=None):
    sample_rate, channels = mixer_format(sample_rate)
    n   = int(sample_rate * duration)
    buf = array.array('h')
    fade = 0.006
    for i in range(n):
        t = i / sample_rate
        if t < fade:
            env = t / fade
        elif t > duration - fade:
            env = max(0.0, (duration - t) / fade)
        else:
            env = 1.0
        s = int(32767 * volume * env * math.sin(2 * math.pi * freq * t))
        for _ in range(channels):
            buf.append(s)
    return pygame.mixer.Sound(buffer=buf.tobytes())

def make_sweep(f1, f2, duration, volume=0.25, sample_rate=None):
    sample_rate, channels = mixer_format(sample_rate)
    n     = int(sample_rate * duration)
    buf   = array.array('h')
    fade  = 0.006
    phase = 0.0
    for i in range(n):
        t = i / sample_rate
        if t < fade:
            env = t / fade
        elif t > duration - fade:
            env = max(0.0, (duration - t) / fade)
        else:
            env = 1.0
        f = f1 + (f2 - f1) * (t / duration)
        phase += 2 * math.pi * f / sample_rate
        s = int(32767 * volume * env * math.sin(phase))
        for _ in range(channels):
            buf.append(s)
    return pygame.mixer.Sound(buffer=buf.tobytes())

sfx = {}

def build_sounds():
    try:
        sfx['eat']   = make_tone(660, 0.08, 0.25)
        sfx['die']   = make_sweep(420, 110, 0.40, 0.30)
        sfx['click'] = make_tone(520, 0.04, 0.18)
        sfx['start'] = make_sweep(380, 820, 0.16, 0.25)
    except Exception as e:
        print("Audio init failed:", e)
        sfx.clear()

def play(name, enabled=True):
    if not enabled:
        return
    s = sfx.get(name)
    if s:
        s.play()

# ------------------------------------------------------------
# Snake (grid logic + visual interpolation)
# ------------------------------------------------------------
class Snake:
    def __init__(self):
        cx, cy = GRID_W // 2, GRID_H // 2
        self.body           = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy)])
        self.direction      = (1, 0)
        self.pending_queue  = deque()
        self.prev_body      = None
        self.move_interval  = 0.14
        self.move_timer     = 0.0
        self.alive          = True

    def set_direction(self, d):
        last = self.pending_queue[-1] if self.pending_queue else self.direction
        # block 180° reversal
        if d[0] == -last[0] and d[1] == -last[1]:
            return
        if d == last:
            return
        if len(self.pending_queue) < 2:
            self.pending_queue.append(d)

    def update(self, dt, food_pos):
        self.move_timer += dt
        if self.move_timer >= self.move_interval:
            self.move_timer -= self.move_interval
            return self._step(food_pos)
        return None

    def _step(self, food_pos):
        self.prev_body = list(self.body)
        if self.pending_queue:
            self.direction = self.pending_queue.popleft()

        hx, hy = self.body[0]
        nx, ny = hx + self.direction[0], hy + self.direction[1]

        if not (0 <= nx < GRID_W and 0 <= ny < GRID_H):
            self.alive = False
            return 'die'

        ate = (nx, ny) == food_pos
        new_body = deque(self.body)
        new_body.appendleft((nx, ny))
        if not ate:
            new_body.pop()

        if (nx, ny) in list(new_body)[1:]:
            self.alive = False
            return 'die'

        self.body = new_body
        if ate:
            self.move_interval = max(0.06, self.move_interval - 0.002)
        return 'eat' if ate else 'move'

    def render_positions(self):
        """Return float grid positions interpolated for smooth 60 FPS rendering."""
        if self.prev_body is None:
            return [(float(x), float(y)) for x, y in self.body]

        if not self.alive:
            t = 1.0
        else:
            t = min(1.0, self.move_timer / self.move_interval) if self.move_interval > 0 else 1.0

        out = []
        for i, (x, y) in enumerate(self.body):
            if i < len(self.prev_body):
                px, py = self.prev_body[i]
            else:
                px, py = x, y
            out.append((px + (x - px) * t, py + (y - py) * t))
        return out

# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------
def grid_to_px(gx, gy):
    return (PLAY_X + gx * CELL + CELL / 2,
            PLAY_Y + gy * CELL + CELL / 2)

# ------------------------------------------------------------
# Game state
# ------------------------------------------------------------
class Game:
    def __init__(self):
        self.state       = 'menu'
        self.snake       = None
        self.food        = None
        self.score       = 0
        self.high_score  = 0
        self.beat_high   = False
        self.difficulty  = 'normal'
        self.menu_index  = 0
        self.sound_on    = True

    def get_menu_items(self):
        return [
            ("Play",                                "play"),
            (f"Difficulty: {self.difficulty.capitalize()}", "difficulty"),
            (f"Sound: {'On' if self.sound_on else 'Off'}",  "sound"),
            ("Quit",                                "quit"),
        ]

    def start_game(self):
        self.snake = Snake()
        if self.difficulty == 'easy':
            self.snake.move_interval = 0.18
        elif self.difficulty == 'hard':
            self.snake.move_interval = 0.09
        else:
            self.snake.move_interval = 0.14
        self.score     = 0
        self.beat_high = False
        self.food      = self.spawn_food()
        self.state     = 'playing'

    def spawn_food(self):
        occupied = set(self.snake.body)
        free = [(x, y) for x in range(GRID_W) for y in range(GRID_H)
                if (x, y) not in occupied]
        if not free:
            return None
        return random.choice(free)

game = Game()

# ------------------------------------------------------------
# Drawing
# ------------------------------------------------------------
def draw_menu():
    screen.fill(BG)

    # animated background dots
    ticks = pygame.time.get_ticks()
    for i in range(0, WIDTH, 40):
        for j in range(0, HEIGHT, 40):
            phase = (i + j + ticks // 30) % 200
            c = 20 + int(10 * math.sin(phase / 10))
            pygame.draw.circle(screen, (c, c, c + 4), (i, j), 1)

    title = font_big.render("SNAKE", True, ACCENT)
    screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 110))

    sub = font_small.render("Engine 0.1.1.x  •  Nokia-style", True, MUTED)
    screen.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 185))

    items = game.get_menu_items()
    start_y = 270
    for i, (label, _) in enumerate(items):
        selected = (i == game.menu_index)
        color    = ACCENT if selected else TEXT
        surf     = font_med.render(label, True, color)
        x        = WIDTH // 2 - surf.get_width() // 2
        y        = start_y + i * 62

        if selected:
            bar = pygame.Rect(x - 36, y - 8,
                              surf.get_width() + 72,
                              surf.get_height() + 16)
            pygame.draw.rect(screen, BUTTON_BG, bar, border_radius=10)
            pygame.draw.rect(screen, ACCENT, bar, width=2, border_radius=10)

        screen.blit(surf, (x, y))

    hint = font_small.render("UP/DOWN  select    ENTER  confirm    ESC  quit",
                             True, MUTED)
    screen.blit(hint, (WIDTH // 2 - hint.get_width() // 2, HEIGHT - 55))


def draw_game():
    screen.fill(BG)

    play_rect = pygame.Rect(PLAY_X, PLAY_Y, GRID_W * CELL, GRID_H * CELL)
    pygame.draw.rect(screen, PLAY_BG, play_rect, border_radius=12)

    # grid
    for x in range(GRID_W + 1):
        px = PLAY_X + x * CELL
        pygame.draw.line(screen, GRID_LINE,
                         (px, PLAY_Y), (px, PLAY_Y + GRID_H * CELL))
    for y in range(GRID_H + 1):
        py = PLAY_Y + y * CELL
        pygame.draw.line(screen, GRID_LINE,
                         (PLAY_X, py), (PLAY_X + GRID_W * CELL, py))

    # HUD
    score_surf = font_med.render(f"SCORE {game.score}", True, TEXT)
    screen.blit(score_surf, (PLAY_X, 34))

    hs_surf = font_small.render(f"BEST {game.high_score}", True, MUTED)
    screen.blit(hs_surf,
                (PLAY_X + GRID_W * CELL - hs_surf.get_width(), 42))

    # food
    if game.food:
        fx, fy = game.food
        pulse  = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 180)
        cx, cy = grid_to_px(fx, fy)
        r      = CELL * (0.26 + 0.07 * pulse)
        pygame.draw.circle(screen, FOOD_COLOR, (int(cx), int(cy)), int(r))
        pygame.draw.circle(screen, (255, 170, 170),
                           (int(cx), int(cy)), max(1, int(r * 0.45)))

    # snake (interpolated)
    positions = game.snake.render_positions()
    n = len(positions)
    for i, (gx, gy) in enumerate(positions):
        cx, cy = grid_to_px(gx, gy)
        if i == 0:
            color = SNAKE_HEAD
            size  = CELL - 2
        else:
            frac = i / max(1, n - 1)
            color = (
                int(SNAKE_BODY[0] * (1 - frac) + SNAKE_TAIL[0] * frac),
                int(SNAKE_BODY[1] * (1 - frac) + SNAKE_TAIL[1] * frac),
                int(SNAKE_BODY[2] * (1 - frac) + SNAKE_TAIL[2] * frac),
            )
            size = CELL - 4
        rect = pygame.Rect(cx - size / 2, cy - size / 2, size, size)
        pygame.draw.rect(screen, color, rect, border_radius=7)

    # eyes
    if n > 0:
        hx, hy = positions[0]
        cx, cy = grid_to_px(hx, hy)
        dx, dy = game.snake.direction
        perp   = (-dy, dx)
        eye_f  = CELL * 0.17
        eye_s  = CELL * 0.16
        for side in (-1, 1):
            ex = cx + dx * eye_f + perp[0] * eye_s * side
            ey = cy + dy * eye_f + perp[1] * eye_s * side
            pygame.draw.circle(screen, (24, 24, 24), (int(ex), int(ey)), 3)
            pygame.draw.circle(screen, (255, 255, 255),
                               (int(ex) - 1, int(ey) - 1), 1)


_overlays = {}

def get_overlay(alpha):
    """Full-screen dim layer, built once per alpha instead of every frame."""
    surf = _overlays.get(alpha)
    if surf is None:
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        surf.fill((0, 0, 0, alpha))
        _overlays[alpha] = surf
    return surf


def draw_game_over():
    screen.blit(get_overlay(175), (0, 0))

    won = game.food is None            # board filled → win, not a death
    go = font_big.render("YOU WIN" if won else "GAME OVER", True,
                         ACCENT if won else FOOD_COLOR)
    screen.blit(go, (WIDTH // 2 - go.get_width() // 2, HEIGHT // 2 - 110))

    sc = font_med.render(f"Score: {game.score}", True, TEXT)
    screen.blit(sc, (WIDTH // 2 - sc.get_width() // 2, HEIGHT // 2 - 30))

    if game.beat_high and game.score > 0:
        nb = font_small.render("NEW BEST!", True, ACCENT)
        screen.blit(nb, (WIDTH // 2 - nb.get_width() // 2, HEIGHT // 2 + 5))

    r1 = font_small.render("ENTER  Play again", True, TEXT)
    r2 = font_small.render("ESC  Main menu", True, MUTED)
    screen.blit(r1, (WIDTH // 2 - r1.get_width() // 2, HEIGHT // 2 + 70))
    screen.blit(r2, (WIDTH // 2 - r2.get_width() // 2, HEIGHT // 2 + 105))


def draw_pause():
    screen.blit(get_overlay(150), (0, 0))

    p = font_big.render("PAUSED", True, ACCENT)
    screen.blit(p, (WIDTH // 2 - p.get_width() // 2, HEIGHT // 2 - 60))

    r1 = font_small.render("ESC  Resume", True, TEXT)
    r2 = font_small.render("Q  Main menu", True, MUTED)
    screen.blit(r1, (WIDTH // 2 - r1.get_width() // 2, HEIGHT // 2 + 20))
    screen.blit(r2, (WIDTH // 2 - r2.get_width() // 2, HEIGHT // 2 + 55))

# ------------------------------------------------------------
# Input
# ------------------------------------------------------------
def handle_key(key):
    if game.state == 'menu':
        items = game.get_menu_items()
        if key in (pygame.K_UP, pygame.K_w):
            game.menu_index = (game.menu_index - 1) % len(items)
            play('click', game.sound_on)
        elif key in (pygame.K_DOWN, pygame.K_s):
            game.menu_index = (game.menu_index + 1) % len(items)
            play('click', game.sound_on)
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            action = items[game.menu_index][1]
            if action == 'sound':
                game.sound_on = not game.sound_on   # toggle first so "On" is audible
            play('start', game.sound_on)
            if action == 'play':
                game.start_game()
            elif action == 'difficulty':
                game.difficulty = {
                    'easy':   'normal',
                    'normal': 'hard',
                    'hard':   'easy',
                }[game.difficulty]
            elif action == 'quit':
                pygame.quit()
                sys.exit()
        elif key == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()

    elif game.state == 'playing':
        if key in (pygame.K_UP, pygame.K_w):
            game.snake.set_direction((0, -1))
        elif key in (pygame.K_DOWN, pygame.K_s):
            game.snake.set_direction((0, 1))
        elif key in (pygame.K_LEFT, pygame.K_a):
            game.snake.set_direction((-1, 0))
        elif key in (pygame.K_RIGHT, pygame.K_d):
            game.snake.set_direction((1, 0))
        elif key in (pygame.K_ESCAPE, pygame.K_p):
            game.state = 'paused'

    elif game.state == 'paused':
        if key in (pygame.K_ESCAPE, pygame.K_p, pygame.K_RETURN):
            game.state = 'playing'
        elif key == pygame.K_q:
            game.state = 'menu'

    elif game.state == 'game_over':
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            game.start_game()
        elif key == pygame.K_ESCAPE:
            game.state = 'menu'

# ------------------------------------------------------------
# Update
# ------------------------------------------------------------
def update_playing(dt):
    result = game.snake.update(dt, game.food)

    if result == 'eat':
        game.score += 1
        play('eat', game.sound_on)
        if game.score > game.high_score:
            game.high_score = game.score
            game.beat_high  = True
        game.food = game.spawn_food()
        if game.food is None:          # board full → win
            game.state = 'game_over'

    elif result == 'die':
        play('die', game.sound_on)
        if game.score > game.high_score:
            game.high_score = game.score
            game.beat_high  = True
        game.state = 'game_over'

# ------------------------------------------------------------
# Main loop
# ------------------------------------------------------------
def main():
    build_sounds()
    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0
        dt = min(dt, 0.05)          # clamp lag spikes

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                handle_key(event.key)

        if game.state == 'playing':
            update_playing(dt)

        if game.state == 'menu':
            draw_menu()
        else:
            draw_game()
            if game.state == 'game_over':
                draw_game_over()
            elif game.state == 'paused':
                draw_pause()

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()