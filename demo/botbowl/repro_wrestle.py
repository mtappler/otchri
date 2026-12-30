# ruff: noqa: F821
"""Wrestle after Both Down, for attacker and defender, with and without a re-roll, used and declined."""

from pathlib import Path

exec((Path(__file__).resolve().parent / "repro_skills.py").read_text().split("\nfor title, case in")[0])


def case(who, rerolls, answer):
    game = new_game(rerolls=rerolls)
    a = place(game, game.state.home_team, 10, 7, skills=[Skill.WRESTLE] if who in ("attacker", "both") else ())
    b = place(game, game.state.away_team, 11, 7, skills=[Skill.WRESTLE] if who in ("defender", "both") else ())
    game.set_available_actions()
    BBDie.fix(BBDieResult.BOTH_DOWN)
    game.step(Action(A.START_BLOCK, player=a))
    game.step(Action(A.BLOCK, position=b.position))
    game.step(Action(A.SELECT_BOTH_DOWN))
    for asked in range(1, 5):
        if not any(c.action_type == A.DONT_USE_SKILL for c in game.state.available_actions):
            return f"ok, asked {asked - 1}x, attacker up={a.state.up} defender up={b.state.up}"
        game.step(Action(answer))
    return "still asking after 4 answers"


for who in ("attacker", "defender", "both"):
    for rerolls in (0, 2):
        for answer in (A.USE_SKILL, A.DONT_USE_SKILL):
            try:
                out = case(who, rerolls, answer)
            except Exception as error:
                frame = traceback.extract_tb(error.__traceback__)[-1]
                out = f"{type(error).__name__} at {Path(frame.filename).name}:{frame.lineno}"
            print(f"wrestle={who:8} rerolls={rerolls} {answer.name:15} {out}")
