"""Rule-based setup advice. All car knowledge lives in cars/*.json."""
import json
from pathlib import Path

PHASES = ("entry", "center", "exit")
CARS = {}
for _f in sorted((Path(__file__).parent / "cars").glob("*.json")):
    _car = json.loads(_f.read_text(encoding="utf-8"))
    CARS[_car["id"]] = _car


def advise(car, track_type, feel, readings=None, previous=None, marked_worse=()):
    """feel: {"entry"|"center"|"exit": "tight"|"ok"|"loose"}"""
    feel = {p: feel.get(p, "ok") for p in PHASES}
    need = {"tight": "loosen", "loose": "tighten"}
    ranked = []
    for a in car["actions"]:
        if track_type not in a.get("tracks", [track_type]):
            continue
        # A negative weight means the change does the opposite in that part of the corner. That can break
        # a tie, but it's never a reason to suggest a change that doesn't fix something directly.
        if not any(w > 0 and feel[p] != "ok" and need[feel[p]] == a["effect"] for p, w in a["phases"].items()):
            continue
        score = 0.0
        for phase, weight in a["phases"].items():
            if feel[phase] == "ok":
                score -= 0.25 * abs(weight)  # disturbs a part of the corner that is fine
            elif need[feel[phase]] == a["effect"]:
                score += weight
            else:
                score -= weight
        ranked.append([score, a, ""])

    for o in car.get("overrides", []):
        if all(feel[p] == v for p, v in o["when"].items()):
            for r in ranked:
                if r[1]["id"] == o["first"]:
                    r[0], r[2] = 99, o["note"]

    for r in ranked:
        if r[1]["id"] in marked_worse:
            r[0] = min(r[0], 3) - 3 if r[0] > 0 else r[0]
            r[2] = "You marked this worse on an earlier run with this setup."
            if r[0] <= 0:
                r[0] = 0.01  # keep it visible, but last

    ranked = sorted((r for r in ranked if r[0] > 0), key=lambda r: -r[0])[:4]
    out = [{k: a[k] for k in ("id", "title", "how", "watch", "source")} | {"note": n, "corners": a.get("corners"), "corners_of": a.get("corners_of")} for _, a, n in ranked]
    tips = [{"phase": p, "text": car["driver"][p][feel[p]]} for p in PHASES if feel[p] in car.get("driver", {}).get(p, {})]
    return {"suggestions": out, "checks": check(car, track_type, readings or {}, previous or {}), "driver": tips}


def check(car, track_type, r, prev):
    t, out = car["targets"], []
    oval = track_type != "road"

    def add(ok, text):
        out.append({"ok": ok, "text": text})

    if r.get("valence") is not None:
        lo, hi, aim = t["valence"]
        v = r["valence"]
        if v < lo:
            add(False, f'Valence is {v}", below the {aim}" target. Too low adds push and risks hitting the track.')
        elif v > hi:
            add(False, f'Valence is {v}", above the {aim}" target. You are losing front downforce. Fix this before chasing balance.')
        else:
            add(True, f'Valence is {v}", close to the {aim}" target.')
    if r.get("rear_height") is not None:
        lo, hi = t["rear_height"]
        v = r["rear_height"]
        if lo <= v <= hi:
            add(True, f'Rear ride height is {v}", inside the {lo:g} to {hi:g}" window.')
        else:
            add(False, f'Rear ride height is {v}", outside the {lo:g} to {hi:g}" window for best downforce.')
    if oval and r.get("rf_temp") is not None and r.get("rr_temp") is not None:
        gap = r["rf_temp"] - r["rr_temp"]
        if gap > t["rf_rr_temp_gap"]:
            felt = "Taking out crossweight should help." if r.get("center") == "tight" else "That doesn't match what you felt, so run a few more laps before you act on it."
            add(False, f"Right front is {gap:g}° hotter than right rear, which points to a tight car. {felt}")
        else:
            add(True, "Right front is not overheating compared with the right rear.")
    if oval:
        tire_checks(t, r, add)
    if oval and r.get("track_temp") is not None and prev.get("track_temp") is not None:
        d = r["track_temp"] - prev["track_temp"]
        if abs(d) >= t["track_temp_change"]:
            way, does, fix = ("hotter", "loosens", "more") if d > 0 else ("cooler", "tightens", "less")
            add(False, f"Track is {abs(d):g}° {way} than your last run, which often {does} the car, though not always. If that's what you feel, try a little {fix} crossweight.")
    diff = changed_conditions(r, prev, oval)
    if diff:
        add(False, "Conditions changed since your last run: " + ", ".join(diff) + ". Some of the difference in feel may not be the setup.")
    return out


def tire_checks(t, r, add):
    """Right-side tread and camber, from readings taken after a run. General practice, not from the manual."""
    if r.get("rf_wear") is not None and r.get("rr_wear") is not None:
        gap = r["rr_wear"] - r["rf_wear"]
        if gap > t["wear_gap"]:
            felt = "That fits the tight car you felt." if "tight" in (r.get("entry"), r.get("center"), r.get("exit")) else "The car may be tight, or you may be driving in too hard."
            add(False, f"Right front has {gap:g} points less tread than the right rear. {felt}")
        elif gap < -t["wear_gap"]:
            felt = "That fits the loose car you felt." if "loose" in (r.get("entry"), r.get("center"), r.get("exit")) else "The car may be loose off, or you may be spinning the tires."
            add(False, f"Right rear has {-gap:g} points less tread than the right front. {felt}")
        else:
            add(True, f"Right-side tread is within {t['wear_gap']} points front to rear.")
    for c, name in (("rf", "Right front"), ("rr", "Right rear")):
        if r.get(c + "_in") is None or r.get(c + "_out") is None:
            continue
        lean = r[c + "_in"] - r[c + "_out"]
        if lean < 0:
            add(False, f"{name} is {-lean:g}° hotter on the outside edge. It may need more lean, so try a lower camber number.")
        elif lean > t["inside_hotter_max"]:
            add(False, f"{name} is {lean:g}° hotter on the inside edge. It may be leaning too far, so try a camber number closer to zero.")
        else:
            add(True, f"{name} temps across the tire look reasonable for camber.")


def clock(t):
    h, m = t.split(":")
    return f"{int(h) % 12 or 12}:{m} {'AM' if int(h) < 12 else 'PM'}"


def changed_conditions(r, prev, oval):
    """Things other than the setup that differ enough between two runs to change how the car feels."""
    diff = []

    def moved(key, limit, more, less, unit):
        if r.get(key) is not None and prev.get(key) is not None and abs(r[key] - prev[key]) >= limit:
            d = r[key] - prev[key]
            diff.append(f"{abs(d):.3g}{unit} {more if d > 0 else less}")

    if not oval:  # ovals get their own track temperature advice
        moved("track_temp", 10, "hotter track", "cooler track", "°")
    moved("air_temp", 10, "warmer air", "cooler air", "°")
    moved("wind", 8, "more wind", "less wind", " mph")
    moved("fuel", 4, "more fuel", "less fuel", " gal")
    if r.get("sky") and prev.get("sky") and r["sky"] != prev["sky"]:
        words = {"clear": "clear", "partly": "partly cloudy", "mostly": "mostly cloudy", "overcast": "overcast"}
        diff.append(f"sky went from {words[prev['sky']]} to {words[r['sky']]}")
    if r.get("time_of_day") and prev.get("time_of_day"):
        a, b = (int(x["time_of_day"][:2]) * 60 + int(x["time_of_day"][3:]) for x in (prev, r))
        gap = abs(a - b)
        if min(gap, 1440 - gap) >= 90:
            diff.append(f"time of day went from {clock(prev['time_of_day'])} to {clock(r['time_of_day'])}")
    return diff
