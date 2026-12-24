"""The iRacing garage: turns its numbers into the setup sheet's, spots changes, and looks after the .sto setup files."""
import os
import re
import sys
from pathlib import Path

LB_IN = 0.175  # N/mm per lb/in, the way iRacing rounds it: 8500 lb/in shows as 1488 N/mm
MAX_FILE = 300_000


def number(v):
    """Reads 50.2%, -3.5, 10 1/4" or -1/16". None when there's no number."""
    t = re.sub(r"^([+-])\s+", r"\1", str(v or "").strip())
    m = re.match(r"([+-]?)(\d+)/(\d+)", t)
    if m:
        return (-1 if m[1] == "-" else 1) * int(m[2]) / int(m[3]) if int(m[3]) else None
    m = re.match(r"([+-]?)(\d*\.?\d+)(?:[\s-]+(\d+)/(\d+))?", t)
    if not m:
        return None
    return (-1 if m[1] == "-" else 1) * (float(m[2]) + (int(m[3]) / int(m[4]) if m[4] and int(m[4]) else 0))


def spring(v):
    v /= LB_IN
    near = 25 * round(v / 25)
    return near if abs(v - near) <= 4 else 5 * round(v / 5)


def signed0(v, places):
    t = f"{v:.{places}f}"
    return t[1:] if t.startswith("-") and not float(t) else t


# iRacing unit: (metric per sheet unit, how to write it)
UNITS = {
    "kPa": (6.894757, lambda v: f"{round(v / 6.894757 * 2) / 2:.1f} psi"),
    "mm": (25.4, lambda v: signed0(v / 25.4, 2) + '"'),
    "N/mm": (LB_IN, lambda v: str(spring(v))),
    "Nm": (1.355818, lambda v: signed0(v / 1.355818, 1) + " ft-lb"),
}


def split(raw):
    m = re.match(r"\s*([+-]?\d*\.?\d+)\s*(.*?)\s*$", str(raw))
    return (float(m[1]), m[2]) if m else (None, "")


def show(key, raw):
    """One iRacing garage value, written the way the setup sheet writes it."""
    f = key.split(".")[1]
    if f == "steer_ratio":  # YAML reads 10:1 as base 60, so it arrives as 601
        return f"{raw // 60}:{raw % 60}" if isinstance(raw, int) and raw >= 60 else str(raw)[:30]
    if f.endswith("_attach"):
        return {"0": "Detached", "1": "Attached"}.get(str(raw).strip(), str(raw)[:30])
    v, unit = split(raw)
    if v is None:
        return str(raw).strip()[:30]
    if unit in UNITS:
        return UNITS[unit][1](v)
    if unit == "%":
        return f"{v:g}%" if v % 1 else f"{v:.1f}%"
    if unit == "clicks" or not unit:
        return f"{v:g}"
    if unit.endswith("°"):
        m = re.match(r"\s*([+-]?[\d.]+)", str(raw))
        return m[1]
    return str(raw).strip()[:30]


def same(key, typed, raw):
    """True when a number on the sheet is the one iRacing shows, allowing for iRacing's rounding."""
    if not (typed or "").strip():
        return False
    if show(key, raw).lower() == typed.strip().lower():
        return True
    f = key.split(".")[1]
    if f.endswith("_attach"):
        yes = {"1": True, "0": False}.get(str(raw).strip())
        said = {"attached": True, "yes": True, "on": True, "1": True, "detached": False, "no": False, "off": False, "0": False, "not attached": False}.get(typed.strip().lower())
        return said is not None and said == yes
    if f == "steer_ratio":
        return number(typed) == number(show(key, raw))
    (v, unit), t = split(raw), number(typed)
    if v is None or t is None:
        return False
    if unit in UNITS:
        t *= UNITS[unit][0]
        return abs(t - v) <= 0.5 + abs(v) * 0.001 + 1e-6
    return abs(t - v) < 0.05 if unit == "%" or unit.endswith("°") else abs(t - v) < 0.001


def flatten(node, path=()):
    for k, v in (node or {}).items():
        if isinstance(v, dict):
            yield from flatten(v, path + (k,))
        elif k != "UpdateCount":
            yield ".".join(path + (k,)), v


def read(car, setup):
    """iRacing's CarSetup as {sheet key: raw value}, plus any settings this car's file doesn't know yet."""
    flat, spec = dict(flatten(setup)), car["garage"]
    raw = {k: flat[p] for k, p in spec["fields"].items() if flat.get(p) is not None}
    known = set(spec["fields"].values())
    extra = [f"{p.split('.', 1)[-1].replace('.', ' ')} {v}" for p, v in flat.items() if p not in known and p.split(".")[-1] not in spec["ignore"]]
    return raw, extra


def compare(car, vals, raw):
    """(sheet values after loading, changes). Numbers that already match keep the way they were typed."""
    out, changes = dict(vals), []
    readouts = car["garage"]["readouts"]
    for k, r in raw.items():
        old = (vals.get(k) or "").strip()
        if same(k, old, r):
            continue
        out[k] = show(k, r)
        changes.append({"key": k, "from": old, "to": out[k], "readout": k.split(".")[1] in readouts})
    return out, changes


def progress(action, vals, changes):
    """How far the change being tried has got: one line per corner it touches, and what else moved."""
    moved = {c["key"]: c for c in changes if c["from"]}
    steps = []
    for k, want in action["moves"].items():
        c, state = moved.get(k), "todo"
        if not (vals.get(k) or "").strip():
            state = "blank"
        elif c:
            a, b = number(c["from"]), number(c["to"])
            state = "changed" if a is None or b is None or a == b else "done" if (b > a) == (want > 0) else "wrong"
        steps.append({"key": k, "up": want > 0, "state": state})
    fine = set(action["moves"]) | set(action.get("also", []))
    others = [c["key"] for c in changes if c["from"] and not c["readout"] and c["key"] not in fine]
    return {"steps": steps, "others": others}


# ---------- .sto files ----------
def documents():
    if sys.platform == "win32":  # follows a Documents folder that was moved, for example into OneDrive
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    return Path.home() / "Documents"


def setups_dir():
    return Path(os.environ.get("CAR_CHIEF_SETUPS") or documents() / "iRacing" / "setups")


class FileProblem(Exception):
    pass


def fits(car, folder):
    return bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ -]{0,79}", folder or "")) and car["garage"]["car_path"] in folder.lower() and folder == folder.strip()


def find_file(car, folder, name):
    """The saved setup file iRacing says is loaded."""
    if not fits(car, folder):
        raise FileProblem("Car Chief doesn't recognize this car's setup folder.")
    base, stem = setups_dir() / folder, re.split(r"[\\/]", name or "")[-1].lower()
    if not stem.endswith(".sto"):
        stem += ".sto"
    if not base.is_dir():
        raise FileProblem(f"Car Chief couldn't find iRacing's setup folder at {base}.")
    hits = [p for p in base.rglob("*") if p.name.lower() == stem and p.is_file() and p.stat().st_size <= MAX_FILE]
    if not hits:
        raise FileProblem(f"{name} isn't in your iRacing setups folder. Save it in iRacing's garage under your own name first.")
    data = {p.read_bytes() for p in hits}
    if len(data) > 1:
        raise FileProblem(f"You have more than one setup file named {name}. Save this one in iRacing under a new name first.")
    return data.pop()


def put_file(car, folder, title, data):
    """Adds a copy to a Car Chief folder in iRacing's setups. Never replaces a file."""
    if not fits(car, folder):
        raise FileProblem("This setup's file is for a car folder Car Chief doesn't recognize.")
    if not setups_dir().is_dir():
        raise FileProblem(f"Car Chief couldn't find iRacing's setups folder at {setups_dir()}.")
    where = setups_dir() / folder / "Car Chief"
    where.mkdir(parents=True, exist_ok=True)
    clean = re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 _-]+", " ", title)).strip()[:80] or "setup"
    for n in range(1, 100):
        p = where / f"{clean}{f' ({n})' if n > 1 else ''}.sto"
        try:
            with open(p, "xb") as f:
                f.write(data)
            return p.name
        except FileExistsError:
            if p.read_bytes() == data:
                return p.name
    raise FileProblem("There are too many copies of this setup in iRacing's Car Chief folder. Delete some and try again.")
