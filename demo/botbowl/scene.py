# ruff: noqa: F821
"""Scripted micro-scenarios: a few named players, a few named moves, a turn limit. Started like server.py.

A scene is {"teams": [home, away], "players": {label: [side, role, x, y, [skills]]}, "ball": label or [x, y],
"turns": n}. A move is {"do": kind, "by": label, "at": label or [x, y], "push": "straight"/"left"/"right",
"dice": "six"/"four"/"three"/"one"}.
"""

import json
import sys
import traceback
from copy import deepcopy
from pathlib import Path

here = Path(__file__).resolve().parent
base = (here / "server.py").read_text().replace("\nmain()\n", "\n")
exec(compile(base, "server", "exec"), globals())

from botbowl.core.model import Ball  # noqa: E402
from botbowl.core.table import Skill  # noqa: E402

ORDER = [A.USE_REROLL, A.USE_SKILL, A.DONT_USE_APOTHECARY, A.SELECT_DEFENDER_DOWN, A.SELECT_DEFENDER_STUMBLES,
         A.SELECT_PUSH, A.SELECT_BOTH_DOWN, A.SELECT_ATTACKER_DOWN, A.PUSH, A.FOLLOW_UP, A.SELECT_PLAYER,
         A.SELECT_NONE, A.DONT_USE_BRIBE, A.BLOCK, A.END_PLAYER_TURN]


def build(scene):
    game = new_game(None, 11, scene.get("teams", ["human", "human"]))
    set_dice(None)
    game.clear_board()
    game.state.weather = type(game.state.weather).NICE
    labels = {}
    for label, (side, role, x, y, skills) in scene["players"].items():
        team = game.state.home_team if side == "home" else game.state.away_team
        taken = [p.player_id for p in labels.values()]
        player = next(p for p in team.players if p.role.name == role and p.player_id not in taken)
        player.extra_skills = [Skill[s] for s in skills]
        if player.position is None:
            for box in (game.get_reserves(team), game.get_knocked_out(team)):
                if player in box:
                    box.remove(player)
        game.put(player, game.get_square(x, y))
        labels[label] = player
    game.state.pitch.balls.clear()
    holder = scene["ball"]
    square = labels[holder].position if isinstance(holder, str) else game.get_square(*holder)
    ball = Ball(square, on_ground=True, is_carried=isinstance(holder, str))
    game.state.pitch.balls.append(ball)
    game.set_available_actions()
    return game, labels


def push_choice(game, positions, wanted):
    """Pick the push square straight ahead, or to the left or right of it, as seen by the pusher."""
    proc = game.get_procedure()
    a, b = proc.pusher.position, proc.player.position
    dx, dy = b.x - a.x, b.y - a.y
    ring = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    i = ring.index((dx, dy))
    order = {"straight": [0, -1, 1], "left": [-1, 0, 1], "right": [1, 0, -1]}[wanted]
    for turn in order:
        ox, oy = ring[(i + turn) % 8]
        for square in positions:
            if (square.x - b.x, square.y - b.y) == (ox, oy):
                return square
    return sorted(positions, key=lambda s: (s.y, s.x))[0]


def settle(game, push):
    """Answer the engine's questions until a team has its turn, the game is over or a touchdown was scored."""
    for _ in range(200):
        if game.state.game_over or at_turn(game) or any(r.outcome_type.name == "TOUCHDOWN" for r in game.state.reports):
            return
        choices = {c.action_type: c for c in game.state.available_actions}
        if not choices:
            game.step(Action(A.CONTINUE))
            continue
        kind = next((k for k in ORDER if k in choices), None) or sorted(choices, key=lambda k: k.name)[0]
        choice = choices[kind]
        positions = [p for p in choice.positions if p is not None]
        player = sorted(choice.players, key=lambda p: p.nr)[0] if choice.players else None
        if kind == A.PUSH:
            game.step(Action(kind, position=push_choice(game, positions, push)))
        elif positions:
            game.step(Action(kind, position=sorted(positions, key=lambda s: (s.y, s.x))[0]))
        else:
            game.step(Action(kind, player=player))
    raise Stuck(f"no turn after 200 answers, procedures {game.get_procedure_names()}")


def do_move(game, labels, move):
    kind = move["do"]
    if kind == "end_turn":
        game.step(Action(A.END_TURN))
        return "done"
    player = labels[move["by"]]
    starts = {"block": A.START_BLOCK, "blitz": A.START_BLITZ, "move": A.START_MOVE, "leap": A.START_MOVE,
              "handoff": A.START_HANDOFF, "pass": A.START_PASS, "foul": A.START_FOUL, "throw": A.START_PASS}
    choice = options(game, starts[kind])
    if choice is None or player not in choice.players:
        return "not_possible"
    game.step(Action(starts[kind], player=player))
    at = move.get("at")
    target = None if at is None else labels[at].position if isinstance(at, str) else game.get_square(*at)

    def act(action, square, person=None):
        for _ in range(5):  # a negatrait roll or a re-roll comes first
            found = options(game, action)
            if found or at_turn(game) or not options(game, A.USE_REROLL):
                break
            game.step(Action(A.USE_REROLL))
        found = options(game, action)
        if found is None or (found.positions and square not in found.positions):
            return False
        game.step(Action(action, position=square, player=person))
        return True

    if options(game, A.STAND_UP):
        game.step(Action(A.STAND_UP))
    if kind == "throw":
        mate = labels[move["mate"]]
        done = act(A.PICKUP_TEAM_MATE, mate.position, mate) and act(A.THROW_TEAM_MATE, target)
    else:
        verb = {"block": A.BLOCK, "blitz": A.BLOCK, "move": A.MOVE, "leap": A.LEAP, "handoff": A.HANDOFF,
                "pass": A.PASS, "foul": A.FOUL}[kind]
        done = target is not None and act(verb, target)
    return "done" if done else "started_only"


def rule_checks(game):
    found = invariants(game) if at_turn(game) else []
    for team in game.state.teams:
        for p in team.players:
            if p.position is not None:
                if p.state.stunned and p.state.up:
                    found.append("player_standing_and_stunned")
                if game.state.pitch.board[p.position.y][p.position.x] != p:
                    found.append("two_players_on_one_square")
    for ball in game.state.pitch.balls:
        if ball.position is not None and ball.is_carried and game.get_player_at(ball.position) is None:
            found.append("ball_carried_by_nobody")
    return sorted(set(found))


def look(game, labels, result, events, anomalies):
    players = {}
    for label, p in labels.items():
        if p.position is None:
            players[label] = "off"
        else:
            state = "stunned" if p.state.stunned else "down" if not p.state.up else "used" if p.state.used else "up"
            players[label] = f"{p.position.x}.{p.position.y} {state}" + (" ball" if game.has_ball(p) else "")
    ball = game.get_ball_position()
    return {"result": result, "turn": "home" if at_turn(game) and game.get_procedure().team == game.state.home_team
            else "away" if at_turn(game) else None, "players": players,
            "ball": None if ball is None else f"{ball.x}.{ball.y}", "events": events,
            "score": [t.state.score for t in game.state.teams], "anomalies": anomalies}


def main_scene():
    templates, game, labels, over, turns, limit = {}, None, None, None, 0, 0
    for line in sys.stdin:
        request = json.loads(line)
        try:
            if request["cmd"] == "reset":
                scene = request["scene"]
                key = json.dumps(scene, sort_keys=True)
                if key not in templates:
                    templates[key] = build(scene)
                game, labels = deepcopy(templates[key])
                over, turns, limit = None, 0, scene.get("turns", 3)
                game.enable_forward_model()
                reply = {"ok": True}
            elif over:
                reply = {"result": "over", "why": over}
            else:
                move = request["move"]
                set_dice(move.get("dice", "six"))
                game.rng = np.random.RandomState(1)
                step, before, seen = game.get_step(), snapshot(game), len(game.state.reports)
                team = game.get_procedure().team
                result = do_move(game, labels, move)
                if result != "not_possible":
                    settle(game, move.get("push", "straight"))
                events = [r.outcome_type.name for r in game.state.reports[seen:]]
                anomalies = [] if result == "not_possible" else check_undo(game, step, before) + rule_checks(game)
                reply = look(game, labels, result, events, anomalies)
                if "TOUCHDOWN" in events:
                    over = "touchdown"
                elif game.state.game_over or not at_turn(game):
                    over = "no_turn"
                elif game.get_procedure().team != team:
                    turns += 1
                    over = "turn_limit" if turns >= limit else None
        except Exception as e:
            frame = traceback.extract_tb(e.__traceback__)[-1]
            over = "crash"
            reply = {"result": "crash", "error": f"{type(e).__name__}: {e}"[:300],
                     "where": f"{frame.filename.split('/botbowl/')[-1]}:{frame.lineno}",
                     "traceback": traceback.format_exc()[-1500:], "anomalies": []}
        reply_to.write(json.dumps(reply) + "\n")
        reply_to.flush()


main_scene()
