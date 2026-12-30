# BotBowl: a Blood Bowl engine

**Target:** [botbowl](https://github.com/njustesen/botbowl) at commit `3e550bd` (Apache-2.0 for the code, not for the
graphics), used through its Python API with fixed dice. Not bundled. Python 3.11, numpy 1.24.3, Linux.

Each input is a tactic or a named move of the team whose turn it is; the dice are fixed per input. The models show
what follows from any order of these moves, and the harness checks after every step that the board is consistent and
that the forward model can undo and redo the step.

## Models

| model | what the inputs do | states |
|---|---|---|
| `standfirm` | blocks and a blitz next to a player with Stand Firm | 19 |
| `dumpoff` | blocks, a blitz and a foul around a ball carrier with Dump-Off | 15 |
| `leap` | a leap, blocks and a foul | 22 |
| `throw_goblin` | Throw Team-Mate with a Goblin who holds the ball | 24 |
| `surf` | pushes near the sideline | 57 |
| `oneturn` | a one-turn touchdown with blocks and a hand-off | 47 |
| `endzone` | pushes and a strip at the end zone | 105 |
| `chase` | a runner, a team mate and one orc on a strip, without a turn limit | 79 |
| `drive_zone` | two turns of an 11 against 11 drive against a zone defence | 247 |
| `drive_man` | the same drive against man marking | 182 |

The first seven were verified with a larger test budget; `chase` and the two drives were not. `learned_models/` holds
one `.dot` per model. The `botbowl` input mapper (general tactics on a board) has no finished model.

## Findings

All five were seen on the engine. None has been filed from this work.

- **A Thrall stunned by a blood-lust bite can still be activated.** It is offered move, blitz, pass, hand-off and foul,
  and can stand up while still stunned (`repro_stunned.py`).
- **A chain push into a player with Stand Firm raises `AssertionError`** (model `standfirm`). Known upstream as
  [#244](https://github.com/njustesen/botbowl/issues/244).
- **The forward model cannot undo a Throw Team-Mate:** `Game.revert` raises `TypeError` (`repro_skills.py`).
- **A ball carrier thrown off the pitch keeps the ball:** no throw-in and no turnover (`repro_skills.py`).
- **Using Wrestle after picking Both Down raises `AttributeError`** (`repro_wrestle.py`).

## Run

Clone botbowl into `ROOT/src` and make an environment in `ROOT/venv` with its requirements. Scripts run in a `bwrap`
sandbox without network:

    ./run_sandboxed.sh ROOT repro_stunned.py
    ./run_sandboxed.sh ROOT repro_skills.py
    ./run_sandboxed.sh ROOT repro_wrestle.py

The input mappers take `botbowl` (the absolute path of `ROOT`) and `server` (the absolute path of the harness script):

| input mappers | `server` | output mapper |
|---|---|---|
| `standfirm`, `dumpoff`, `leap`, `throw_goblin`, `surf`, `oneturn`, `endzone` | `scene.py` | `scene` |
| `chase` | `chase.py` | `chase` |
| `drive_zone`, `drive_man` | `big.py` | `drive` |
| `botbowl` (also `scenario`, `size`; see `scenarios.json`) | `server.py` | `botbowl` |
