"""Reads current conditions, tires and the garage from iRacing while it's running on this PC. Read-only; it never controls the sim."""
import math
import sys

SKIES = {0: "clear", 1: "partly", 2: "mostly", 3: "overcast"}
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


class NotRunning(Exception):
    pass


def _connect():
    if sys.platform != "win32":
        raise NotRunning("Reading from iRacing only works on Windows.")
    import irsdk
    ir = irsdk.IRSDK()
    if not (ir.startup() and ir.is_connected):
        ir.shutdown()
        raise NotRunning("iRacing isn't in a session on this PC. Load into a session, then try again.")
    return ir


def read_conditions():
    return use(convert)


def use(fn):
    ir = _connect()
    try:
        return fn(ir)
    finally:
        ir.shutdown()


def read_garage():
    return use(garage)


def read_tires():
    return use(tires)


def garage(ir):
    info, week = ir["DriverInfo"] or {}, ir["WeekendInfo"] or {}
    me = next((d for d in info.get("Drivers") or [] if d.get("CarIdx") == info.get("DriverCarIdx")), {})
    kind = f"{week.get('TrackType') or ''} {week.get('Category') or ''}".lower()
    return {"setup": ir["CarSetup"] or {}, "car_path": str(me.get("CarPath") or ""), "car_name": str(me.get("CarScreenName") or "another car"),
            "name": str(info.get("DriverSetupName") or ""), "modified": bool(info.get("DriverSetupIsModified")),
            "fixed": str(info.get("DriverSetupLoadTypeName") or "").lower() == "fixed", "track": str(week.get("TrackDisplayName") or ""),
            "track_type": "road" if "road" in kind else "super" if "super" in kind else "short" if "short" in kind else "intermediate"}


def tires(ir):
    """Temps and tread for each measured tire. iRacing only updates these when the crew takes them, so they describe the last stop."""
    out = {}
    for t in ("lf", "rf", "lr", "rr"):
        T = t.upper()
        temps = [ir[f"{T}tempC{x}"] for x in "LMR"]  # left, middle and right edge, seen from the driver's seat
        wear = [ir[f"{T}wear{x}"] for x in "LMR"]
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in temps + wear) or min(wear) <= 0 or min(wear) >= 1:
            continue  # this tire hasn't been measured yet
        for name, v in zip(("in", "temp", "out"), temps if t[0] == "r" else temps[::-1]):  # inside is the edge nearest the car
            out[f"{t}_{name}"] = round(v * 9 / 5 + 32)
        out[f"{t}_wear"] = round(min(1, sum(wear) / 3) * 100, 1)
    return out


def convert(ir):
    """Turns iRacing's metric values into what the run form uses. Leaves out anything iRacing doesn't give."""
    out = {}

    def put(name, key, change):
        v = ir[key]
        if isinstance(v, (int, float)) and math.isfinite(v):
            out[name] = change(v)

    f = lambda c: round(c * 9 / 5 + 32)
    put("track_temp", "TrackTempCrew", f)
    put("air_temp", "AirTemp", f)
    put("humidity", "RelativeHumidity", lambda v: round(v * 100 if v <= 1 else v))
    put("wind", "WindVel", lambda v: round(v * 2.23694))
    put("wind_dir", "WindDir", lambda v: COMPASS[round(v / (math.pi / 4)) % 8])
    put("sky", "Skies", lambda v: SKIES.get(int(v), ""))
    put("time_of_day", "SessionTimeOfDay", lambda v: f"{int(v) // 3600 % 24:02d}:{int(v) // 60 % 60:02d}")
    put("fuel", "FuelLevel", lambda v: round(v * 0.264172, 1))

    def lap(v):
        return f"{int(v // 60)}:{v % 60:06.3f}" if v >= 60 else f"{v:.3f}"
    best = ir["LapBestLapTime"]
    if isinstance(best, (int, float)) and best > 0:
        out["best_lap"] = lap(round(best, 3))

    track = (ir["WeekendInfo"] or {}).get("TrackDisplayName")
    sessions = (ir["SessionInfo"] or {}).get("Sessions") or []
    now = next((s for s in sessions if s.get("SessionNum") == ir["SessionNum"]), {})
    out["session"] = str(now.get("SessionType") or "")[:30]
    out["rubber"] = str(now.get("SessionTrackRubberState") or "")[:40]
    return {"track": str(track or ""), "values": {k: v for k, v in out.items() if v != ""}}
