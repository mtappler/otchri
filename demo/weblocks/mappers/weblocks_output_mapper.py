"""One symbol per step: the events the input caused, then the holders and the queue of the lock."""


def abstract(raw) -> str:
    if not isinstance(raw, dict):
        return f"harness:{raw}"

    def show(entries):
        return ",".join(f"{client}{mode[0].upper()}" for client, mode in entries) or "-"

    events = " ".join(raw["events"]) or "-"
    return f"{events} | held {show(raw['held'])} | wait {show(raw['pending'])}"
