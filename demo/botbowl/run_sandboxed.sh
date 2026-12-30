#!/bin/sh
# Run a script of this folder against a clone of the target, without network. usage: run_sandboxed.sh CLONE SCRIPT [args]
# CLONE holds src/ (the clone) and venv/ (its environment); for botbowl they may be the clone itself and clone/venv.
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$1" && pwd); script=$2; shift 2
python=$(dirname "$(dirname "$(dirname "$(readlink -f "$root/venv/bin/python")")")")
exec bwrap --unshare-all --die-with-parent --ro-bind / / --dev /dev --proc /proc --tmpfs /home --tmpfs /tmp \
  --ro-bind "$python" "$python" --ro-bind "$root" "$root" --ro-bind "$here" "$here" --clearenv \
  --setenv PYTHONDONTWRITEBYTECODE 1 --setenv PYTHONPATH "$root/src" --chdir /tmp "$root/venv/bin/python" -u "$here/$script" "$@"
