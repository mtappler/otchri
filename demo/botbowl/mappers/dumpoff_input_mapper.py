# ruff: noqa: E501
"""botbowl scene "dumpoff". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'players': {'a': ['home', 'Lineman', 10, 7, []], 'b': ['away', 'Thrower', 11, 7, ['DUMP_OFF']], 'mate': ['away', 'Catcher', 13, 9, []], 'i': ['home', 'Catcher', 12, 8, []]}, 'ball': 'b', 'turns': 3}
MOVES = {'block_b': {'do': 'block', 'by': 'a', 'at': 'b', 'push': 'straight', 'dice': 'six'}, 'block_b_down': {'do': 'block', 'by': 'a', 'at': 'b', 'push': 'straight', 'dice': 'one'}, 'blitz_b': {'do': 'blitz', 'by': 'i', 'at': 'b', 'push': 'straight', 'dice': 'six'}, 'foul_b': {'do': 'foul', 'by': 'a', 'at': 'b'}, 'end_turn': {'do': 'end_turn'}}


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
    def block_b_down(self):
        return self.ask(cmd="move", move=MOVES["block_b_down"])

    @action
    def blitz_b(self):
        return self.ask(cmd="move", move=MOVES["blitz_b"])

    @action
    def foul_b(self):
        return self.ask(cmd="move", move=MOVES["foul_b"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
