# ruff: noqa: E501
"""botbowl scene "leap". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'players': {'l': ['home', 'Catcher', 10, 7, ['LEAP', 'WRESTLE']], 'b': ['away', 'Lineman', 11, 7, []], 'c': ['away', 'Blitzer', 12, 7, ['GRAB', 'STAND_FIRM']], 'a': ['home', 'Lineman', 11, 8, []]}, 'ball': [12, 6], 'turns': 3}
MOVES = {'leap_over': {'do': 'leap', 'by': 'l', 'at': [12, 6]}, 'l_blocks_b': {'do': 'block', 'by': 'l', 'at': 'b', 'push': 'straight', 'dice': 'four'}, 'c_blocks_a': {'do': 'block', 'by': 'c', 'at': 'a', 'push': 'straight', 'dice': 'six'}, 'c_blocks_l': {'do': 'block', 'by': 'c', 'at': 'l', 'push': 'straight', 'dice': 'four'}, 'a_fouls_b': {'do': 'foul', 'by': 'a', 'at': 'b'}, 'end_turn': {'do': 'end_turn'}}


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
    def leap_over(self):
        return self.ask(cmd="move", move=MOVES["leap_over"])

    @action
    def l_blocks_b(self):
        return self.ask(cmd="move", move=MOVES["l_blocks_b"])

    @action
    def c_blocks_a(self):
        return self.ask(cmd="move", move=MOVES["c_blocks_a"])

    @action
    def c_blocks_l(self):
        return self.ask(cmd="move", move=MOVES["c_blocks_l"])

    @action
    def a_fouls_b(self):
        return self.ask(cmd="move", move=MOVES["a_fouls_b"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
