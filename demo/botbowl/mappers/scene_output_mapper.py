def abstract(raw):
    if raw["result"] == "crash":
        return f"crash {raw['error'].split(':')[0]} at {raw['where']}"
    if raw["result"] == "over":
        return f"over {raw['why']}"
    bad = f" BUG[{'; '.join(a.split()[0] for a in raw['anomalies'])}]" if raw["anomalies"] else ""
    board = " ".join(f"{k}={v}" for k, v in sorted(raw["players"].items()))
    events = [e.lower() for e in ("TOUCHDOWN", "TURNOVER") if e in raw["events"]]
    return " ".join([raw["result"], f"turn={raw['turn']}", board, f"ball={raw['ball']}", *events]) + bad
