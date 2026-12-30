"""A Thrall stunned by a blood-lust bite can still be activated and stands up, still stunned.

Run with botbowl importable. Uses the public Game API and fixed dice only.
"""

from botbowl.core.game import Game
from botbowl.core.load import load_config, load_rule_set, load_team_by_filename
from botbowl.core.model import D6, Action, Agent
from botbowl.core.procedure import Turn
from botbowl.core.table import ActionType as A

config = load_config("gym-11")
config.competition_mode = False
rules = load_rule_set(config.ruleset)
home, away = load_team_by_filename("vampire", rules), load_team_by_filename("human", rules)
game = Game(1, home, away, Agent("h", human=True), Agent("a", human=True), config, seed=1)
game.init()
for kind in (A.START_GAME, A.HEADS, A.KICK):
    game.step(Action(kind))
while not (type(game.get_procedure()) is Turn and game.get_procedure().team == game.state.home_team):
    choices = {c.action_type: c for c in game.state.available_actions}
    if A.END_TURN in choices:
        game.step(Action(A.END_TURN))
    elif A.END_SETUP in choices:
        if not game.get_players_on_pitch(choices[A.END_SETUP].team):
            game.step(Action(next(k for k in (A.SETUP_FORMATION_WEDGE, A.SETUP_FORMATION_ZONE,
                                              A.SETUP_FORMATION_SPREAD, A.SETUP_FORMATION_LINE) if k in choices)))
        else:
            game.step(Action(A.END_SETUP))
    else:
        kind = A.PLACE_BALL if A.PLACE_BALL in choices else next(iter(choices))
        c = choices[kind]
        game.step(Action(kind, position=c.positions[0] if c.positions else None,
                         player=c.players[0] if c.players and not c.positions else None))

game.clear_board()
team = game.state.home_team
vampire = next(p for p in team.players if p.role.name == "Vampire")
thrall = next(p for p in team.players if p.role.name == "Thrall")
opponent = game.state.away_team.players[0]
game.put(vampire, game.get_square(5, 5))
game.put(thrall, game.get_square(5, 6))
game.put(opponent, game.get_square(6, 5))
game.set_available_actions()

for value in (1, 1, 1):  # blood lust fails; the bite's injury roll is 1+1, stunned
    D6.fix(value)


def answer(*preferred):
    """Take the first of these actions that the game offers, and print it."""
    choices = {c.action_type: c for c in game.state.available_actions}
    kind = next(k for k in preferred if k in choices)
    player = vampire if kind == A.START_BLOCK else None
    position = thrall.position if kind == A.SELECT_PLAYER else None
    print(" ", kind.name)
    game.step(Action(kind, player=player, position=position))


answer(A.START_BLOCK)
while not thrall.state.stunned:
    answer(A.DONT_USE_REROLL, A.START_BLOCK, A.END_PLAYER_TURN, A.SELECT_PLAYER)


def show(label):
    offered = [c.action_type.name for c in game.state.available_actions if thrall in c.players]
    print(f"{label}: up={thrall.state.up} stunned={thrall.state.stunned} used={thrall.state.used} offered={offered}")


show("after the bite")
if any(c.action_type == A.START_MOVE and thrall in c.players for c in game.state.available_actions):
    game.step(Action(A.START_MOVE, player=thrall))
    game.step(Action(A.STAND_UP))
    show("after START_MOVE, STAND_UP")
