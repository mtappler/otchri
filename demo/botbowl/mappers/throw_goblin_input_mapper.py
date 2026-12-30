# ruff: noqa: E501
"""botbowl scene "throw_goblin". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'teams': ['orc', 'human'], 'players': {'troll': ['home', 'Troll', 8, 7, []], 'gob': ['home', 'Goblin', 8, 8, []], 'o': ['away', 'Lineman', 9, 7, []], 'p': ['away', 'Lineman', 3, 7, []]}, 'ball': 'gob', 'turns': 3}
MOVES = {'throw_far': {'do': 'throw', 'by': 'troll', 'mate': 'gob', 'at': [2, 7]}, 'throw_short': {'do': 'throw', 'by': 'troll', 'mate': 'gob', 'at': [5, 7], 'dice': 'four'}, 'throw_at_p': {'do': 'throw', 'by': 'troll', 'mate': 'gob', 'at': [3, 7]}, 'troll_blocks': {'do': 'block', 'by': 'troll', 'at': 'o', 'push': 'straight', 'dice': 'six'}, 'gob_runs': {'do': 'move', 'by': 'gob', 'at': [1, 7]}, 'end_turn': {'do': 'end_turn'}}


class Scene(InputMapper):
    def setup(self):
        root, source = Path(self.config["botbowl"]), Path(self.config["server"])
        python = root / "venv/bin/python"
        interpreter = python.resolve().parent.parent.parent
        self.process = subprocess.Popen(
            ["bwrap", "--unshare-all", "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/home", "--tmpfs", "/tmp", "--ro-bind", str(interpreter), str(interpreter),
             "--ro-bind", str(root), str(root), "--ro-bind", str(source.parent), str(source.parent), "--clearenv",
             "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--chdir", "/tmp",
             str(python), "-I", str(source), str(root / "src")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    def ask(self, **request):
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def reset(self):
        self.ask(cmd="reset", scene=SCENE)

    def teardown(self):
        self.process.kill()
        self.process.wait()

    @action
    def throw_far(self):
        return self.ask(cmd="move", move=MOVES["throw_far"])

    @action
    def throw_short(self):
        return self.ask(cmd="move", move=MOVES["throw_short"])

    @action
    def throw_at_p(self):
        return self.ask(cmd="move", move=MOVES["throw_at_p"])

    @action
    def troll_blocks(self):
        return self.ask(cmd="move", move=MOVES["troll_blocks"])

    @action
    def gob_runs(self):
        return self.ask(cmd="move", move=MOVES["gob_runs"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
