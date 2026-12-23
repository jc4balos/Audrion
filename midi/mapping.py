import re


def read(port, msg):
    """Return (key, value 0..127) for a note or control change, else None."""
    name = re.sub(r"\s+\d+$", "", port)   # Windows appends a changing port number
    if msg.type in ("note_on", "note_off"):
        value = msg.velocity if msg.type == "note_on" else 0
        return f"{name}|note|{msg.channel}|{msg.note}", value
    if msg.type == "control_change":
        return f"{name}|cc|{msg.channel}|{msg.control}", msg.value
    return None


def pressed(key, value):
    return value >= (1 if "|note|" in key else 64)
