# ruff: noqa: E501
"""botbowl scene "oneturn". config: {"botbowl": dir, "server": path of scene.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action

SCENE = {'players': {'runner': ['home', 'Catcher', 13, 7, ['SPRINT']], 'o': ['away', 'Lineman', 14, 7, []], 'x': ['home', 'Blitzer', 15, 7, []], 'q': ['home', 'Thrower', 13, 8, []], 'f': ['home', 'Lineman', 13, 6, []]}, 'ball': 'q', 'turns': 3}
MOVES = {'x_blocks_o': {'do': 'block', 'by': 'x', 'at': 'o', 'push': 'straight', 'dice': 'three'}, 'handoff': {'do': 'handoff', 'by': 'q', 'at': 'runner'}, 'runner_runs': {'do': 'move', 'by': 'runner', 'at': [1, 7]}, 'end_turn': {'do': 'end_turn'}}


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
    def x_blocks_o(self):
        return self.ask(cmd="move", move=MOVES["x_blocks_o"])

    @action
    def handoff(self):
        return self.ask(cmd="move", move=MOVES["handoff"])

    @action
    def runner_runs(self):
        return self.ask(cmd="move", move=MOVES["runner_runs"])

    @action
    def end_turn(self):
        return self.ask(cmd="move", move=MOVES["end_turn"])
