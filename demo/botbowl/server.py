# ruff: noqa: B905, E501, E731
"""Run one botbowl game and take tactics as JSON lines on stdin. Started sandboxed by botbowl_adapter.py."""

import json
import sys
import traceback
from copy import deepcopy

sys.path.insert(0, sys.argv[1])
reply_to, sys.stdout = sys.stdout, sys.stderr  # the engine prints warnings

import numpy as np  # noqa: E402
from botbowl.core.game import Game  # noqa: E402
from botbowl.core.load import load_config, load_rule_set, load_team_by_filename  # noqa: E402
from botbowl.core.model import D6, Action, Agent, BBDie  # noqa: E402
from botbowl.core.procedure import Turn  # noqa: E402
from botbowl.core.table import ActionType as A  # noqa: E402
from botbowl.core.table import BBDieResult  # noqa: E402

DICE = {"six": (6, BBDieResult.DEFENDER_DOWN), "four": (4, BBDieResult.BOTH_DOWN),
        "three": (3, BBDieResult.PUSH), "one": (1, BBDieResult.ATTACKER_DOWN)}
DEFAULTS = [A.USE_REROLL, A.DONT_USE_APOTHECARY, A.SELECT_DEFENDER_DOWN, A.SELECT_DEFENDER_STUMBLES, A.SELECT_PUSH,
            A.SELECT_BOTH_DOWN, A.SELECT_ATTACKER_DOWN, A.PUSH, A.FOLLOW_UP, A.PLACE_BALL, A.SELECT_PLAYER,
            A.DONT_USE_BRIBE, A.SELECT_NONE, A.END_PLAYER_TURN, A.HEADS, A.KICK]
FORMATIONS = [A.SETUP_FORMATION_WEDGE, A.SETUP_FORMATION_ZONE, A.SETUP_FORMATION_SPREAD, A.SETUP_FORMATION_LINE]


class Always(list):
    """A list of fixed rolls that never runs out."""

    def __init__(self, value):
        super().__init__([value])

    def pop(self, *_):
        return self[0]

    def append(self, _):
        pass


class Stuck(Exception):
    pass


def set_dice(name):
    D6.FixedRolls = [] if name is None else Always(DICE[name][0])
    BBDie.FixedRolls = [] if name is None else Always(DICE[name][1])


def new_game(scenario, size, teams):
    set_dice(None)
    config = load_config(f"gym-{size}")
    config.pathfinding_enabled = True
    config.competition_mode = False
    config.rounds = 1000  # the turn counter would make the game unbounded
    rules = load_rule_set(config.ruleset)
    home, away = (load_team_by_filename(t, rules, board_size=size) for t in teams)
    home.team_id, home.name = "home", "home"
    away.team_id, away.name = "away", "away"
    for p in away.players:
        p.player_id = "away-" + p.player_id
    game = Game(1, home, away, Agent("h", human=True), Agent("a", human=True), config, seed=1)
    game.init()
    for kind in (A.START_GAME, A.HEADS, A.KICK):
        game.step(Action(kind))
    resolve(game)
    if scenario:
        game.clear_board()
        for team, key in ((game.state.home_team, "home"), (game.state.away_team, "away")):
            for player, (x, y) in zip(team.players, scenario[key]):
                game.put(player, game.get_square(x, y))
        ball = game.get_ball() if game.state.pitch.balls else None
        if ball is None:
            from botbowl.core.model import Ball
            ball = Ball(game.get_square(*scenario["ball"]))
            game.state.pitch.balls.append(ball)
        ball.move_to(game.get_square(*scenario["ball"]))
        ball.on_ground, ball.is_carried = True, False
        game.set_available_actions()
    return game


def options(game, kind):
    for choice in game.state.available_actions:
        if choice.action_type == kind:
            return choice
    return None


def at_turn(game):
    return type(game.get_procedure()) is Turn and options(game, A.END_TURN) is not None


def resolve(game):
    """Answer everything the engine asks until a team has its turn."""
    for _ in range(300):
        if game.state.game_over or at_turn(game):
            return
        choices = {c.action_type: c for c in game.state.available_actions}
        if not choices:
            game.step(Action(A.CONTINUE))
            continue
        if A.END_SETUP in choices:
            team = choices[A.END_SETUP].team
            kind = next(k for k in FORMATIONS if k in choices) if not game.get_players_on_pitch(team) and game.get_reserves(team) else A.END_SETUP
        else:
            kind = next((k for k in DEFAULTS if k in choices), None) or sorted(choices, key=lambda k: k.name)[0]
        choice = choices[kind]
        positions = sorted((p for p in choice.positions if p is not None), key=lambda s: (s.y, s.x))
        players = sorted(choice.players, key=lambda p: p.nr)
        position = positions[len(positions) // 2] if positions else None
        game.step(Action(kind, position=position, player=players[0] if players and not positions else None))
    raise Stuck(f"no turn after 300 answers, procedures {game.get_procedure_names()}")


def dist(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y))


def run_tactic(game, name):
    """Do one tactic for the team whose turn it is. Return False when it cannot be tried."""
    team = game.get_procedure().team
    opp = game.get_opp_team(team)
    ball, carrier = game.get_ball_position(), game.get_ball_carrier()
    mine = lambda kind: sorted(options(game, kind).players, key=lambda p: p.nr) if options(game, kind) else []
    foes = sorted(game.get_players_on_pitch(opp), key=lambda p: p.nr)

    def start(kind, player):
        game.step(Action(kind, player=player))
        resolve_skill_checks(game)
        return game.state.active_player == player and not at_turn(game)

    def move(player, goal):
        if options(game, A.STAND_UP):
            game.step(Action(A.STAND_UP))
        choice = options(game, A.MOVE) if not at_turn(game) else None
        if not choice or not choice.positions:
            return
        best = min(choice.positions, key=lambda s: (goal(s), dist(s, player.position), s.y, s.x))
        if goal(best) < goal(player.position):
            game.step(Action(A.MOVE, position=best))

    def act(kind, target):
        choice = options(game, kind) if not at_turn(game) else None
        if choice and target in choice.positions:
            game.step(Action(kind, position=target))
            return True
        return False

    if name == "end_turn":
        game.step(Action(A.END_TURN))
        return True
    if name == "get_ball":
        players = mine(A.START_MOVE)
        if carrier in players or (carrier is not None and carrier.team == team) or ball is None or not players:
            return False
        player = min(players, key=lambda p: (dist(p.position, ball), p.nr))
        if start(A.START_MOVE, player):
            move(player, lambda s: dist(s, ball))
    elif name == "advance":
        if carrier is None or carrier not in mine(A.START_MOVE):
            return False
        x = game.get_opp_endzone_x(team)
        if start(A.START_MOVE, carrier):
            move(carrier, lambda s: abs(s.x - x))
    elif name in ("blitz", "block", "foul"):
        kind = {"blitz": A.START_BLITZ, "block": A.START_BLOCK, "foul": A.START_FOUL}[name]
        targets = [f for f in foes if (not f.state.up if name == "foul" else f.state.up)]
        players = [p for p in mine(kind) if name != "block" or any(dist(p.position, f.position) == 1 for f in targets)]
        if not players or not targets:
            return False
        target = min(targets, key=lambda f: (f != carrier, min(dist(p.position, f.position) for p in players), f.nr))
        player = min(players, key=lambda p: (dist(p.position, target.position), p.nr))
        if start(kind, player):
            if options(game, A.STAND_UP):
                game.step(Action(A.STAND_UP))
            act(A.FOUL if name == "foul" else A.BLOCK, target.position)
    elif name in ("pass_ball", "handoff"):
        kind = A.START_PASS if name == "pass_ball" else A.START_HANDOFF
        mates = [p for p in game.get_players_on_pitch(team) if p != carrier]
        if carrier is None or carrier not in mine(kind) or not mates:
            return False
        x = game.get_opp_endzone_x(team)
        mate = min(mates, key=lambda p: (abs(p.position.x - x), p.nr))
        if start(kind, carrier):
            if name == "pass_ball":
                act(A.PASS, mate.position)
            elif not act(A.HANDOFF, mate.position):
                move(carrier, lambda s: abs(dist(s, mate.position) - 1))
                act(A.HANDOFF, mate.position)
    # finish the player's action
    for _ in range(20):
        if game.state.game_over or at_turn(game):
            break
        if options(game, A.END_PLAYER_TURN):
            game.step(Action(A.END_PLAYER_TURN))
        else:
            break
    return True


def resolve_skill_checks(game):
    if options(game, A.USE_REROLL):
        game.step(Action(A.USE_REROLL))


def snapshot(game):
    state = game.state.to_json(ignore_reports=True)
    for key in ("clocks",):
        state.pop(key, None)
    return json.dumps(state, sort_keys=True), game.get_procedure_names(), [
        (c.action_type.name, sorted(str(p) for p in c.positions), sorted(p.player_id for p in c.players))
        for c in game.state.available_actions]


def first_difference(a, b, path="state"):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                return first_difference(a.get(k), b.get(k), f"{path}.{k}")
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            if x != y:
                return first_difference(x, y, f"{path}[{i}]")
    return f"{path}: {str(a)[:80]} != {str(b)[:80]}"


def check_undo(game, step, before):
    """Undo the tactic on a copy and redo it; the copy must match the state before and after."""
    after = snapshot(game)
    copy = deepcopy(game)
    found = []
    try:
        steps = copy.revert(step)
        undone = snapshot(copy)
        if undone[0] != before[0]:
            found.append("undo_state " + first_difference(json.loads(before[0]), json.loads(undone[0])))
        if undone[1] != before[1]:
            found.append(f"undo_procedures {before[1]} != {undone[1]}")
        copy.forward(steps)
        redone = snapshot(copy)
        if redone[0] != after[0]:
            found.append("redo_state " + first_difference(json.loads(after[0]), json.loads(redone[0])))
        if redone[1] != after[1]:
            found.append(f"redo_procedures {after[1]} != {redone[1]}")
    except Exception as e:
        found.append(f"undo_raised {type(e).__name__}: {e}")
    return found


def invariants(game):
    found = []
    pitch = game.state.pitch
    on_pitch = game.get_players_on_pitch()
    for p in on_pitch:
        if pitch.board[p.position.y][p.position.x] != p:
            found.append("board_mismatch")
        if game.is_out_of_bounds(p.position):
            found.append("player_out_of_bounds")
    for row in pitch.board:
        for p in row:
            if p is not None and p.position is None:
                found.append("ghost_player_on_board")
    if len(pitch.balls) != 1:
        found.append(f"balls={len(pitch.balls)}")
    for ball in pitch.balls:
        if ball.position is None or game.is_out_of_bounds(ball.position):
            found.append("ball_off_pitch")
            continue
        holder = game.get_player_at(ball.position)
        if ball.is_carried and (holder is None or not holder.state.up):
            found.append("ball_carried_by_nobody_standing")
        if not ball.is_carried and holder is not None and holder.state.up:
            found.append("loose_ball_under_standing_player")
        if ball.is_carried and holder is not None and game.arena.is_in_opp_endzone(
                holder.position, holder.team == game.state.home_team):
            found.append("carrier_in_endzone_without_touchdown")
    turn = game.get_procedure().team
    for kind in (A.START_MOVE, A.START_BLITZ, A.START_BLOCK, A.START_FOUL, A.START_PASS, A.START_HANDOFF):
        choice = options(game, kind)
        for p in choice.players if choice else []:
            if p.state.used or p.state.stunned or p.team != turn:
                found.append(f"{kind.name}_offered_to_used_stunned_or_opposing_player")
    return sorted(set(found))


def observe(game, result, events, anomalies):
    if game.state.game_over:
        return {"result": "game_over", "anomalies": anomalies}
    carrier = game.get_ball_carrier()
    teams = {"home": game.state.home_team, "away": game.state.away_team}
    players, where = {}, {}
    for side, team in teams.items():
        on = sorted(game.get_players_on_pitch(team), key=lambda p: p.nr)
        players[side] = ["stunned" if p.state.stunned else "down" if not p.state.up else "used" if p.state.used
                         else "ready" for p in on]
        where[side] = [[p.nr, p.position.x, p.position.y] for p in on]
    holder = "loose" if carrier is None else "home" if carrier.team == teams["home"] else "away"
    position = game.get_ball_position()
    return {"result": result, "turn": "home" if game.get_procedure().team == teams["home"] else "away",
            "ball": holder, "ball_at": None if position is None else [position.x, position.y], "players": players,
            "positions": where, "score": [t.state.score for t in teams.values()],
            "rerolls": [t.state.rerolls for t in teams.values()], "events": events, "anomalies": anomalies}


def main():
    template, game, dead = {}, None, None
    for line in sys.stdin:
        request = json.loads(line)
        try:
            if request["cmd"] == "reset":
                key = json.dumps(request, sort_keys=True)
                if key not in template:
                    template[key] = new_game(request["scenario"], request["size"], request["teams"])
                game, dead = deepcopy(template[key]), None
                game.enable_forward_model()
                reply = {"ok": True}
            elif dead:
                reply = dead
            else:
                set_dice(request["dice"])
                game.rng = np.random.RandomState(1)
                step, before, seen = game.get_step(), snapshot(game), len(game.state.reports)
                done = run_tactic(game, request["tactic"])
                if done:
                    resolve(game)
                events = sorted({r.outcome_type.name for r in game.state.reports[seen:]})
                anomalies = []
                if done:
                    anomalies = check_undo(game, step, before)
                    if not game.state.game_over:
                        anomalies += invariants(game)
                reply = observe(game, "done" if done else "not_possible", events, anomalies)
                if not game.state.game_over and not all(game.get_players_on_pitch(t) for t in game.state.teams):
                    dead = reply = {"result": "a_team_has_no_players", "anomalies": anomalies}
        except Exception as e:
            frame = traceback.extract_tb(e.__traceback__)[-1]
            where = f"{frame.filename.split('/botbowl/')[-1]}:{frame.lineno}"
            dead = reply = {"result": "crash", "error": f"{type(e).__name__}: {e}"[:300], "where": where,
                            "traceback": traceback.format_exc()[-1500:], "anomalies": []}
        reply_to.write(json.dumps(reply) + "\n")
        reply_to.flush()


main()
