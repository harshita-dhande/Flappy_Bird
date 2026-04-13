# Antigravity — Modular Flappy Bird Clone

Antigravity is a high-performance, modular Flappy Bird clone built with **Python** and **Pygame**. It features a robust, data-driven architecture, pixel-perfect collision detection, and a multi-layered rendering pipeline with advanced visual effects.

---

## 🚀 Features

- **Data-Driven Configuration**: Tweak physics, colors, difficulty, and visual effects via `config.xml` without touching the code.
- **Advanced Rendering Pipeline**: Uses a three-surface draw stack (Background, Game, UI) to allow for layered effects like screen shake and parallax without affecting the UI.
- **Modular Architecture**: Clean separation of concerns with dedicated classes for `Player`, `PipeManager`, `ParticleSystem`, and `ParallaxBackground`.
- **Frame-Rate Independence**: All movement and physics are calculated using delta time (`dt`), ensuring consistent gameplay across different hardware.
- **Pixel-Perfect Collisions**: Uses Pygame masks to detect collisions between the bird and pipes with absolute precision.
- **Rich Visuals**:
    - **Parallax Starfield**: Multiple layers of stars moving at different speeds.
    - **City Silhouette**: Scrolling cityscapes with randomized windows.
    - **Particle Systems**: Dynamic trail behind the bird and a burst effect upon collision.
    - **Spring Animations**: Smooth "pop" animations for the score display.
    - **Screen Shake**: Intense feedback when the player hits an obstacle.

---

## 🛠️ Project Structure

- **`main.py`**: The entry point. Manages the game loop, state transitions (Start, Playing, Dead), three-surface compositing, and UI rendering.
- **`entities.py`**: Contains core game objects:
  - `Player`: Handles bird physics, rotation-by-velocity, and wing animations.
  - `PipeManager`: Manages pipe spawning, movement, and collision checks.
  - `ParticleSystem`: Manages trail and burst particles.
- **`utils.py`**: Helper functions for XML parsing, color manipulation (`hex_to_rgb`, `lerp_color`), and the parallax background logic.
- **`config.xml`**: Centralized configuration for the entire game.

---

## 🎨 Configuration (`config.xml`)

You can modify almost every aspect of the game by editing `config.xml`. Key parameters include:

- **Physics**: `gravity`, `jump_strength`, `terminal_velocity`, `pipe_speed`.
- **Difficulty**: `pipe_gap`, `spawn_rate_ms`, `pipe_width`.
- **Colors**: Full control over Player, Obstacle, Background, UI, and Ground colors using HEX codes.
- **Particles**: Adjust the count, lifetime, and speed of trail and burst particles.
- **Parallax**: Configure the number of layers, their speeds, and star counts.

---

## 🎮 How to Play

1. **Install Pygame**: `pip install pygame`
2. **Launch the Game**: `python main.py`
3. **Controls**:
   - `SPACE` / `UP` / `W` / `MOUSE CLICK`: Jump / Start Game.
   - `ESC`: Quit Game.

---

## 🔧 Installation

```bash
# Clone the repository
git clone <repository-url>

# Navigate to the project directory
cd "Flappy Bird"

# Install dependencies (ensure Python 3.x is installed)
pip install pygame

# Run the project
python main.py
```

---

## 📝 License

This project is open-source and available under the MIT License.
