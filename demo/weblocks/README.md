# Web Locks in Chrome and Firefox

**Target:** the Web Locks API (`navigator.locks`) of the installed Google Chrome 159.0.8154.112 (proprietary) and
Mozilla Firefox 161.0.1 snap (MPL-2.0), unmodified, driven headless over WebDriver.

**Specification:** <https://w3c.github.io/web-locks/>

Three same-origin clients (iframes `a`, `b`, `c`) use one lock. Each client has at most one request at a time.
An output is what the input caused, then the holders and the queue (`S` shared, `E` exclusive).

## Finding: Chrome does not process the queue when a waiting request leaves it

| step | Chrome 159 | Firefox 161 |
|---|---|---|
| a requests shared | granted | granted |
| b requests exclusive | waits | waits |
| c requests shared | waits | waits |
| b aborts its request | c still waits | c is granted |

The specification removes the aborted request and then processes the queue, so `c` must be granted. In Chrome, `c`
stays waiting, and later shared requests wait behind it, although only shared holders exist. It is granted when a
release processes the queue. Removing the frame of the waiting writer does the same.

`stuck_reader.py` shows both cases without Otchri, with a 5 second wait:

    python stuck_reader.py /path/to/chromedriver /snap/bin/geckodriver

No existing report was found by a web search and the w3c/web-locks issue list. Chromium's tracker was not searched
directly.

## Models

| feature | inputs | Chrome | Firefox | compared |
|---|---|---|---|---|
| queue | shared/exclusive requests, releases (7) | 27 states | 27 states | equivalent |
| special | steal, ifAvailable, abort, frame removal (8) | 14 states | 14 states | equivalent |
| cancel | abort of a waiting writer with readers behind it (7) | 25 states | 21 states | different |

All six were verified with a larger test budget. Exclusive locks were never held together with another lock, and
nothing waited on a free lock.

Judgments: the "bug" ones all show a reader waiting behind shared holders in Chrome, the same defect after different
words. They were judged by that pattern, not one by one. The "intended" ones are `steal` and `signal` rejecting with
`AbortError`.

## Files

- `mappers/weblocks_input_mapper.py`: config `browser`, `driver`, `settle_ms`, `profile_root`
- `mappers/weblocks_output_mapper.py`
- `learned_models/`: one `.dot` per feature and browser
