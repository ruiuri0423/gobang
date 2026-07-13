# Functional Specification — GobangUI (pygame front-end / game driver)

This document is the output of the spec-recovery stage. It describes, in plain language,
what the `GobangUI` block does: how it opens a window, runs the game loop, turns mouse
input into moves for the Gomoku engine, mirrors the engine's state, and draws the board,
stones, and the win indication. It stops at *what the block does*. It says nothing about
hardware, clocks, interfaces, memory organization, or bit widths.

*Derived from: `GobangUI.py` (drives `Gobang.py`). Status: draft, pending the open
questions below.*

---

## 1. Purpose — what this block is for

`GobangUI` is the interactive front-end and driver of a 19×19 Gomoku (five-in-a-row,
"gobang") game. It owns everything the human sees and touches: it opens the display
window, draws the empty board grid, and then runs a continuous game loop that reads mouse
and window events, converts them into moves, asks the game engine (`Gobang`) to apply
those moves, reads the engine's resulting state back each frame, and repaints the screen.

It sits *on top of* the rules engine. The engine (`Gobang.py`) owns the authoritative game
state — the board contents, whose turn it is, whether the game is over, and the winning
line of stones. `GobangUI` owns none of that truth; it holds only a per-frame *mirror* of
it for drawing. The boundary of this block's responsibility is therefore: **presentation
and input translation, not game rules.** It decides *where the user clicked* and *what to
draw*; it does not decide whether a move is legal or whether someone has won — it delegates
those to the engine and trusts the answer.

Two players are supported, PLAYER1 and PLAYER2, and two modes: MANUAL (a human clicks each
move) and AUTO (the engine generates random moves). The UI provides the gesture that
switches MANUAL into AUTO, and the gesture that restarts a finished game.

## 2. Inputs — what goes in

**Interactive inputs (from the human, via pygame):**

- **Mouse button presses.** A `MOUSEBUTTONDOWN` event is the primary command. Which button
  matters: the *left* button (`buttons[0]`) means "place a stone here"; the *right* button
  (`buttons[2]`) means "hand control over to AUTO mode." The event carries the cursor's
  pixel position, retrieved via `pygame.mouse.get_pos()` as a `(px, py)` pair where `px`
  is the horizontal coordinate and `py` the vertical coordinate, each in the range of the
  380-pixel-wide window.
- **The window-close request.** A `QUIT` event (the user closing the window) is an input
  that ends the program.
- **Any event at all, while in AUTO mode.** Once the game is in AUTO mode and in play, the
  UI treats *any* incoming event as the trigger to advance one auto-move (see Behavior);
  the event's type and position are ignored in that path.

**State inputs (read back from the engine each frame — "hidden" inputs not in any
signature):** the UI pulls the engine's authoritative state through the engine's getters
and mirrors it locally. These are genuine inputs to the rendering logic even though they
are not passed as arguments:

- `get_status()` → the current game **phase** (one of IN_GAME / IN_PUT / END_GAME).
- `get_mode()` → the current **mode** (MANUAL / AUTO).
- `get_board()` → the 19×19 **board** array (0 = empty, 1 = PLAYER1's stone, 2 =
  PLAYER2's stone). Read every frame but, notably, *not actually used for drawing* in the
  current code — stones are drawn from the last-move coordinates instead (see Behavior).
- `get_turn_player()` → whose **turn** it now is (used to choose the stone color and the
  win-message text).
- `get_win_serial()` → the **winning line**: the ordered list of five `[row, col]` board
  positions forming the completed five-in-a-row, empty until someone wins.
- The **return value of `put_stone()`**, which yields the coordinates of the move that was
  just applied — consumed to know where to draw the new stone.

**Constant inputs baked into the body:** the window size (380×380), the grid geometry
(19 lines, 20-pixel spacing, 10-pixel margin), the stone radius (8), the player colors
(PLAYER1 = blue `(0,0,255)`, PLAYER2 = green `(0,255,0)`), the winning-line color
`(200,180,255)` and width (5), and the win-text color `(255,128,128)` and font size (50).

## 3. Outputs — what comes out

- **The rendered display.** The only external output a user perceives. Composed of: the
  fixed board grid (drawn once at init), a colored circle for each placed stone, a thick
  colored line drawn through the winning five stones when the game ends, and a
  "Player N win!" text centered on the board at end-game.
- **Moves pushed into the engine.** The other real output of this block is the sequence of
  `put_stone(...)` calls it issues to the engine — the board coordinates the human (or the
  AUTO generator) chose. From the surrounding system's point of view, the stream of moves
  the UI feeds the engine *is* an output of the UI, as much as the pixels are.
- **Mode-change and restart commands to the engine.** A `set_auto()` call (from a
  right-click) and the re-initialization of a new game (from a click on the end-game
  screen) are commands the UI emits that change engine state.
- **Console diagnostics.** Each render of a newly placed stone prints
  `place position: {put_x}, {put_y}, Player is {turn_player}`. This is an incidental
  debug output, not a designed interface.

## 4. Resources — what it needs to hold and to compute

**State it must remember (all live for the lifetime of the running program / the current
game, i.e. persistent across loop iterations, reset on restart):**

- `_running` — a boolean loop-continuation flag; true while the game loop should keep
  spinning, set false on QUIT.
- `_display_surf` — the pygame display surface (the drawable window). Created once at init;
  every draw targets it.
- `_display_font` — the font object used to render the win text. Created once at init.
- `size` / `column` / `row` — the fixed window dimensions (380×380). Constant after init.
- `gobang` — the reference to the single engine instance the UI drives. Lives for the whole
  program.
- **Mirrored engine state**, refreshed each loop iteration and thus transient in value but
  persistent as fields: `game_phase`, `game_mode`, `game_board`, `turn_player`,
  `win_serial`. These are snapshots the render step reads; they exist so rendering does not
  have to re-query the engine mid-frame.
- `put_x`, `put_y` — the board coordinates of the **most recently placed stone**, held from
  the moment a move is applied until it is drawn (and overwritten by the next move).
  Semantically `put_x` is the **column** and `put_y` is the **row** (see Behavior and the
  coordinate-convention open question).

**Work it must do, per frame:** drain and dispatch the pygame event queue (one pass over
all pending events), issue up to a handful of engine getter calls to refresh the mirror,
and issue the drawing calls. Per placed stone: one integer pixel→cell conversion
(`pixel // 20`) for each of two axes, and one circle draw. Per win: one line draw through
two endpoints plus one text render and blit. The board grid (19 horizontal + 19 vertical
lines) is drawn only once, at initialization, not every frame.

## 5. Behavior — what it does

### 5.1 Startup and the board grid (`on_init`)

`on_init` initializes pygame, tells the engine to initialize a fresh game
(`game_init()` — which zeroes the board, randomly picks the starting player, sets MANUAL
mode, and creates an empty phase queue), then seeds the local mirror by reading the
engine's status, mode, board, and turn player. It creates the font and the display surface
(380×380, hardware surface, double-buffered). It then draws the fixed board: 19 vertical
and 19 horizontal white lines, each at pixel offset `10 + 20*i` for `i` in 0..18, spanning
from margin 10 to `dimension − 10`. Finally it marks `_running = True`. Because
re-initialization also happens on restart, `on_init` doubles as the "new game" routine.

### 5.2 The main loop (`on_execute`)

`on_execute` runs `on_init` once, then loops while `_running`: fetch all pending events and
pass each to `on_event`; then run `on_loop` (refresh mirror); then run `on_render` (paint).
When the loop exits it runs `on_cleanup` (quit pygame). This is the classic
init / event / update / render / cleanup game-loop skeleton.

### 5.3 Event handling and the event→move mapping (`on_event`)

For each event, exactly one of these mutually exclusive branches is taken, in priority
order:

1. **Restart on end-game click.** If the event is a `MOUSEBUTTONDOWN` *and* the mirrored
   phase is END_GAME, call `on_init()` — i.e. throw away the finished game and start a new
   one. Any click anywhere on the end-game screen restarts.
2. **AUTO auto-move.** Otherwise, if the mode is AUTO and the phase is IN_GAME, call
   `put_stone()` with no arguments; the engine picks a random empty-or-not cell itself and
   returns the coordinates it used, captured as `self.put_y, self.put_x = put_stone()`.
   Note this branch is guarded only by mode and phase, **not** by event type — so while in
   AUTO play, *every* event (mouse motion, key, etc.) advances one auto-move.
3. **Manual move / mode switch.** Otherwise, if the event is a `MOUSEBUTTONDOWN` and the
   phase is IN_GAME and the mode is MANUAL: read which mouse buttons are pressed. If the
   **left** button is down, read the cursor pixel position and convert it to a board cell
   by integer-dividing each axis by 20 (`x = px // 20`, `y = py // 20`), then apply the
   move with `put_stone(y, x)` and record `self.put_y, self.put_x = y, x`. If the **right**
   button is down instead, call `set_auto()` to switch the game into AUTO mode from here on.
4. **Quit.** Otherwise, if the event is `QUIT`, set `_running = False` to end the loop.

The pixel→cell conversion is a floor to the nearest lower grid index; combined with the
drawing offset `10 + 20*cell`, a click anywhere within a 20-pixel cell snaps the stone onto
that cell's intersection. There is a systematic offset of up to ~10 pixels between the exact
click point and the drawn stone, but it is consistent, so clicking near an intersection
lands on it.

### 5.4 Coordinate convention (the crux)

The UI derives its cell indices from screen pixels as: `x = px // 20` (from the
**horizontal** pixel) and `y = py // 20` (from the **vertical** pixel). So in the UI's own
terms, **`x` is the column and `y` is the row**. It then applies the manual move as
`put_stone(y, x)` — i.e. it passes (row, column) in that order.

The engine's `put_stone(self, x=0, y=0)` names its parameters `x, y`, and indexes the board
as `board[x, y]`. Feeding it `put_stone(row, col)` therefore stores at `board[row, col]` —
the engine's parameter named `x` actually receives the **row**, and its parameter named `y`
receives the **column**. The engine's `win_serial` entries are likewise `[row, col]`.

On the read-back / render side this is kept consistent:
- AUTO: `self.put_y, self.put_x = put_stone()`, and `put_stone` returns `(board_row,
  board_col)`, so `put_y` = row and `put_x` = column — matching the MANUAL assignment.
- Rendering a stone: the circle center is `(geometry(put_x), geometry(put_y))` =
  `(column→horizontal, row→vertical)` — correct, since pygame circle centers are
  `(horizontal, vertical)`.
- Rendering the win line: it uses `win_serial[k][1]` (the column) as the horizontal pixel
  and `win_serial[k][0]` (the row) as the vertical pixel — also correct.

So the *net behavior is self-consistent*: stones and the win line are drawn where the user
clicked. The hazard is purely nominal: the engine's parameters are **named** `(x, y)` but
semantically hold `(row, col)`, and the UI compensates by calling `put_stone(y, x)`. Anyone
who "corrects" the call to `put_stone(x, y)` to match the parameter names would silently
transpose the board. This is recorded as an open question against `Gobang.py`, not asserted
as a live defect, because both files together happen to agree.

### 5.5 State mirroring each frame (`on_loop`)

Every iteration, the UI re-reads the engine's mode, board, turn player, and win serial into
its mirror fields. For the phase it is more careful: it refreshes `game_phase` from
`get_status()` **only while the game is not already END_GAME**. Once END_GAME has been
observed, the phase is latched and no longer re-queried, so the end-game screen persists
until a restart click re-initializes everything.

The engine exposes phase through a **queue**: each applied move enqueues an IN_PUT marker
(and additionally an END_GAME marker if that move wins), and `get_status()` dequeues one
marker per call, returning IN_GAME when the queue is empty. Consequently the UI sees a
short phase sequence after each move — typically IN_GAME (idle) → IN_PUT (one frame, "a
stone was just placed, draw it") → back to IN_GAME, or → END_GAME on a winning move. The
IN_PUT phase is essentially a one-shot "draw the new stone" pulse.

### 5.6 Rendering (`on_render`)

- **IN_PUT phase:** draw the newly placed stone as a filled circle of radius 8 at
  `(geometry(put_x), geometry(put_y))`, colored by `turn_player`: blue for PLAYER1, green
  for PLAYER2. Also print the debug line. Note the drawing is done from the remembered
  last-move coordinates, **not** by scanning `game_board`; the mirrored board is fetched but
  unused for drawing. This means only the just-placed stone is (re)painted each move; earlier
  stones persist on the surface simply because the surface is never cleared.
- **END_GAME phase:** draw a thick (width 5) line in color `(200,180,255)` from the first
  to the last stone of `win_serial` (using column→horizontal, row→vertical as above), then
  render "Player {turn_player.value} win!" in `(255,128,128)` and blit it centered on the
  board.
- **IN_GAME phase:** nothing new is drawn (the loop just spins, waiting for input).
- After any branch, `pygame.display.update()` flips the frame.

### 5.7 Restart

Because there is no board-clearing draw, a restart relies on `on_init` re-drawing the grid
over the old surface. `on_init` redraws the 19×19 white grid, which paints over the previous
game's stones and win overlay, and re-seeds the mirror from the freshly initialized engine.

## Open questions

- **UNCONFIRMED — the (x, y) / (row, col) coordinate convention across the UI/engine
  boundary [related-file: Gobang.py].** The UI names its indices so that `x` = column and
  `y` = row, and calls `put_stone(y, x)`; the engine's `put_stone(self, x, y)` names its
  parameters `(x, y)` but uses them as `board[x, y]` = `board[row, col]`. The two files
  agree today, so the rendered result is correct, but the naming is transposed and fragile:
  a future edit that aligns the call with the parameter names would silently flip the board.
  What is missing is a single documented convention (pick one: either the engine parameters
  should be renamed to `(row, col)`, or the UI should stop swapping). This must be settled
  before the block is trusted or reimplemented.

- **UNCONFIRMED — stone color and win-message name may reflect the wrong player, because the
  engine flips `turn_player` *before* the UI reads it back [related-file: Gobang.py |
  definition: whose color/name should a placed stone show].** In the engine, `put_stone`
  advances `turn_player` to the *other* player immediately after placing the stone (and
  after `win_check`). The UI then mirrors `get_turn_player()` and, at IN_PUT, colors the
  just-placed stone by that (already-advanced) player — so a stone placed by PLAYER1 is
  drawn in PLAYER2's color, and vice versa. Likewise at END_GAME the "Player N win!" text
  names the player whose turn it now is (the non-winner), not the one who just completed
  five in a row. Whether this is intended (color = "next to move") or a defect
  (color/name should = "who just moved") cannot be decided from this file alone; it depends
  on the engine's flip ordering. Resolve with the engine owner; the natural fix lives in the
  engine (flip after rendering) or in the UI (remember the mover before the flip).

- **UNCONFIRMED — AUTO mode advances a move on *every* event, not only on clicks
  [definition: intended AUTO pacing].** The AUTO branch in `on_event` is guarded only by
  mode and phase, so any event (including mouse-motion events, which pygame emits
  continuously) triggers another random `put_stone()`. This makes AUTO play run as fast as
  events arrive, with no per-frame or timed pacing, and the game can race to completion.
  Whether AUTO should place one stone per timer tick / per click / per frame is undefined
  here and should be specified.

- **UNCONFIRMED — the mirrored `game_board` is fetched but never used for drawing.** Stones
  are rendered solely from `put_x`/`put_y` (the last move) and survive on screen only because
  the surface is never cleared between frames. This works for an append-only board but means
  the display is not a true function of `get_board()`. If a later requirement needs the
  display to be reconstructable from board state (e.g. redraw-on-resize, undo), the render
  path would need to iterate `game_board` instead. Flagged so the dependence on
  never-clearing is explicit rather than accidental.

- **UNCONFIRMED — engine `put_stone` bounds/occupancy handling as seen by the UI
  [related-file: Gobang.py].** On an already-occupied cell the engine prints "Position had
  been put" and does **not** place a stone, but it still enqueues nothing and (in MANUAL)
  the UI has already set `put_x/put_y` to that cell and will still advance turn state on the
  next valid move path. The exact UI-visible outcome of clicking an occupied cell (does the
  turn stay with the same player? is a phantom IN_PUT drawn?) should be confirmed against the
  engine's queue behavior. Not a proven UI defect, but the interaction is worth pinning down.
