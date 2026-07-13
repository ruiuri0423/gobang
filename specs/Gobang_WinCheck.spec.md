# Functional Specification — Win Detection Kernel (`win_check` + `dir_dict`)

This document is the output of the spec-recovery stage. Its job is to say, in plain
language, what a piece of reference software does — clearly enough that someone who has
never seen the code understands the design, and completely enough that the later stages
can build on it. It stops at *what the block does*. It deliberately says nothing about
hardware: no clock, no interface, no memory organization, no bit widths.

*Derived from: `Gobang.py` (method `win_check(x, y)` and the `dir_dict` direction
lambdas built in `__init__`). Status: draft, pending the open questions below.*

---

## 1. Purpose — what this block is for

This block is the five-in-a-row detector for a 19×19 gobang (Gomoku) game. It runs
immediately after a stone has been placed. Its single question is: *did the move that
was just made complete a line of five stones of the current player?* If so, it reports a
win and records exactly which five (or more) cells form that line so the rest of the
system can end the game and highlight the winning row.

It sits between move placement and game-state management. Upstream, `put_stone` writes
the current player's stone into the board and then calls this block with the coordinates
of that new stone. Downstream, when this block reports a win, `put_stone` pushes an
`END_GAME` phase and the winning line it recorded (`self.win_serial`) is read by the UI
to draw a line across the board (see `GobangUI.py`, which uses the first and last entries
of `win_serial` as the two endpoints).

The boundary of its responsibility is narrow. It does **not** place stones, does not
switch turns, does not decide whose move it is, and does not validate that the cell was
empty — all of that is `put_stone`'s job. It only *reads* board state and *evaluates*
whether the just-placed stone completes a line. Its only lasting effect is recording the
winning line; everything else it computes is internal.

## 2. Inputs — what goes in

**Declared inputs**

- `x`, `y` — the row and column of the stone that was just placed. These are the anchor
  of the search: the block always treats this cell as belonging to the current player and
  as one end of a potential line, and it walks outward from here. They are plain integer
  board indices in the range 0..18.

**Hidden inputs (not in the signature but essential)**

- **Current player** — read from `self.turn_player`, specifically its integer `.value`
  (1 for PLAYER1, 2 for PLAYER2). This is what the block compares each neighboring cell
  against. It is the identity of the player who owns the just-placed stone; the block
  never receives it as an argument but its entire result depends on it. *Meaning:* "which
  player's stones am I trying to line up." The block assumes `self.turn_player` still
  refers to the player who just moved (it is called before the turn is switched).

- **Board contents** — read indirectly, one cell at a time, through `self.get_stone(x, y)`.
  This is the true data input of the block: the 19×19 grid of placed stones, where each
  cell holds 0 (empty), 1 (PLAYER1), or 2 (PLAYER2). The block never reads the board array
  directly; it always goes through `get_stone`, which is a **hidden dependency** with an
  important convention: for any coordinate outside 0..18 it returns 0 rather than raising.
  This means off-board cells read as "empty," which the block treats the same as any
  non-matching cell — so the search naturally stops at the board edge without special-case
  bounds checking. The just-placed stone at `(x, y)` is *not* read back through
  `get_stone`; it is assumed to belong to the current player and is counted directly.

- **Direction table `dir_dict`** — a fixed table of eight direction generators built once
  in `__init__` and used, not modified, here. Each entry maps a name (`up`, `down`,
  `left`, `right`, `up_left`, `up_right`, `down_left`, `down_right`) to a function that,
  given an anchor `(x, y)`, produces the four cells lying 1, 2, 3, and 4 steps away in
  that direction. It is a constant lookup table baked into the object, not runtime input.

## 3. Outputs — what comes out

- **Return value (boolean)** — `True` if the just-placed stone completes a run of five or
  more consecutive stones of the current player along any of the four axes; `False`
  otherwise. This is the primary result and is what the caller branches on to end the game.

- **Winning line `self.win_serial` (side effect)** — written **only when the block returns
  `True`**. It is an ordered list of `[x, y]` coordinate pairs naming the cells of the
  winning line, arranged in spatial order along the line so that its first element and its
  last element are the two extreme ends. (`GobangUI.py` relies on exactly this: it draws
  the winning line from `win_serial[0]` to `win_serial[-1]`.) This is a computed value the
  block hands back through object state rather than through its return value, so it counts
  as a real output. On a `False` result `self.win_serial` is **not** touched, so it retains
  whatever value it held before — see Open Questions.

## 4. Resources — what it needs to hold and to compute

**State it must remember**

- `dir_dict` — persistent for the lifetime of the game object. Eight direction
  descriptors, each yielding four offset cells. Constant after construction; effectively a
  small read-only table.

- `self.win_serial` — persistent across calls (it is object state and is read later by the
  UI). Holds at most the ~5–9 coordinate pairs of the most recent winning line. Overwritten
  only on a win.

**State that lives only within one call (transient)**

- The eight ray coordinate lists (`up`, `down`, … `down_right`), each a pair of parallel
  4-element lists giving the x-coordinates and y-coordinates of the four cells stepping
  outward in that direction. Computed once at entry from the *original* `(x, y)`.
- `orig_pos` — the `[x, y]` of the anchor stone, captured once at entry.
- `dir_packs` — the grouping of the eight rays into four opposite-direction pairs.
- Per-axis working values: `count` (an integer, reset to 1 for each axis) and `serial` (a
  growing list of coordinates for the candidate line, reset to `[orig_pos]` for each axis).

**Work it must do**

- Per call, up to four axes are examined. Each axis walks at most 4 cells in each of two
  directions, so at most 8 `get_stone` reads and 8 comparisons per axis — a worst case of
  ~32 board reads and comparisons per call, plus building coordinate lists. The search
  short-circuits: it stops walking a direction at the first non-matching cell, and stops
  everything the moment a run of five is found. There are no unbounded loops; every bound
  is the fixed constant 4 (a line of five requires the anchor plus four neighbors).

## 5. Behavior — what it does

The block asks, for each of the four axes through the anchor, whether the anchor sits
inside a run of five same-colored stones. The four axes are the four ways a line can pass
through a point: **vertical** (up/down), **horizontal** (left/right), and the **two
diagonals** (up-left/down-right and up-right/down-left).

**Step 1 — build the eight rays.** Using `dir_dict` and the original `(x, y)`, it computes
the four outward cells for each of the eight compass directions. Each ray is ordered
nearest-to-farthest: step 1, then 2, 3, 4. These are computed *up front*, from the
original anchor coordinates, before the walking loops begin. This matters because the
walking loops below reuse the names `x` and `y` as loop variables and thereby overwrite the
method's parameters; because the rays and `orig_pos` were already captured, that reuse does
not corrupt the search. (`orig_pos` also preserves the true anchor for the same reason.)

**Step 2 — pair opposite directions into axes.** The eight rays are grouped into four
pairs: `[up, down]`, `[left, right]`, `[up_left, down_right]`, `[up_right, down_left]`.
Each pair is one axis. Pairing opposite directions is essential: the anchor may sit
anywhere within a winning line — at an end, in the middle, or anywhere between — so both
sides of the axis must be counted together to find the full run.

**Step 3 — evaluate each axis independently.** For a given axis the block starts a fresh
count of 1 (the anchor itself is always counted as one of the player's stones) and a fresh
candidate line `serial` containing just the anchor. It then walks the two directions of the
axis in turn:

- Walking a direction means stepping outward cell by cell (nearest first). For each cell it
  reads the board via `get_stone` and compares to the current player's value.
  - **Match:** increment `count` and add the cell to the candidate line. The moment `count`
    reaches **5**, it records the candidate line into `self.win_serial` and returns `True`.
    Otherwise it keeps walking outward in the same direction.
  - **Mismatch** (a different player's stone, an empty cell, or an off-board cell that
    `get_stone` reports as 0): it stops walking this direction immediately. Because stones
    must be *consecutive*, the first gap ends the run on that side. It then moves on to the
    other direction of the same axis (or, if both are done, the next axis).

- **Ordering of the candidate line.** How a matched cell is added depends on which
  direction of the pair is being walked. The *first* direction of the pair appends matched
  cells to the **end** of the line; the *second* direction inserts matched cells at the
  **front**. Combined with the anchor starting in the middle, this keeps `serial` in true
  spatial order along the axis — running continuously from the far end of the second
  direction, through the anchor, to the far end of the first direction. That is why the
  first and last entries of the recorded line are its two geometric endpoints, which is
  exactly what the UI needs to draw the winning stroke.

**Step 4 — result.** If any axis reaches a count of five, the block has already returned
`True` with the winning line recorded. If all four axes are exhausted without reaching
five, it returns `False` and leaves `self.win_serial` unchanged.

**Numeric / ordering semantics worth stating precisely:**

- The win threshold is tested as `count == 5`, checked after every increment. Because the
  count rises one stone at a time and is tested each step, it necessarily catches the exact
  moment the fifth consecutive stone is seen — so a line of six or more also triggers a win
  (it is detected the instant the fifth is reached). This block implements **five-or-more**
  (freestyle) detection; it does not enforce an exactly-five rule or forbid overlines. See
  Open Questions.
- The anchor stone is trusted, not verified: it is counted as a match without a `get_stone`
  read. Correctness therefore depends on the caller having actually placed the current
  player's stone at `(x, y)` before calling (which `put_stone` does).
- Off-board reads are defined, not undefined: `get_stone` returns 0 outside the board, so
  edges terminate a run cleanly with no special handling here.

## Open questions

- **UNCONFIRMED — five-or-more vs. exactly five (overline handling).** The kernel wins on
  the first run of five and therefore also counts six-in-a-row and longer as a win. This is
  the freestyle/standard Gomoku convention. Whether the intended game is freestyle
  (overlines win) or a Renju-style variant (overlines are not a win, or are forbidden for
  one player) is not settled by this file. This is a *definition* question about the target
  ruleset, not a code defect. [definition: Gomoku overline / exactly-five rule]

- **UNCONFIRMED — stale `win_serial` on a non-winning call.** When the block returns
  `False` it does not clear `self.win_serial`, so a value recorded by an earlier win (or a
  previous game) can persist. Whether any consumer reads `win_serial` before a win occurs
  determines whether this matters; the UI reads it only after an `END_GAME` phase, which
  suggests it is benign in practice, but the contract ("`win_serial` is meaningful only
  after a `True` result") should be stated explicitly. [related-file: GobangUI.py]

- **UNCONFIRMED — meaning of the recorded line for overlines.** For a run longer than five,
  the recorded `serial` may contain more than five cells (the walk continues adding cells
  until `count == 5` triggers a return, but on the second direction cells are prepended
  before the threshold is re-tested). The UI only uses the two endpoints, so this is
  harmless there, but any consumer expecting exactly five coordinates should be aware the
  list length is "five or more." [related-file: GobangUI.py]

- **UNCONFIRMED — coordinate convention (row/col vs. x/y).** This block treats the first
  index as the one varied by up/down and the second by left/right, and stores `[x, y]`
  pairs. `GobangUI.py` reads them back swapped (`geometry(win_serial[i][1],
  win_serial[i][0])`). The pairing is internally consistent, but the naming of which axis
  is "row" and which is "column" is a convention that should be pinned down before this is
  carried into a hardware or interface spec. [related-file: GobangUI.py]
