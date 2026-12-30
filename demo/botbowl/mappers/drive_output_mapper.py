def abstract(raw):
    if raw["result"] == "crash":
        return f"crash {raw['error'].split(':')[0]} at {raw['where']}"
    if raw["result"] == "over":
        return f"over {raw['why']}"
    bad = f" BUG[{'; '.join(a.split()[0] for a in raw['anomalies'])}]" if raw["anomalies"] else ""
    words = [raw["result"], f"turn={raw['turn']}", f"ball={raw['holder']}", f"to_go={raw['to_go']}",
             f"catcher={raw['catcher_to_go']}", f"chance={raw['chance']}"]
    words += ["marked"] if raw["marked"] else []
    return " ".join(words + [e.lower() for e in raw["events"]]) + bad
