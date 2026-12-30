# ruff: noqa: B023, B905, E731, F821, F841
"""A full 11 v 11 drive: the start position, the orc turns and how each play is carried out are scripted.

The caller chooses among a few play calls for the human offence, which attacks the end zone at x=1. Requests:
{"cmd": "reset", "defence": "zone"|"man", "turns": n} and {"cmd": "play", "play": name}. With "--play" as second
argument it prints one line of plays for each word given, for debugging.
"""

import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
base = (here / "scene.py").read_text().replace("\nmain_scene()\n", "\n")
base = base.replace("here = Path(__file__).resolve().parent", f"here = Path({str(here)!r})")
exec(compile(base, "scene", "exec"), globals())

from botbowl.core.table import Rules  # noqa: E402

HOME = [("thrower", "Thrower", 18, 8), ("catcher_top", "Catcher", 15, 2), ("catcher_bottom", "Catcher", 15, 14),
        ("blitzer_top", "Blitzer", 15, 5), ("blitzer_bottom", "Blitzer", 15, 11), ("back", "Lineman", 17, 7),
        ("los1", "Lineman", 14, 7), ("los2", "Lineman", 14, 8), ("los3", "Lineman", 14, 9),
        ("wide_top", "Lineman", 14, 4), ("wide_bottom", "Lineman", 14, 12)]
AWAY = [("Black Orc Blocker", 13, 7), ("Black Orc Blocker", 13, 8), ("Black Orc Blocker", 13, 9),
        ("Lineman", 13, 4), ("Lineman", 13, 12), ("Blitzer", 12, 5), ("Blitzer", 12, 11), ("Troll", 11, 8),
        ("Lineman", 9, 3), ("Black Orc Blocker", 9, 13), ("Thrower", 6, 8)]
END_X = 1
MIN_PROB = 0.5  # offence paths less likely than this are not taken


def build_drive():
    game = new_game(None, 11, ["human", "orc"])
    set_dice(None)
    game.clear_board()
    game.state.weather = type(game.state.weather).NICE
    for team in game.state.teams:
        team.state.rerolls = 0
        for box in (game.get_reserves(team), game.get_knocked_out(team), game.get_casualties(team)):
            box.clear()
    labels, used = {}, set()

    def take(team, role):
        player = next(p for p in team.players if p.role.name == role and p.player_id not in used)
        used.add(player.player_id)
        player.position = None
        return player

    for label, role, x, y in HOME:
        labels[label] = take(game.state.home_team, role)
        game.put(labels[label], game.get_square(x, y))
    for role, x, y in AWAY:
        game.put(take(game.state.away_team, role), game.get_square(x, y))
    game.state.pitch.balls.clear()
    game.state.pitch.balls.append(Ball(labels["thrower"].position, on_ground=True, is_carried=True))
    game.set_available_actions()
    return game, labels


def dice(game=None, attacker=None, defender=None, blitz=False):
    """Every roll of the acting side succeeds. A block shows the typical result for its number of dice.

    Two or more dice chosen by the attacker knock the defender down, one die pushes, and two or more chosen by the
    defender knock the attacker down. Armour holds.
    """
    if attacker is None:
        D6.FixedRolls, BBDie.FixedRolls = Always(6), []
        return
    number = game.num_block_dice(attacker, defender, blitz=blitz)
    face = BBDieResult.DEFENDER_DOWN if number >= 2 else BBDieResult.PUSH if number == 1 \
        else BBDieResult.ATTACKER_DOWN
    D6.FixedRolls, BBDie.FixedRolls = Always(3), Always(face)


def standing(game, team):
    return sorted((p for p in game.get_players_on_pitch(team) if p.state.up and not p.state.stunned),
                  key=lambda p: (p.position.x, p.position.y))


def distance(a, b):
    return max(abs(a.x - b.x), abs(a.y - b.y))


def marked(game, square, team):
    """Number of standing players of team next to square."""
    return sum(distance(square, p.position) == 1 for p in standing(game, team))


def end_activation(game):
    settle(game, "straight")
    if options(game, A.END_PLAYER_TURN):
        game.step(Action(A.END_PLAYER_TURN))
        settle(game, "straight")


def activate(game, player, kind):
    choice = options(game, kind)
    if choice is None or player not in choice.players:
        return False
    game.step(Action(kind, player=player))
    if options(game, A.STAND_UP):
        game.step(Action(A.STAND_UP))
    return True


def move_to(game, player, rank, min_prob):
    """Move to the best reachable square by rank, if it beats staying. Return the chance that the path succeeds."""
    choice = options(game, A.MOVE)
    if choice is None:
        return 1.0
    probs = {s: path.prob for s, path in zip(choice.positions, choice.paths)} if choice.paths else \
        {s: 1.0 for s in choice.positions}
    squares = [s for s, p in probs.items() if p >= min_prob - 1e-9]
    best = min(squares, key=lambda s: (rank(s), -probs[s], s.y, s.x), default=None)
    if best is None or rank(best) >= rank(player.position):
        return 1.0
    game.step(Action(A.MOVE, position=best))
    return probs[best]


def line_blocks(game, labels):
    team, opp = game.state.home_team, game.state.away_team
    done = 0
    for player in standing(game, team):
        if game.has_ball(player) or player.role.name == "Catcher" or player.state.used:
            continue
        targets = [p for p in standing(game, opp) if distance(player.position, p.position) == 1]
        if not targets or game.get_procedure().team != team or not activate(game, player, A.START_BLOCK):
            continue
        choice = options(game, A.BLOCK)
        squares = [p.position for p in targets if choice and p.position in choice.positions
                   and game.num_block_dice(player, p) >= 1]  # nobody blocks against the dice
        if squares:
            square = min(squares, key=lambda s: (-game.num_block_dice(player, game.get_player_at(s)), s.x, s.y))
            dice(game, player, game.get_player_at(square))
            game.step(Action(A.BLOCK, position=square))
            done += 1
        end_activation(game)
    return ("done", 1.0) if done else ("not_possible", 1.0)


def blitz(game, labels):
    """Blitz the orc that is closest to the most advanced catcher, else to the ball."""
    team, opp = game.state.home_team, game.state.away_team
    choice = options(game, A.START_BLITZ)
    ball = game.get_ball_position()
    deep = min((labels[c] for c in ("catcher_top", "catcher_bottom")), key=lambda p: p.position.x if p.position else 99)
    if choice is None or not standing(game, opp):
        return "not_possible", 1.0
    goal = deep.position or ball
    target = min(standing(game, opp), key=lambda p: (distance(p.position, goal), p.position.x, p.position.y))
    blitzers = [p for p in choice.players if p.role.name == "Blitzer" and p.state.up and not p.state.used]
    if not blitzers:
        return "not_possible", 1.0
    player = min(blitzers, key=lambda p: (distance(p.position, target.position), p.position.y))
    activate(game, player, A.START_BLITZ)
    prob = 1.0
    if distance(player.position, target.position) > 1:
        prob = move_to(game, player, lambda s: (distance(s, target.position) != 1, distance(s, target.position)),
                       MIN_PROB)
    found = options(game, A.BLOCK)
    if found is None or target.position not in found.positions or \
            game.num_block_dice(player, game.get_player_at(target.position), blitz=True) < 1:
        end_activation(game)
        return "started_only", prob
    dice(game, player, game.get_player_at(target.position), blitz=True)
    game.step(Action(A.BLOCK, position=target.position))
    end_activation(game)
    return "done", prob


def run_forward(game, player):
    opp = game.state.away_team
    dice()
    prob = move_to(game, player, lambda s: (s.x, marked(game, s, opp)), MIN_PROB)
    end_activation(game)
    return prob


def catcher_deep(game, labels):
    team = game.state.home_team
    free = [labels[c] for c in ("catcher_top", "catcher_bottom")]
    free = [p for p in free if p.position and not p.state.used and p.state.up and not game.has_ball(p)]
    if not free:
        return "not_possible", 1.0
    player = min(free, key=lambda p: (p.position.x, p.position.y))
    if game.get_procedure().team != team or not activate(game, player, A.START_MOVE):
        return "not_possible", 1.0
    return "done", run_forward(game, player)


def carrier_runs(game, labels):
    carrier = game.get_ball_carrier()
    if carrier is None or carrier.team != game.state.home_team or carrier.state.used \
            or not activate(game, carrier, A.START_MOVE):
        return "not_possible", 1.0
    return "done", run_forward(game, carrier)


def d6_chance(player, modifiers):
    """Chance of an agility roll, where a 1 always fails and a 6 always succeeds."""
    need = Rules.agility_table[player.get_ag()] - modifiers
    return min(5, max(1, 7 - need)) / 6


def blocks(game, labels):
    """Blitz towards the deepest catcher, then let every marked team mate block."""
    first, prob = blitz(game, labels)
    second, _ = line_blocks(game, labels) if at_turn(game) else ("not_possible", 1.0)
    return ("done" if "done" in (first, second) else first), prob


def cage(game, labels):
    """Move free players to the four diagonal squares around the carrier, without any dice roll."""
    team, carrier = game.state.home_team, game.get_ball_carrier()
    if carrier is None or carrier.team != team:
        return "not_possible", 1.0
    done = 0
    for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
        corner = game.get_square(carrier.position.x + dx, carrier.position.y + dy)
        if game.get_player_at(corner) is not None:
            continue
        free = [p for p in standing(game, team) if p is not carrier and p.role.name != "Catcher" and not p.state.used
                and distance(p.position, corner) <= p.get_ma() and distance(p.position, carrier.position) > 1
                and marked(game, p.position, game.state.away_team) == 0]
        for player in sorted(free, key=lambda p: (distance(p.position, corner), p.position.y, p.position.x)):
            if game.get_procedure().team != team or not activate(game, player, A.START_MOVE):
                continue
            move_to(game, player, lambda s: (distance(s, corner),), 1.0)
            reached = player.position == corner
            end_activation(game)
            done += reached
            if reached:
                break
    return ("done", 1.0) if done else ("not_possible", 1.0)


def pass_deep(game, labels):
    """The carrier moves up without any roll, then passes to the most advanced standing team mate in range."""
    carrier = game.get_ball_carrier()
    if carrier is None or carrier.team != game.state.home_team or carrier.state.used \
            or not activate(game, carrier, A.START_PASS):
        return "not_possible", 1.0
    deep = [labels[c].position for c in ("catcher_top", "catcher_bottom")
            if labels[c].position and labels[c] is not carrier]
    if deep:
        goal = min(deep, key=lambda s: (s.x, s.y))
        move_to(game, carrier, lambda s: (marked(game, s, game.state.away_team) > 0, distance(s, goal), s.x), 1.0)
    found = options(game, A.PASS)
    mates = [p for p in standing(game, carrier.team) if p is not carrier and found and p.position in found.positions]
    mates = [p for p in mates if p.position.x < carrier.position.x]
    if not mates:
        end_activation(game)
        return "started_only", 1.0
    target = min(mates, key=lambda p: (p.position.x, marked(game, p.position, game.state.away_team), p.position.y))
    distance_band = game.get_pass_distance(carrier.position, target.position)
    chance = d6_chance(carrier, game.get_pass_modifiers(carrier, distance_band)) \
        * d6_chance(target, game.get_catch_modifiers(target, accurate=True))
    dice()
    game.step(Action(A.PASS, position=target.position))
    end_activation(game)
    return "done", chance


def orc_turn(game, defence):
    """One blitz on the carrier if in reach, then the others move without any dice roll."""
    team, opp = game.state.away_team, game.state.home_team
    carrier = game.get_ball_carrier()
    carrier = carrier if carrier is not None and carrier.team == opp else None
    moved = set()
    if carrier is not None:
        target = carrier.position
        for player in sorted(standing(game, team), key=lambda p: (distance(p.position, target), p.position.y)):
            if distance(player.position, target) > player.get_ma() + 1 or not activate(game, player, A.START_BLITZ):
                continue
            moved.add(player.player_id)
            if distance(player.position, target) > 1:
                dice()
                move_to(game, player, lambda s: (distance(s, target) != 1, distance(s, target)), 1.0)
            found = options(game, A.BLOCK)
            if found and target in found.positions:
                dice(game, player, game.get_player_at(target), blitz=True)
                game.step(Action(A.BLOCK, position=target))
            end_activation(game)
            break
    ball = game.get_ball_position()
    for i, player in enumerate(standing(game, team)):
        if game.get_procedure().team != team or player.player_id in moved or player.state.used:
            continue
        if defence == "man":
            goals = [p.position for p in standing(game, opp)] or [ball]
            goal = min(goals, key=lambda s: (s != ball, distance(s, player.position), s.x, s.y)) \
                if i % 2 == 0 else min(goals, key=lambda s: (distance(s, player.position), s.x, s.y))
            rank = lambda s, g=goal: (distance(s, g) != 1, distance(s, g))
        else:  # zone: a screen four squares in front of the ball, each orc in an own lane
            x = max(3, (ball.x if ball else 13) - 4)
            y = 1 + round((player.nr % 11) * 1.4)
            rank = lambda s, x=x, y=y: (abs(s.x - x) + abs(s.y - y), 0)
        if activate(game, player, A.START_MOVE):
            dice()
            move_to(game, player, rank, 1.0)
            end_activation(game)
    if not game.state.game_over and game.get_procedure().team == team and options(game, A.END_TURN):
        game.step(Action(A.END_TURN))
        settle(game, "straight")


def facts(game, labels, result, prob, turn, events, anomalies):
    """What the offence sees: the ball, how far from the end zone, who is deep, and whether the carrier is marked."""
    carrier = game.get_ball_carrier()
    name = {p.player_id: n.split("_")[0] for n, p in labels.items()}
    holder = "loose" if carrier is None else name.get(carrier.player_id, "orc")
    ball = game.get_ball_position()
    deep = [labels[c].position.x for c in ("catcher_top", "catcher_bottom") if labels[c].position]
    return {"result": result, "turn": turn, "holder": holder, "to_go": None if ball is None else ball.x - END_X,
            "catcher_to_go": min(deep) - END_X if deep else None,
            "marked": bool(carrier) and marked(game, carrier.position, game.get_opp_team(carrier.team)) > 0,
            "chance": round(prob * 100), "events": [e for e in ("TOUCHDOWN", "TURNOVER") if e in events],
            "anomalies": anomalies}


PLAYS = {f.__name__: f for f in (blocks, cage, catcher_deep, pass_deep, carrier_runs)}


class Drive:
    def __init__(self, template, defence, turns):
        self.game, self.labels = deepcopy(template)
        self.defence, self.turns, self.turn, self.over = defence, turns, 1, None

    def play(self, name):
        if self.over:
            return {"result": "over", "why": self.over}
        game, labels = self.game, self.labels
        try:
            seen = len(game.state.reports)
            turn, home = self.turn, game.state.home_team
            result, prob = "done", 1.0
            if name == "end_turn":
                game.step(Action(A.END_TURN))
            else:
                result, prob = PLAYS[name](game, labels)
            settle(game, "straight")
            events = [r.outcome_type.name for r in game.state.reports[seen:]]
            if "TOUCHDOWN" in events:
                self.over = "touchdown"
            elif game.get_procedure().team != home:  # end of the offence's turn, chosen or forced
                if self.turn >= self.turns:
                    self.over = "turn_limit"
                else:
                    self.turn += 1
                    orc_turn(game, self.defence)
                    if game.state.game_over or not at_turn(game) or game.get_procedure().team != home:
                        self.over = "no_turn"
            return facts(game, labels, result, prob, turn, events, [] if self.over else rule_checks(game))
        except Exception as e:
            frame = traceback.extract_tb(e.__traceback__)[-1]
            self.over = "crash"
            return {"result": "crash", "error": f"{type(e).__name__}: {e}"[:300],
                    "where": f"{frame.filename.split('/botbowl/')[-1]}:{frame.lineno}",
                    "traceback": traceback.format_exc()[-1500:], "anomalies": []}


def main_big():
    template, drive = build_drive(), None
    if "--play" in sys.argv:
        for word in sys.argv[sys.argv.index("--play") + 1:]:
            defence, *plays = word.split(",")
            drive = Drive(template, defence, 2)
            print(f"# {word}", file=reply_to)
            for play in plays:
                print(f"  {play:13} {json.dumps(drive.play(play))[:600]}", file=reply_to)
        reply_to.flush()
        return
    for line in sys.stdin:
        request = json.loads(line)
        if request["cmd"] == "reset":
            drive = Drive(template, request["defence"], request["turns"])
            reply = {"ok": True}
        else:
            reply = drive.play(request["play"])
        reply_to.write(json.dumps(reply) + "\n")
        reply_to.flush()


main_big()
