"""The marker game. config: {"botbowl": dir, "server": path of chase.py}."""

import json
import subprocess
from pathlib import Path

from otchri.input_mapper import InputMapper, action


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
        self.ask(cmd="reset")

    def teardown(self):
        self.process.kill()
        self.process.wait()

    @action
    def forward(self):
        return self.ask(cmd="play", play="forward")

    @action
    def back(self):
        return self.ask(cmd="play", play="back")

    @action
    def left(self):
        return self.ask(cmd="play", play="left")

    @action
    def right(self):
        return self.ask(cmd="play", play="right")

    @action
    def mate_blocks(self):
        return self.ask(cmd="play", play="mate_blocks")

    @action
    def wait(self):
        return self.ask(cmd="play", play="wait")
