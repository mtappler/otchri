"""Minimal reproductions with the public Game API and fixed dice. Run with botbowl importable."""

import traceback

from botbowl.core.game import Game
from botbowl.core.load import load_config, load_rule_set, load_team_by_filename
from botbowl.core.model import D6, D8, Action, Agent, Ball, BBDie
from botbowl.core.procedure import Turn
from botbowl.core.table import ActionType as A
from botbowl.core.table import BBDieResult, Skill


def new_game(home="human", away="human", rerolls=0):
    """A home team turn on an empty pitch."""
    D6.FixedRolls.clear(), D8.FixedRolls.clear(), BBDie.FixedRolls.clear()
    config = load_config("gym-11")
    config.competition_mode = False
    rules = load_rule_set(config.ruleset)
    teams = [load_team_by_filename(name, rules) for name in (home, away)]
    teams[1].team_id = "away"
    for p in teams[1].players:
        p.player_id = "away-" + p.player_id
    game = Game(1, *teams, Agent("h", human=True), Agent("a", human=True), config, seed=1)
    game.init()
    for kind in (A.START_GAME, A.HEADS, A.KICK):
        game.step(Action(kind))
    formations = (A.SETUP_FORMATION_WEDGE, A.SETUP_FORMATION_ZONE, A.SETUP_FORMATION_SPREAD, A.SETUP_FORMATION_LINE)
    while not (type(game.get_procedure()) is Turn and game.get_procedure().team == game.state.home_team):
        choices = {c.action_type: c for c in game.state.available_actions}
        if A.END_TURN in choices:
            game.step(Action(A.END_TURN))
        elif A.END_SETUP in choices:
            placed = game.get_players_on_pitch(choices[A.END_SETUP].team)
            game.step(Action(A.END_SETUP if placed else next(k for k in formations if k in choices)))
        else:
            kind = A.PLACE_BALL if A.PLACE_BALL in choices else next(iter(choices))
            c = choices[kind]
            game.step(Action(kind, position=c.positions[0] if c.positions else None,
                             player=c.players[0] if c.players and not c.positions else None))
    game.clear_board()
    game.state.pitch.balls.clear()
    for team in game.state.teams:
        team.state.rerolls = rerolls
    return game


def place(game, team, x, y, role="Lineman", skills=()):
    player = next(p for p in team.players if p.role.name == role and p.position is None)
    player.extra_skills = list(skills)
    game.put(player, game.get_square(x, y))
    return player


def ball(game, player):
    game.state.pitch.balls.append(Ball(player.position, on_ground=True, is_carried=True))


def chain_push(skill):
    """a blocks b; b can only be pushed into a player who does not move (Stand Firm or taken root)."""
    game = new_game()
    home, away = game.state.home_team, game.state.away_team
    a, b = place(game, home, 10, 7), place(game, away, 11, 7)
    firm = place(game, away, 12, 7, skills=[Skill.STAND_FIRM] if skill == "stand firm" else [])
    place(game, away, 12, 6), place(game, away, 12, 8)
    if skill == "taken root":
        firm.state.taken_root = True
    game.set_available_actions()
    BBDie.fix(BBDieResult.PUSH)
    game.step(Action(A.START_BLOCK, player=a))
    game.step(Action(A.BLOCK, position=b.position))
    game.step(Action(A.SELECT_PUSH))
    game.step(Action(A.PUSH, position=firm.position))
    if skill == "stand firm":
        game.step(Action(A.USE_SKILL, player=firm))


def wrestle(rerolls):
    """A blocker with Wrestle rolls Both Down and picks it while a team re-roll is still on offer, or without one."""
    game = new_game(rerolls=rerolls)
    a = place(game, game.state.home_team, 10, 7, skills=[Skill.WRESTLE])
    b = place(game, game.state.away_team, 11, 7)
    game.set_available_actions()
    BBDie.fix(BBDieResult.BOTH_DOWN)
    game.step(Action(A.START_BLOCK, player=a))
    game.step(Action(A.BLOCK, position=b.position))
    game.step(Action(A.SELECT_BOTH_DOWN))
    game.step(Action(A.USE_SKILL, player=a))
    print("  attacker up", a.state.up, "defender up", b.state.up)


def throw(row=2, side=2):
    """A Troll throws a Goblin who holds the ball. side: D8 scatter direction; from row 2 it can leave the pitch."""
    game = new_game(home="orc")
    home = game.state.home_team
    troll, goblin = place(game, home, 8, row, role="Troll"), place(game, home, 8, row + 1, role="Goblin")
    ball(game, goblin)
    game.set_available_actions()
    game.enable_forward_model()
    start = game.get_step()
    for _ in range(3):
        D6.fix(6)  # Really Stupid, Always Hungry, pass accuracy
    D6.fix(1), D6.fix(1)
    for _ in range(3):
        D8.fix(side)
    game.step(Action(A.START_PASS, player=troll))
    game.step(Action(A.PICKUP_TEAM_MATE, position=goblin.position, player=goblin))
    game.step(Action(A.THROW_TEAM_MATE, position=game.get_square(8, row - 1)))
    carried = game.get_ball()
    print("  goblin on pitch:", goblin.position is not None, "| ball carried:", carried.is_carried,
          "| ball at:", carried.position, "| team to act:", game.get_procedure().team.name)
    print("  events:", [r.outcome_type.name for r in game.state.reports[-8:]])
    game.revert(start)


for title, case in [("chain push into Stand Firm", lambda: chain_push("stand firm")),
                    ("chain push into a rooted player", lambda: chain_push("taken root")),
                    ("Wrestle, no re-roll left", lambda: wrestle(0)),
                    ("Wrestle, die picked instead of re-rolling", lambda: wrestle(2)),
                    ("throw team-mate with ball out of bounds", throw),
                    ("throw team-mate that lands on the pitch, then undo", lambda: throw(row=8, side=5))]:
    print("=====", title)
    try:
        case()
        print("  no error")
    except Exception as e:
        frame = traceback.extract_tb(e.__traceback__)[-1]
        print(f"  {type(e).__name__}: {e} at {frame.filename.split('botbowl/core/')[-1]}:{frame.lineno}")
