# Functional Specification — Gobang Game Control & Board State

This document is the output of the spec-recovery stage. Its job is to say, in plain
language, what a piece of reference software does — clearly enough that someone who has
never seen the code understands the design, and completely enough that the later stages
can build on it. It stops at *what the block does*. It deliberately says nothing about
hardware: no clock, no interface, no memory organization, no bit widths.

*Derived from: `Gobang.py` (class `Gobang`, methods `game_init`, `put_stone`, `set_auto`,
`set_manual`, `get_stone`, `get_mode`, `get_board`, `get_turn_player`, `get_status`,
`get_win_serial`, and the constructor `__init__`). Cross-file references consulted:
`GobangUI.py` (driver) and the sibling method `win_check`. Status: draft, pending the open
questions below.*

---

## 1. Purpose — what this block is for

This block is the **game-control and board-state core** of a Gomoku (five-in-a-row, 19×19)
engine. It owns the authoritative state of a single game — the board, whose turn it is, the
play mode, the record of any winning line, and a channel of game-phase events — and it
exposes the operations that advance and inspect that state. Concretely it is responsible
for: starting a fresh game, placing a stone for the current player (validating the target
cell, committing the move, signalling that a move happened, asking the sibling win-detector
whether the move won, and handing the turn to the other player), switching between manual
and automatic (self-playing) modes, and answering read-only queries about the current
state.

It sits **between the user-interface driver above it and the win-detection block beside
it**. The driver (`GobangUI`) translates mouse clicks into board coordinates, calls this
block to mutate state, and polls this block's getters each frame to render the board. The
sibling `win_check` method is *called by* this block after every committed move but its
internals are specified separately — here we only say that this block invokes it, passes it
the just-placed coordinate, trusts its boolean verdict, and consumes the `win_serial` it
leaves behind.

The boundary of this block's responsibility: **it manages game state and move legality; it
does not decide *whether* five-in-a-row exists (that is `win_check`), and it does not draw
anything or read input devices (that is the driver).** It produces board state and phase
events, not pixels.

## 2. Inputs — what goes in

**Move coordinates (`put_stone(x, y)`, `get_stone(x, y)`).** A pair of integer board
indices in the range 0..18 selecting one intersection of the 19×19 board. Both default to
0 in `put_stone`.

- *Coordinate convention (resolved cross-file).* The parameters are named `x` and `y`, but
  the first parameter is the **board row** and the second is the **board column**. The board
  is a NumPy array indexed `board[first, second]`, i.e. `board[row, col]`. The driver
  computes screen-column `x = pixel_x // 20` and screen-row `y = pixel_y // 20` and then
  calls `put_stone(y, x)` — passing row first, column second. So the naming inside this
  block is misleading: treat the first argument as the row and the second as the column. The
  *meaning* is "which intersection", and the row-major (row, col) order is the convention
  that gives it meaning. This is a candidate confirmed against `GobangUI.py` line 47.

**Hidden input — randomness (`random` module).** Two behaviors draw on a random source that
is not in any signature:
- `game_init` chooses the starting player uniformly between PLAYER1 and PLAYER2.
- `put_stone` in AUTO mode *ignores its arguments* and draws a fresh `(row, col)` uniformly
  from 0..18 × 0..18 for the move. This is a genuine input to the computation (the move
  location) that enters through the RNG rather than the call.

**Hidden input — persistent object state.** Every method reads the block's own retained
state: `put_stone` reads `game_mode` (to branch AUTO vs MANUAL), `board` (to test occupancy),
and `turn_player` (whose stone to place and which value to toggle); the getters return
retained state directly. This state is the block's memory and is described in §4.

**No file or table inputs.** The one constant table in the constructor, `dir_dict` (eight
direction-stepping lambdas), is consumed only by the sibling `win_check`; it is not an input
to any control/state method of this block.

## 3. Outputs — what comes out

**`put_stone` return value.** Returns the `(row, col)` pair that was acted on — the same
order it received (and in AUTO mode, the randomly chosen pair). The driver unpacks it as
`self.put_y, self.put_x = put_stone(...)`, i.e. it takes return[0] as the row and return[1]
as the column, consistent with the row-first convention. *Computed-but-dropped case:* if the
board access raises (see §5), control falls into the `except` branch which prints the
exception and the function **returns `None` implicitly** — the coordinate output is dropped
on that path.

**Board mutation (primary effect).** On a legal move `put_stone` writes the current player's
numeric value (1 or 2) into the chosen board cell. This is the main product of the block; it
is read back via `get_board`.

**Turn hand-off.** After a legal move `put_stone` toggles `turn_player` PLAYER1↔PLAYER2. See
§5 for the important timing relative to win detection.

**Phase-event channel (`game_phase` queue) — the block's event output.** `put_stone`
*enqueues* events describing what just happened: `IN_PUT` after every committed move, and
additionally `END_GAME` when `win_check` reports a win. This queue is an **event channel, not
a snapshot**: events are produced by `put_stone` and consumed one-at-a-time by `get_status`,
which pops the oldest event (FIFO) and returns it, or returns `IN_GAME` when the queue is
empty. Because `get_status` *dequeues*, reading the status is destructive — each enqueued
event is delivered exactly once. A winning move therefore leaves two events queued (`IN_PUT`
then `END_GAME`) which the driver drains over two successive polls.

**Query outputs (read-only getters).**
- `get_stone(row, col)` → the cell value (0 empty, 1 PLAYER1, 2 PLAYER2), returning **0 for
  any off-board coordinate** (its own bounds guard), so callers can treat off-board as empty.
- `get_mode` → current `Gobang_Mode` (AUTO/MANUAL).
- `get_board` → the whole 19×19 board (returned by reference — callers see live state).
- `get_turn_player` → current `Gobang_Player`.
- `get_win_serial` → the list of winning-line coordinates (empty until a win is detected).

**Diagnostic/console outputs (dropped side effects).** `put_stone` prints `'Position had
been put'` on an occupied target, prints the `win_serial` on a win, and prints the exception
text on the error path. These go to stdout and are not returned; they are observability, not
interface.

## 4. Resources — what it needs to hold and to compute

**Persistent game state (lives across calls, reset by `game_init`):**
- **`board`** — a 19×19 grid, one value per intersection: 0 = empty, 1 = PLAYER1's stone,
  2 = PLAYER2's stone. This is the long-lived authoritative game state; every move mutates
  it and it persists for the whole game. (In the reference it is a NumPy float array of
  zeros; the *meaning* is a 361-cell grid of a three-valued occupancy code — the float
  representation is a modelling convenience, not intrinsic.)
- **`turn_player`** — which player moves next (PLAYER1/PLAYER2). Persistent; set to a random
  player by `game_init`; toggled by each legal move.
- **`game_mode`** — MANUAL (coordinates come from the caller) or AUTO (coordinates drawn
  randomly). Persistent; `game_init` sets it to MANUAL; `set_auto`/`set_manual` change it.
- **`win_serial`** — the ordered list of `[row, col]` cells forming the detected winning
  line. Persistent; initialized empty; *written by the sibling `win_check`*, read by
  `get_win_serial` and by the driver to draw the winning line. This block owns the storage
  but not the computation.

**Persistent event channel:**
- **`game_phase`** — a FIFO queue of phase events (`IN_PUT`, `END_GAME`). Persistent as an
  object but its *contents* are transient: events are produced by `put_stone` and consumed
  by `get_status`. Created fresh (empty) by `game_init`. Its depth is small — at most the
  handful of events a single move produces before the driver drains them.

**Constant configuration (present but out of this block's scope):**
- **`dir_dict`** — eight named lambdas, each mapping a centre `(x, y)` to the four cells one
  to four steps away in that direction. Built once in the constructor and never mutated. It
  is used solely by `win_check`; recorded here only because the constructor creates it.

**Uninitialized-until-`game_init` note.** The constructor sets `turn_player`, `game_mode`,
and `game_phase` to `None` and `board` to zeros. Until `game_init` runs, `put_stone` and
`get_status` would fault (e.g. `None.value`, `None.empty()`). `game_init` is the required
setup step; the driver calls it before any play.

**Work performed (per operation, roughly):**
- `put_stone`: one occupancy read, one cell write, one enqueue, one call to `win_check`,
  possibly one more enqueue, one comparison-and-assignment to toggle the player — all O(1)
  aside from the O(1)-per-direction cost inside the sibling `win_check`.
- `get_status`: one emptiness test and at most one dequeue — O(1).
- All other getters/setters: O(1) reads or writes.

## 5. Behavior — what it does

**Starting a game (`game_init`).** Clears the board to all-empty, chooses the starting
player at random (uniform over the two players), sets mode to MANUAL, creates a fresh empty
phase queue, and clears `win_serial`. This is the reset that establishes a well-defined
starting state; it must run before any move.

**Placing a stone (`put_stone(row, col)`).** The step sequence:
1. **Mode branch.** If `game_mode` is AUTO, discard the passed coordinates and draw a fresh
   `(row, col)` uniformly from 0..18 each — the engine plays itself. In MANUAL the passed
   coordinates are used as-is.
2. **Guarded body (wrapped in try/except).** Read `board[row, col]`:
   - **Occupied (value ≠ 0):** print `'Position had been put'` and do nothing else — no
     write, no event, no player toggle. (In AUTO this simply wastes that random draw; the
     next call retries.)
   - **Empty (value == 0):** commit the move — write the current player's value into the
     cell; enqueue `IN_PUT`; call `win_check(row, col)`; if it returns true, enqueue
     `END_GAME` and print the winning line; then **toggle `turn_player`**.
3. **Return** the `(row, col)` acted on. On any exception in the guarded body, print the
   exception and return `None` (see numeric note below).

**Player-toggle timing (precise, and a latent inconsistency).** The toggle happens
*unconditionally after* `win_check`, **including on a winning move**. So immediately after a
game-ending move, `get_turn_player` returns the player who did *not* just win — the turn has
already advanced past the winner. Any consumer that reads `get_turn_player` to name the
winner will read the loser. The driver does exactly this when rendering "Player N win!". This
is a real cross-file behavioral finding (see Open questions); within this block it is simply
recorded that the toggle is not suppressed on a win.

**Win detection is delegated.** This block does not compute the win; it calls the sibling
`win_check`, trusts its boolean, and relies on it to have populated `win_serial`. The
sequencing guarantee this block provides is: `win_check` is called *after* the stone is
already written, so the just-placed cell is part of the board the detector sees, and it is
called *before* the player is toggled, so the detector's notion of "current player" is still
the mover. (`win_check`'s own use of `turn_player.value` therefore refers to the mover — a
dependency this block must preserve even though the internals are out of scope.)

**Mode switches (`set_auto` / `set_manual`).** Each simply sets `game_mode`. They take effect
on the next `put_stone`. Note the driver switches to AUTO on a right-click and thereafter
self-plays.

**Reading a cell (`get_stone(row, col)`).** Bounds-check first: if `row` or `col` is outside
0..18, return 0 (off-board treated as empty); otherwise return the cell value. This guard is
what lets the win-detector walk past the board edge safely.

**Reading status (`get_status`).** If the phase queue is empty, report `IN_GAME`; otherwise
pop and return the oldest queued event. This is the *consuming* read of the event channel:
each `IN_PUT`/`END_GAME` produced by `put_stone` is delivered exactly once, in order. The
driver polls this once per frame, so a single winning move (two events) is observed over two
frames — `IN_PUT` first (draw the stone), `END_GAME` next (draw the winning line).

**Other getters.** `get_mode`, `get_board`, `get_turn_player`, `get_win_serial` return the
corresponding retained state directly, with no computation. `get_board` returns the live
array, so callers observe subsequent mutations.

**Numeric / boundary semantics.**
- Coordinates are integer intersection indices, valid range 0..18 inclusive; AUTO draws are
  inclusive on both ends. The three-valued cell code {0, 1, 2} is the only occupancy
  alphabet.
- `get_stone` is fully bounds-guarded (off-board → 0). `put_stone` is **not** guarded the
  same way: it indexes `board[row, col]` directly inside a try/except. Because the board is
  a NumPy array, a coordinate in the range −19..−1 does **not** raise — NumPy negative
  indexing silently wraps to a cell counted from the far edge, so an out-of-intended-range
  negative coordinate would place a stone on the wrong cell without any error. Only
  magnitudes ≥ 19 (or ≤ −20) raise `IndexError`, which is caught, printed, and yields a
  `None` return. In normal operation the driver derives coordinates from `pixel // 20` on a
  380-pixel window, keeping them in 0..18, so the hazard is latent rather than exercised.

## Open questions

- **[related-file:GobangUI.py] Coordinate naming vs. use.** `put_stone`/`get_stone` name
  their parameters `(x, y)` but the driver calls `put_stone(y, x)` and the board is indexed
  `board[first, second]` as `(row, col)`. The block behaves consistently as **row-first**,
  but the `x`/`y` naming invites the opposite reading. Confirm the intended convention and
  rename for the hardware spec so downstream indexing is unambiguous. *(Resolved as
  row-first from GobangUI.py line 47; flagged because the source naming contradicts it.)*

- **[related-file:GobangUI.py] Winner identity after a winning move.** The player toggle runs
  even on the winning move, so `get_turn_player` after `END_GAME` returns the non-winner, and
  the driver renders `Player {turn_player.value} win!` using that toggled value. Determine the
  intended winner-reporting behavior: should the toggle be suppressed on a win, or should the
  winner be latched (e.g. from `turn_player` *before* toggling, or inferred from the winning
  cell's stored value)? This affects both this block's toggle logic and what the driver reads.

- **[UNCONFIRMED] Out-of-range / negative coordinates in `put_stone`.** There is no explicit
  bounds check before `board[row, col]` in `put_stone`. Negative coordinates in −19..−1 wrap
  silently (wrong cell, no error); larger magnitudes raise and are swallowed, returning
  `None` (which the driver would then fail to unpack). Confirm the required behavior for
  illegal coordinates: reject explicitly (mirroring `get_stone`), clamp, or guarantee the
  caller always supplies in-range values. Needed before this can be trusted as a hardware
  boundary.

- **[UNCONFIRMED] Occupied-cell handling in AUTO mode and the return contract.** On an
  occupied target, `put_stone` makes no move but still returns the coordinate (and in AUTO it
  returns the wasted random draw); on the exception path it returns `None`. Confirm the
  intended return contract — whether callers must distinguish "moved" from "no-op" from
  "error", since the current single `(row, col)`/`None` return conflates them and provides no
  explicit success flag beyond the phase-queue events.

- **[definition:Gomoku rules] "Exactly five" vs. overline, and turn order.** The block
  enforces no Gomoku rule beyond occupancy and delegates line-length detection to
  `win_check`; it also imposes no constraint that players alternate correctly beyond the
  automatic toggle (an external caller could place two stones in a row only by manipulating
  state, not through this API). If the target rule set requires exactly-five (no overline) or
  swap/opening rules, those live in `win_check`/a rules layer, not here — noted so the scope
  split is explicit.
