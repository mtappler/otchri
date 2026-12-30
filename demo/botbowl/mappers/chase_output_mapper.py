def abstract(raw):
    if raw["result"] == "crash":
        return f"crash {raw['error'].split(':')[0]} at {raw['where']}"
    if raw["result"] == "over":
        return "over"
    if "TOUCHDOWN" in raw["events"]:
        return "done touchdown"
    p = raw["players"]
    words = [raw["result"], "runner=" + p["runner"].split()[0], "orc=" + p["orc"].split()[0]]
    words += ["down"] if p["orc"].split()[1] in ("down", "stunned") else []
    words += [e.lower() for e in raw["events"]]
    bad = f" BUG[{'; '.join(a.split()[0] for a in raw['anomalies'])}]" if raw["anomalies"] else ""
    return " ".join(words) + bad
