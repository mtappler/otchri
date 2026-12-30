"""Web Locks in a real browser: three same-origin clients (iframes a, b, c) on one lock, driven over WebDriver.

Config: ``browser`` ("chrome" or "firefox"), ``driver`` (chromedriver or geckodriver), ``settle_ms`` (wait after
each input, default 25), ``profile_root`` (Firefox only; a snap Firefox cannot read /tmp).
"""

import json
import os
import socket
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from otchri.input_mapper import InputMapper, action

# A client keeps at most one request (held or waiting) at a time, so the state space stays finite.
CLIENT = """<!doctype html><script>
let mine = null;
const log = (e) => parent.events.push(ME + ':' + e);
window.request = (name, opts, abortable) => {
  if (mine) return log('not_sent_busy');
  const slot = {};
  if (abortable) { slot.abort = new AbortController(); opts.signal = slot.abort.signal; }
  mine = slot;
  const done = () => { if (mine === slot) mine = null; };
  try {
    navigator.locks.request(name, opts, (lock) => {
      if (!lock) { log('unavailable'); return; }
      slot.held = true;
      log('granted');
      return new Promise((resolve) => { slot.release = resolve; });
    }).then(() => { done(); log('resolved'); }, (e) => { done(); log('rejected_' + e.name); });
  } catch (e) { done(); log('threw_' + e.name); }
};
window.release = () => { if (mine && mine.held && mine.release) mine.release(); else log('not_sent_not_held'); };
window.abort = () => { if (mine && mine.abort) mine.abort.abort(); else log('not_sent_no_signal'); };
window.id = async () => {
  let out;
  await navigator.locks.request('id-' + ME, async () => {
    out = (await navigator.locks.query()).held.find((l) => l.name === 'id-' + ME).clientId;
  });
  return out;
};
</script>"""

PAGE = """<!doctype html><title>weblocks</title><body><script>
window.events = [];
let ids = {}, lockName = '', round = 0, settle = 25;
const frame = (c) => document.getElementById(c);
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
window.start = async (ms) => {
  settle = ms; ids = {}; round += 1;
  document.body.textContent = '';
  lockName = 'lock-' + Date.now() + '-' + round;
  for (const c of ['a', 'b', 'c']) {
    const f = document.createElement('iframe');
    f.id = c;
    const loaded = new Promise((r) => { f.onload = r; });
    f.src = '/client?me=' + c;
    document.body.appendChild(f);
    await loaded;
    ids[await f.contentWindow.id()] = c;
  }
  window.events = [];
};
window.act = async (op, client, arg) => {
  window.events = [];
  const f = frame(client);
  if (!f) events.push(client + ':not_sent_closed');
  else if (op === 'close') f.remove();
  else if (op === 'request') f.contentWindow.request(lockName, arg.opts, arg.abortable);
  else f.contentWindow[op]();
  await wait(settle);
  const state = await navigator.locks.query();
  const show = (list) => list.filter((l) => l.name === lockName).map((l) => [ids[l.clientId] || '?', l.mode]);
  return { events: window.events.slice(), held: show(state.held), pending: show(state.pending) };
};
</script>"""


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/client"):
            me = self.path[-1]
            body = CLIENT.replace("<script>\n", f"<script>\nconst ME = '{me}';\n", 1)
        else:
            body = PAGE
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class WebLocks(InputMapper):
    def setup(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        browser = self.config["browser"]
        port = free_port()
        command = [self.config["driver"], f"--port={port}"]
        if browser == "firefox":
            root = os.path.expanduser(self.config.get("profile_root", "~/snap/firefox/common/weblocks-profiles"))
            os.makedirs(root, exist_ok=True)
            command += ["--profile-root", root]
            options = {"moz:firefoxOptions": {"args": ["-headless"]}}
        else:
            options = {"goog:chromeOptions": {"args": ["--headless=new", "--no-first-run"]}}
        self.driver = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                self.call("GET", "/status")
                break
            except OSError:
                time.sleep(0.1)
        created = self.call("POST", "/session", {"capabilities": {"alwaysMatch": options}})
        self.session = "/session/" + created["sessionId"]
        self.version = created["capabilities"]["browserVersion"]
        self.call("POST", self.session + "/url", {"url": f"http://127.0.0.1:{self.server.server_address[1]}/"})

    def call(self, method, path, body=None):
        request = urllib.request.Request(
            self.url + path,
            data=None if body is None else json.dumps(body).encode(),
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)["value"]

    def run(self, expression, *args):
        script = f"const done = arguments[arguments.length - 1]; {expression}.then(done, (e) => done('' + e));"
        return self.call("POST", self.session + "/execute/async", {"script": script, "args": list(args)})

    def reset(self):
        self.run("window.start(arguments[0])", self.config.get("settle_ms", 25))

    def teardown(self):
        try:
            self.call("DELETE", self.session)
        finally:
            self.driver.terminate()
            self.server.shutdown()

    def act(self, op, client, mode=None, abortable=False, **opts):
        if mode:
            opts["mode"] = mode
        return self.run(
            "window.act(arguments[0], arguments[1], arguments[2])",
            op,
            client,
            {"opts": opts, "abortable": abortable},
        )

    # Queueing: two modes on a, b and a shared reader c. Every request can be aborted while it waits.

    @action(doc="client a requests the lock, shared")
    def shared_a(self):
        return self.act("request", "a", "shared", abortable=True)

    @action(doc="client a requests the lock, exclusive")
    def excl_a(self):
        return self.act("request", "a", "exclusive", abortable=True)

    @action(doc="client b requests the lock, shared")
    def shared_b(self):
        return self.act("request", "b", "shared", abortable=True)

    @action(doc="client b requests the lock, exclusive")
    def excl_b(self):
        return self.act("request", "b", "exclusive", abortable=True)

    @action(doc="client c requests the lock, shared")
    def shared_c(self):
        return self.act("request", "c", "shared", abortable=True)

    @action(doc="client a releases the lock it holds")
    def release_a(self):
        return self.act("release", "a")

    @action(doc="client b releases the lock it holds")
    def release_b(self):
        return self.act("release", "b")

    @action(doc="client c releases the lock it holds")
    def release_c(self):
        return self.act("release", "c")

    # Special options.

    @action(doc="client b steals the lock (steal: true)")
    def steal_b(self):
        return self.act("request", "b", "exclusive", steal=True)

    @action(doc="client b requests exclusive with ifAvailable: true")
    def try_b(self):
        return self.act("request", "b", "exclusive", ifAvailable=True)

    @action(doc="client a aborts the signal of its request")
    def abort_a(self):
        return self.act("abort", "a")

    @action(doc="client b aborts the signal of its request")
    def abort_b(self):
        return self.act("abort", "b")

    @action(doc="client a's frame is removed")
    def close_a(self):
        return self.act("close", "a")
