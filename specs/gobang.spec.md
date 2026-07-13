# Functional Specification — gobang (top level)

Recovered from the gobang Python project by running spec-recovery across the whole repository:
one specification per block (in this folder) plus this top-level spec that ties them together. It describes what the design does and how its blocks connect; it says nothing
about hardware. Questions that could only be answered by looking across blocks were resolved
during convergence and are recorded at the end.

*Derived from: `Gobang.py` (engine) and `GobangUI.py` (front-end). Status: complete — block
specs recovered in parallel, then reconciled.*

---

## 1. Purpose — what the whole design does

This project is a **two-player game of Gomoku (five-in-a-row) on a 19×19 board**, played in a
pygame window. It splits cleanly into a rules **engine** that owns the board and decides moves
and wins, and a **front-end** that shows the board and turns mouse clicks into moves. For a
hardware effort the engine is the target of interest — a board memory, a move-and-turn control
flow, and a five-in-a-row detection kernel — while the front-end is host-side presentation.

## 2. Inputs — what goes in

- **Mouse and window events**, received by the front-end: a left click places a stone at the
  clicked cell, a right click switches to AUTO play, a click after a win restarts, and closing
  the window ends the program.
- **Randomness**, used by the engine in two places: choosing which player moves first, and, in
  AUTO mode, choosing where to play. This is a real input to the behavior even though nothing
  is passed in for it.
- No files, tables, or external data.

## 3. Outputs — what comes out

- **The rendered display**: the grid, each placed stone in its player's colour, and, at the
  end, a line through the winning five and a "Player N win!" banner.
- **The engine's authoritative game state** — the board, whose turn it is, the game phase, and
  the winning line — which the front-end reads back each frame to draw.
- Incidental **console prints** (the placed position, the winning line, error text).

## 4. Resources — what it holds and computes

The engine holds the **persistent game state**: the 19×19 board (empty / player 1 / player 2
per cell), whose turn it is, the mode (manual or auto), the winning line once found, and a
small **event queue** used to signal "a stone was placed" and "the game ended". The front-end
holds only a mirror of that state plus the display surface. The one non-trivial computation is
win detection, which, for each move, walks up to four cells along each of eight directions —
bounded, cheap work proportional to a single move, not the whole board.

## 5. Behavior — what it does

1. **Start** (`game_init`): clear the board, pick a first player at random, set manual mode,
   and arm the phase queue.
2. **Each frame**, the front-end reads the engine's state and, on input, asks the engine to
   act. A manual left click is mapped from pixel to board cell and played; in AUTO mode a move
   is generated randomly.
3. **Placing a stone** (`put_stone`): reject an occupied cell; otherwise write the stone,
   signal "placed", run **win detection** (`win_check`) on the new stone, signal "ended" if it
   completes five in a row, and switch to the other player.
4. **Win detection** (`win_check`): from the new stone, count consecutive stones of the current
   player along each of the four axes (each axis being a pair of opposite directions), stop a
   direction at the first gap or off-board cell, and declare a win when a run reaches five,
   recording the winning line end-to-end.
5. **Render** by phase: draw a newly placed stone, or, at end of game, the winning line and the
   banner.

## The blocks (recovered library)

| Block | Spec | Role |
|---|---|---|
| Game control & board state | `Gobang_GameControl.spec.md` | Board and state; start, place/validate/toggle, mode, queries, phase-event channel. |
| Win detection | `Gobang_WinCheck.spec.md` | Five-in-a-row detection from the last stone across eight directions. |
| Front-end / driver | `GobangUI.spec.md` | pygame window and loop; mouse→move mapping; state mirroring; drawing. |

## How the blocks connect (checked at the seams)

The front-end drives the engine through a small interface: it calls `put_stone` to make a move,
reads the board, turn, phase, and winning line through the getters, and drains the **phase
queue** (one event per `get_status` call) to know when to draw a stone or a win. Inside the
engine, `put_stone` hands the just-placed cell to `win_check`, which writes the winning line
into shared state for the front-end to draw. These hand-offs line up — with two caveats that
only appeared once the blocks were read together, below.

## Open questions (ledger)

Each carries a tag for the stage that will close it and a status; a downstream stage inherits
the entries tagged for it and must close them.

- `reference-defect · open` — **Coordinate convention: self-consistent but transposed in name.**
  The front-end treats `x` as column and `y` as row and calls `put_stone(y, x)`; the engine
  names its parameters `(x, y)` but indexes the board as `[row, col]`. The net effect is correct
  — stones land where they are clicked — but the naming is transposed, so "fixing" the call to
  match the parameter names would silently flip the board. Adopt one documented row/col
  convention before anyone builds against this interface. *(This is the clearest fruit of the
  cross-block pass: each side looks wrong alone, yet together they are consistent.)*
- `behavior · open` — **What does a drawn stone represent?** The engine switches the turn
  immediately after a move, before the front-end reads the state back to draw, so a stone is
  drawn in the *other* player's colour and the end-game banner names the player who did **not**
  win. Decide whether a drawn stone means "who just moved" (then the turn must be latched before
  toggling — the current behavior is a defect) or "who moves next" (then it is intended).
- `reference-defect · open` — **The winning line is never cleared.** `win_check` writes the
  winning line only on a win and leaves it untouched otherwise, so a stale line from a previous
  game can persist until the next win overwrites it.
- `behavior · open` — **The ruleset is "five or more" (freestyle).** A run of six or more also
  wins, with no overline restriction and no enforcement of strict alternation; confirm this is
  the intended Gomoku variant.
- `must-define-for-hardware · open` — **Illegal coordinates are undefined.** `put_stone` does
  not bounds-check; negative indices wrap to the wrong cell and large ones raise and are
  swallowed. Define how an off-board move is handled (reject, error, clamp).
- `behavior · open` — **AUTO mode has no pacing.** An auto move is triggered by *any* event, so
  mouse motion alone floods the engine with moves; decide the intended timing.
- `must-define-for-hardware · open` — **The `put_stone` result conflates outcomes.** A
  successful move, a move onto an occupied cell, and an error all return through the same value
  with no explicit status; a clear move-result signal must be defined for any interface built on
  this.
