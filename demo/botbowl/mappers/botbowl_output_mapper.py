def abstract(raw):
    bad = f" BUG[{'; '.join(a.split(':')[0] for a in raw['anomalies'])}]" if raw["anomalies"] else ""
    if raw["result"] == "crash":
        return f"crash {raw['error'].split(':')[0]} at {raw['where']}"
    if "turn" not in raw:
        return raw["result"] + bad
    teams = " ".join(f"{side}={','.join(sorted(states))}" for side, states in sorted(raw["players"].items()))
    flags = "".join(f" {e.lower()}" for e in ("TOUCHDOWN", "TURNOVER") if e in raw["events"])
    return f"{raw['result']} turn={raw['turn']} ball={raw['ball']} {teams}{flags}{bad}"
