# ruff: noqa: E501
"""botbowl scene "surf". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'players': {'a': ['home', 'Blitzer', 10, 2, ['FRENZY']], 'b': ['away', 'Lineman', 11, 1, []], 'c': ['home', 'Lineman', 12, 3, []], 'd': ['away', 'Lineman', 9, 3, ['SIDE_STEP']]}, 'ball': 'b', 'turns': 3}
MOVES = {'block_b': {'do': 'block', 'by': 'a', 'at': 'b', 'push': 'straight', 'dice': 'six'}, 'block_b_push': {'do': 'block', 'by': 'a', 'at': 'b', 'push': 'straight', 'dice': 'three'}, 'blitz_b': {'do': 'blitz', 'by': 'c', 'at': 'b', 'push': 'straight', 'dice': 'six'}, 'block_d': {'do': 'block', 'by': 'a', 'at': 'd', 'push': 'straight', 'dice': 'three'}, 'end_turn': {'do': 'end_turn'}}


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
    def block_b(self):
        return self.ask(cmd="move", move=MOVES["block_b"])

    @action
    def block_b_push(self):
        return self.ask(cmd="move", move=MOVES["block_b_push"])

    @action
    def blitz_b(self):
        return self.ask(cmd="move", move=MOVES["blitz_b"])

    @action
    def block_d(self):
        return self.ask(cmd="move", move=MOVES["block_d"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
