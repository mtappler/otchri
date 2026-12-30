"""botbowl_adapter.py with the dice class in the input name: "good" rolls six, "bad" rolls one.

Tactics on a botbowl board. Each input is a tactic of the team whose turn it is, with a dice class.

config: {"botbowl": dir with src/ and venv/, "scenario": {"home": [[x, y]], "away": [...], "ball": [x, y]} or null
for the board after kick-off, "size": 3, "teams": ["human", "human"]}. The game runs in a bwrap sandbox without network.
"""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

class BotBowlSplit(InputMapper):
    def setup(self):
        root = Path(self.config["botbowl"])
        here = Path(__file__).resolve().parent.parent
        source = Path(self.config.get("server", here / "server.py"))
        python = root / "venv/bin/python"
        interpreter = python.resolve().parent.parent.parent  # uv links to a version alias beside it
        self.process = subprocess.Popen(
            ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/home", "--tmpfs", "/tmp", "--ro-bind", str(interpreter), str(interpreter),
             "--ro-bind", str(root), str(root), "--ro-bind", str(source.parent), str(source.parent), "--clearenv",
             "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--chdir", "/tmp",
             str(python), "-I", str(source), str(root / "src")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None, text=True)

    def ask(self, **request):
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def reset(self):
        self.ask(cmd="reset", scenario=self.config.get("scenario"), size=self.config.get("size", 3),
                 teams=self.config.get("teams", ["human", "human"]))

    def teardown(self):
        self.process.kill()
        self.process.wait()

    def tactic(self, name, dice):
        return self.ask(cmd="tactic", tactic=name, dice=dice)

    @action()
    def get_ball_good(self):
        return self.tactic("get_ball", "six")

    @action()
    def get_ball_bad(self):
        return self.tactic("get_ball", "one")

    @action()
    def advance_good(self):
        return self.tactic("advance", "six")

    @action()
    def advance_bad(self):
        return self.tactic("advance", "one")

    @action()
    def blitz_good(self):
        return self.tactic("blitz", "six")

    @action()
    def blitz_bad(self):
        return self.tactic("blitz", "one")

    @action()
    def foul_good(self):
        return self.tactic("foul", "six")

    @action()
    def foul_bad(self):
        return self.tactic("foul", "one")

    @action()
    def end_turn(self):
        return self.tactic("end_turn", "three")
