# ruff: noqa: E501, E731, F821
"""A marker game without a turn limit: a runner with the ball, a team mate who never moves and one orc on a strip.

Every call is a whole home turn, followed by the orc's turn. Every roll succeeds, so the runner can always dodge
away. The orc stands up if it is down, else steps to the best square next to the runner, end zone side first. Requests:
{"cmd": "reset"} and {"cmd": "play", "play": name}. With "--play" as second argument it prints one line per word.
"""

import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
base = (here / "scene.py").read_text().replace("\nmain_scene()\n", "\n")
base = base.replace("here = Path(__file__).resolve().parent", f"here = Path({str(here)!r})")
exec(compile(base, "scene", "exec"), globals())

XS, YS = range(1, 8), range(6, 9)
SCENE = {"teams": ["human", "orc"], "ball": "runner", "players": {
    "runner": ["home", "Catcher", 6, 7, []], "mate": ["home", "Lineman", 4, 6, []], "orc": ["away", "Lineman", 3, 7, []]}}
STEPS = {"forward": (-1, 0), "back": (1, 0), "left": (0, 1), "right": (0, -1)}


def distance(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y))


def finish(game):
    if options(game, A.END_PLAYER_TURN):
        game.step(Action(A.END_PLAYER_TURN))
    settle(game, "straight")


def start(game, player, kind):
    choice = options(game, kind)
    if choice is None or player not in choice.players:
        raise Stuck(f"{kind.name} is not offered: {player.role.name} at {player.position} up={player.state.up} "
                    f"used={player.state.used} stunned={player.state.stunned} {game.get_procedure_names()}")
    game.step(Action(kind, player=player))


def home_call(game, labels, name):
    runner, mate, orc = labels["runner"], labels["mate"], labels["orc"]
    set_dice("six")
    if name == "wait":
        return "done"
    if name == "mate_blocks":
        if not orc.state.up or distance(mate.position, orc.position) != 1:
            return "not_possible"
        dice = game.num_block_dice(mate, orc)
        set_dice("three")  # armour holds; two dice knock down, one pushes
        if dice >= 2:
            BBDie.FixedRolls = Always(BBDieResult.DEFENDER_DOWN)
        start(game, mate, A.START_BLOCK)
        game.step(Action(A.BLOCK, position=orc.position))
        for _ in range(20):  # push straight on and stay
            follow = options(game, A.FOLLOW_UP)
            if follow:
                game.step(Action(A.FOLLOW_UP, position=mate.position))
                break
            push = options(game, A.PUSH)
            if push:
                game.step(Action(A.PUSH, position=push_choice(game, push.positions, "straight")))
                continue
            chosen = next((k for k in ORDER if options(game, k)), None)
            if chosen is None or chosen == A.END_PLAYER_TURN:
                break
            found = options(game, chosen)
            game.step(Action(chosen, position=found.positions[0] if found.positions else None))
        finish(game)
        return "done"
    dx, dy = STEPS[name]
    x, y = runner.position.x + dx, runner.position.y + dy
    if x not in XS or y not in YS or game.get_player_at(game.get_square(x, y)) is not None:
        return "not_possible"
    start(game, runner, A.START_MOVE)
    game.step(Action(A.MOVE, position=game.get_square(x, y)))
    if not any(r.outcome_type.name == "TOUCHDOWN" for r in game.state.reports):
        finish(game)
    return "done"


def orc_turn(game, labels):
    runner, orc = labels["runner"], labels["orc"]
    set_dice("six")
    start(game, orc, A.START_MOVE)
    if not orc.state.up:
        game.step(Action(A.STAND_UP))
    else:
        squares = [game.get_square(orc.position.x + dx, orc.position.y + dy)
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        squares = [s for s in squares if s.x in XS and s.y in YS and game.get_player_at(s) is None]
        rank = lambda s: (distance(s, runner.position) != 1, distance(s, runner.position), s.x,
                          abs(s.y - runner.position.y), s.y)
        offered = options(game, A.MOVE).positions
        squares = sorted((s for s in squares if s in offered), key=rank)
        if squares and rank(squares[0]) < rank(orc.position):
            game.step(Action(A.MOVE, position=squares[0]))
    finish(game)
    if game.get_procedure().team == game.state.away_team and options(game, A.END_TURN):
        game.step(Action(A.END_TURN))
        settle(game, "straight")


def play(game, labels, name):
    home = game.state.home_team
    result = home_call(game, labels, name)
    if result == "not_possible":
        return look(game, labels, result, [], [])
    events = []
    if any(r.outcome_type.name == "TOUCHDOWN" for r in game.state.reports):
        events = ["TOUCHDOWN"]
    else:
        if game.get_procedure().team == home:
            game.step(Action(A.END_TURN))
            settle(game, "straight")
        orc_turn(game, labels)
        if not at_turn(game) or game.get_procedure().team != home:
            raise Stuck(f"no home turn, procedures {game.get_procedure_names()}")
    reply = look(game, labels, result, events, [] if events else rule_checks(game))
    return {k: reply[k] for k in ("result", "players", "events", "anomalies")}


def main_chase():
    template, state = build(SCENE), None
    if "--play" in sys.argv:
        for word in sys.argv[sys.argv.index("--play") + 1:]:
            state = deepcopy(template)
            print(f"# {word}", file=reply_to)
            for name in word.split(","):
                print(f"  {name:12} {json.dumps(play(*state, name))[:400]}", file=reply_to)
        reply_to.flush()
        return
    over = None
    for line in sys.stdin:
        request = json.loads(line)
        try:
            if request["cmd"] == "reset":
                state, over, reply = deepcopy(template), None, {"ok": True}
            elif over:
                reply = {"result": "over", "why": over}
            else:
                reply = play(*state, request["play"])
                over = "touchdown" if "TOUCHDOWN" in reply.get("events", ()) else None
        except Exception as e:
            frame = traceback.extract_tb(e.__traceback__)[-1]
            over = "crash"
            reply = {"result": "crash", "error": f"{type(e).__name__}: {e}"[:300],
                     "where": f"{frame.filename.split('/botbowl/')[-1]}:{frame.lineno}", "anomalies": []}
        reply_to.write(json.dumps(reply) + "\n")
        reply_to.flush()


main_chase()
