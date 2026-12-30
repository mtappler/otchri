"""Does a waiting reader get the lock once the writer ahead of it in the queue leaves?

Usage: python stuck_reader.py CHROMEDRIVER GECKODRIVER
"""
import importlib.util
import json
import pathlib
import sys

MAPPER = pathlib.Path(__file__).parent / "mappers" / "weblocks_input_mapper.py"
spec = importlib.util.spec_from_file_location("w", MAPPER)
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)

JS = """(async () => {
  const L = navigator.locks, log = [], wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const name = 'r' + Math.random();
  const hold = () => new Promise(() => {});
  const show = async () => { const s = await L.query();
    const f = (l) => l.filter((x) => x.name === name).map((x) => x.mode);
    return { held: f(s.held), pending: f(s.pending), log: log.slice() }; };
  L.request(name, { mode: 'shared' }, () => { log.push('reader1'); return hold(); });
  let abort;
  if (arguments[0] === 'abort') {
    const ac = new AbortController(); abort = () => ac.abort();
    L.request(name, { signal: ac.signal }, hold).catch((e) => log.push('writer ' + e.name));
  } else {
    const f = document.createElement('iframe'); f.src = '/client?me=w';
    await new Promise((r) => { f.onload = r; document.body.appendChild(f); });
    f.contentWindow.navigator.locks.request(name, hold); abort = () => f.remove();
  }
  await wait(50);
  L.request(name, { mode: 'shared' }, () => { log.push('reader2'); return hold(); });
  await wait(200);
  const before = await show();
  abort();
  await wait(5000);
  const after5s = await show();
  L.request(name, { mode: 'shared' }, () => { log.push('reader3'); return hold(); });
  await wait(500);
  return { before, after5s, afterAnotherReader: await show() };
})()"""

for browser, driver in (("chrome", sys.argv[1]), ("firefox", sys.argv[2])):
    m = w.WebLocks.__new__(w.WebLocks)
    m.config = {"browser": browser, "driver": driver}
    m.worker = 0
    m.setup()
    try:
        for how in ("abort", "close_frame"):
            script = "const done = arguments[arguments.length - 1];" + JS + ".then(done, (e) => done('' + e));"
            result = m.call("POST", m.session + "/execute/async", {"script": script, "args": [how]})
            print(browser, m.version, how, json.dumps(result))
    finally:
        m.teardown()
