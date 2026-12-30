# ruff: noqa: E501
"""botbowl scene "endzone". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'players': {'a': ['home', 'Lineman', 3, 7, []], 'carrier': ['away', 'Lineman', 2, 7, []], 'strip': ['home', 'Blitzer', 3, 6, ['STRIP_BALL']], 'mate': ['away', 'Lineman', 2, 6, []]}, 'ball': 'carrier', 'turns': 3}
MOVES = {'push': {'do': 'block', 'by': 'a', 'at': 'carrier', 'push': 'straight', 'dice': 'three'}, 'push_down': {'do': 'block', 'by': 'a', 'at': 'carrier', 'push': 'straight', 'dice': 'six'}, 'strip': {'do': 'block', 'by': 'strip', 'at': 'carrier', 'push': 'straight', 'dice': 'three'}, 'chain': {'do': 'block', 'by': 'strip', 'at': 'mate', 'push': 'left', 'dice': 'three'}, 'end_turn': {'do': 'end_turn'}}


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
    def push(self):
        return self.ask(cmd="move", move=MOVES["push"])

    @action
    def push_down(self):
        return self.ask(cmd="move", move=MOVES["push_down"])

    @action
    def strip(self):
        return self.ask(cmd="move", move=MOVES["strip"])

    @action
    def chain(self):
        return self.ask(cmd="move", move=MOVES["chain"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
