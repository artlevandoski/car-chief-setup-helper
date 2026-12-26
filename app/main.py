"""Car Chief Setup Helper web server. Runs on the driver's own PC; other devices must pair with a code first."""
import base64
import binascii
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal, Optional

import segno
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, garage, iracing
from .advisor import CARS, advise
from .ask import build_prompt

STATIC = Path(__file__).parent / "static"
CODE_LIFE, CODE_TRIES, DEVICE_DAYS = 600, 10, 365


def data_dir():
    if os.environ.get("SETUP_HELPER_DATA"):
        return Path(os.environ["SETUP_HELPER_DATA"])
    if getattr(sys, "frozen", False):  # portable program: everything stays in its own folder
        return Path(sys.executable).resolve().parent / "Data"
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "SetupHelperData" if base else Path.home() / ".setup-helper"


DATA = data_dir()
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, token TEXT NOT NULL UNIQUE, name TEXT NOT NULL, added INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS setups(
  id INTEGER PRIMARY KEY, author TEXT NOT NULL DEFAULT '', car TEXT NOT NULL, name TEXT NOT NULL,
  track TEXT NOT NULL, track_type TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
  vals TEXT NOT NULL DEFAULT '{}', rev INTEGER NOT NULL DEFAULT 1, updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS revisions(
  id INTEGER PRIMARY KEY, setup_id INTEGER NOT NULL REFERENCES setups(id) ON DELETE CASCADE,
  rev INTEGER NOT NULL, vals TEXT NOT NULL, at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, setup_id INTEGER NOT NULL REFERENCES setups(id) ON DELETE CASCADE,
  rev INTEGER NOT NULL, at INTEGER NOT NULL, data TEXT NOT NULL,
  tried TEXT NOT NULL DEFAULT '', verdict TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS files(
  setup_id INTEGER NOT NULL REFERENCES setups(id) ON DELETE CASCADE, rev INTEGER NOT NULL,
  name TEXT NOT NULL, folder TEXT NOT NULL, data BLOB NOT NULL, PRIMARY KEY(setup_id, rev));
"""


@contextmanager
def db():
    con = sqlite3.connect(DATA / "setup-helper.db", timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


DATA.mkdir(parents=True, exist_ok=True)
with db() as _c:
    _c.executescript(SCHEMA)
    # Versions 0.2 and 0.3 could link an AI account. Erase any key they saved.
    _c.execute("DELETE FROM settings WHERE key LIKE 'ai_%'")
    _c.execute("DROP TABLE IF EXISTS ai_notes")


# ---------- who is asking ----------
def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def is_local(request: Request):
    """True only for a browser on this PC that opened the app by its local address."""
    try:
        loop = ipaddress.ip_address(request.client.host).is_loopback
    except (ValueError, AttributeError):
        return False
    return loop and request.url.hostname in ("localhost", "127.0.0.1", "::1")


def allowed(request: Request, device: Optional[str] = Cookie(None)):
    if is_local(request):
        return
    if device:
        with db() as c:
            if c.execute("SELECT 1 FROM devices WHERE token=? AND added>?",
                         (sha(device), int(time.time()) - DEVICE_DAYS * 86400)).fetchone():
                return
    raise HTTPException(401, "Connect this device first.")


def this_pc(request: Request):
    if not is_local(request):
        raise HTTPException(403, "Do this on the PC that runs Car Chief.")


pairing = {"code": "", "until": 0.0, "tries": 0}
pair_lock = threading.Lock()


def lan_ips():
    ips = []
    try:  # the address used for normal traffic; connecting a UDP socket sends nothing
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        ips += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [i for i in dict.fromkeys(ips) if not i.startswith(("127.", "169.254.", "0."))]


# ---------- request shapes ----------
Feel = Literal["tight", "ok", "loose"]
Verdict = Literal["", "better", "same", "worse"]


class PairBody(BaseModel):
    code: str = Field(max_length=20)


class SettingsBody(BaseModel):
    driver: str = Field("", max_length=40)


class SetupBody(BaseModel):
    car: str = "arca"
    name: str = Field(min_length=1, max_length=80)
    track: str = Field(min_length=1, max_length=80)
    track_type: str
    notes: str = Field("", max_length=5000)
    vals: dict[str, str] = {}
    rev: Optional[int] = None


class RunBody(BaseModel):
    entry: Feel = "ok"
    center: Feel = "ok"
    exit: Feel = "ok"
    track_temp: Optional[float] = Field(None, allow_inf_nan=False)
    best_lap: str = Field("", max_length=20)
    laps: Optional[int] = Field(None, ge=0, le=2000)
    lf_temp: Optional[float] = Field(None, allow_inf_nan=False)
    rf_temp: Optional[float] = Field(None, allow_inf_nan=False)
    lr_temp: Optional[float] = Field(None, allow_inf_nan=False)
    rr_temp: Optional[float] = Field(None, allow_inf_nan=False)
    lf_in: Optional[float] = Field(None, allow_inf_nan=False)
    lf_out: Optional[float] = Field(None, allow_inf_nan=False)
    rf_in: Optional[float] = Field(None, allow_inf_nan=False)
    rf_out: Optional[float] = Field(None, allow_inf_nan=False)
    lr_in: Optional[float] = Field(None, allow_inf_nan=False)
    lr_out: Optional[float] = Field(None, allow_inf_nan=False)
    rr_in: Optional[float] = Field(None, allow_inf_nan=False)
    rr_out: Optional[float] = Field(None, allow_inf_nan=False)
    lf_wear: Optional[float] = Field(None, ge=0, le=100)
    rf_wear: Optional[float] = Field(None, ge=0, le=100)
    lr_wear: Optional[float] = Field(None, ge=0, le=100)
    rr_wear: Optional[float] = Field(None, ge=0, le=100)
    valence: Optional[float] = Field(None, allow_inf_nan=False)
    rear_height: Optional[float] = Field(None, allow_inf_nan=False)
    time_of_day: str = Field("", pattern=r"^(([01]\d|2[0-3]):[0-5]\d)?$")
    sky: Literal["", "clear", "partly", "mostly", "overcast"] = ""
    air_temp: Optional[float] = Field(None, allow_inf_nan=False)
    humidity: Optional[float] = Field(None, ge=0, le=100)
    wind: Optional[float] = Field(None, ge=0, le=200)
    wind_dir: Literal["", "N", "NE", "E", "SE", "S", "SW", "W", "NW"] = ""
    fuel: Optional[float] = Field(None, ge=0, le=100)
    session: str = Field("", max_length=30)
    rubber: str = Field("", max_length=40)
    notes: str = Field("", max_length=2000)


class RunPatch(BaseModel):
    tried: Optional[str] = Field(None, max_length=40)
    verdict: Optional[Verdict] = None


Stamp = Field(ge=0, le=99999999999)


class FileRev(BaseModel):
    rev: int = Field(ge=1, le=100000)
    at: int = Stamp
    vals: dict[str, str]


class FileRun(RunBody):
    rev: int = Field(ge=1, le=100000)
    at: int = Stamp
    tried: str = Field("", max_length=40)
    verdict: Verdict = ""


class GarageFile(BaseModel):
    rev: int = Field(ge=1, le=100000)
    name: str = Field(max_length=200)
    folder: str = Field(max_length=80)
    data: str = Field(max_length=garage.MAX_FILE * 4 // 3 + 4)


class SetupFile(SetupBody):
    kind: Literal["setup-helper"]
    format: Literal[1]
    car: str
    author: str = Field("", max_length=40)
    rev: int = Field(ge=1, le=100000)
    revisions: list[FileRev] = Field(max_length=1000)
    runs: list[FileRun] = Field(max_length=5000)
    files: list[GarageFile] = Field([], max_length=1000)


# ---------- app ----------
app = FastAPI(title="Car Chief Setup Helper", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    # Other websites open in the same browser must not be able to change anything here.
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and (
            request.headers.get("sec-fetch-site") == "cross-site"
            or (origin and origin != f"http://{request.headers.get('host')}")):
        return JSONResponse({"detail": "Blocked a request from another site."}, 403)
    if int(request.headers.get("content-length") or 0) > 5_000_000:
        return JSONResponse({"detail": "That file is too big."}, 413)
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
    return r


@app.get("/healthz")
def healthz():
    return {"app": "setup-helper", "version": __version__}


@app.get("/api/me", dependencies=[Depends(allowed)])
def me(request: Request):
    with db() as c:
        r = c.execute("SELECT value FROM settings WHERE key='driver'").fetchone()
    return {"local": is_local(request), "driver": r[0] if r else "", "version": __version__}


@app.put("/api/settings", dependencies=[Depends(allowed)])
def save_settings(b: SettingsBody):
    with db() as c:
        c.execute("INSERT INTO settings VALUES('driver',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (b.driver.strip(),))
    return {"ok": True}


# ---------- pairing ----------
@app.post("/api/pairing", dependencies=[Depends(this_pc)])
def new_code(request: Request):
    with pair_lock:
        pairing.update(code=f"{secrets.randbelow(10**6):06d}", until=time.time() + CODE_LIFE, tries=0)
        port = request.url.port or 80
        return {"code": pairing["code"], "minutes": CODE_LIFE // 60, "urls": [f"http://{ip}:{port}" for ip in lan_ips()]}


@app.get("/api/qr.svg", dependencies=[Depends(this_pc)])
def qr(request: Request, n: int = 0):
    ips = lan_ips()
    if not 0 <= n < len(ips):
        raise HTTPException(404, "No network address.")
    svg = segno.make(f"http://{ips[n]}:{request.url.port or 80}", micro=False).svg_inline(scale=6, border=3, light="#fff")
    return Response(svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1) if "xmlns" not in svg else svg, media_type="image/svg+xml")


@app.post("/api/pair")
def pair(b: PairBody, request: Request, resp: Response):
    with pair_lock:
        if not pairing["code"] or time.time() > pairing["until"] or pairing["tries"] >= CODE_TRIES:
            raise HTTPException(400, "That code has expired. Get a new one in Settings on the PC.")
        if not hmac.compare_digest(re.sub(r"\D", "", b.code, flags=re.A), pairing["code"]):
            pairing["tries"] += 1
            raise HTTPException(400, "That code isn't right. Check the PC screen.")
    ua = request.headers.get("user-agent", "")
    name = next((n for n in ("iPad", "iPhone", "Android", "Windows") if n in ua), "iPad or Mac" if "Macintosh" in ua else "Device")
    tok = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("INSERT INTO devices(token,name,added) VALUES(?,?,?)", (sha(tok), name, int(time.time())))
    resp.set_cookie("device", tok, max_age=DEVICE_DAYS * 86400, httponly=True, samesite="lax")
    return {"ok": True}


@app.get("/api/devices", dependencies=[Depends(this_pc)])
def devices():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,name,added FROM devices ORDER BY id DESC")]


@app.delete("/api/devices/{did}", dependencies=[Depends(this_pc)])
def drop_device(did: int):
    with db() as c:
        c.execute("DELETE FROM devices WHERE id=?", (did,))
    return {"ok": True}


# ---------- setups ----------
def get_setup(c, sid):
    s = c.execute("SELECT * FROM setups WHERE id=?", (sid,)).fetchone()
    if not s:
        raise HTTPException(404, "Setup not found.")
    return s


def the_car(car_id, track_type):
    car = CARS.get(car_id)
    if not car:
        raise HTTPException(400, "This setup is for a car your version doesn't have. Update Car Chief and try again.")
    if track_type not in [t["id"] for t in car["track_types"]]:
        raise HTTPException(400, "Unknown track type.")
    return car


def clean(car, vals):
    known = {f"{s['id']}.{f[0]}" for s in car["sections"] for f in s["fields"]}
    return json.dumps({k: v.strip()[:30] for k, v in vals.items() if k in known and v.strip()}, sort_keys=True)


def setup_json(s, full=True):
    d = {k: s[k] for k in ("id", "author", "car", "name", "track", "track_type", "rev", "updated")}
    return d | {"notes": s["notes"], "vals": json.loads(s["vals"])} if full else d


def insert_setup(c, author, car, name, track, tt, notes, vals, rev=1):
    return c.execute("INSERT INTO setups(author,car,name,track,track_type,notes,vals,rev,updated) VALUES(?,?,?,?,?,?,?,?,?)",
                     (author, car, name, track, tt, notes, vals, rev, int(time.time()))).lastrowid


def add_rev(c, sid, rev, vals, at=None):
    c.execute("INSERT INTO revisions(setup_id,rev,vals,at) VALUES(?,?,?,?)", (sid, rev, vals, at or int(time.time())))


@app.get("/api/cars", dependencies=[Depends(allowed)])
def cars():
    return [{k: c[k] for k in ("id", "name", "track_types", "sections", "help", "sheet_checks", "conditions", "key_fields", "views", "steps", "pit")} | {
        "actions": {a["id"]: {k: a.get(k) for k in ("title", "how", "watch", "source", "corners", "corners_of")} for a in c["actions"]}} for c in CARS.values()]


@app.get("/api/setups", dependencies=[Depends(allowed)])
def list_setups():
    with db() as c:
        out = []
        for s in c.execute("SELECT * FROM setups ORDER BY updated DESC, id DESC").fetchall():
            runs = [(r["tried"], r["verdict"], json.loads(r["data"]))
                    for r in c.execute("SELECT * FROM runs WHERE setup_id=? ORDER BY id DESC", (s["id"],))]
            d = setup_json(s, False) | {"runs": len(runs), "best": min((r[2]["best_lap"] for r in runs if lap_seconds(r[2]["best_lap"])), key=lap_seconds, default="")}
            if runs:
                d["last"] = {"tried": runs[0][0], "verdict": runs[0][1]} | {k: runs[0][2][k] for k in ("entry", "center", "exit")}
            out.append(d)
        return out


def lap_seconds(t):
    """31.234 or 1:15.310 as seconds; 0 when it isn't a lap time."""
    m = re.fullmatch(r"\s*(?:(\d{1,2}):)?(\d{1,3}(?:\.\d+)?)\s*", t or "", re.A)
    return int(m[1] or 0) * 60 + float(m[2]) if m else 0


@app.post("/api/setups", dependencies=[Depends(allowed)])
def create_setup(b: SetupBody):
    vals = clean(the_car(b.car, b.track_type), b.vals)
    with db() as c:
        sid = insert_setup(c, "", b.car, b.name, b.track, b.track_type, b.notes, vals)
        add_rev(c, sid, 1, vals)
    return {"id": sid}


def full_setup(c, sid):
    s = get_setup(c, sid)
    revs = [{"rev": r["rev"], "at": r["at"], "vals": json.loads(r["vals"])}
            for r in c.execute("SELECT * FROM revisions WHERE setup_id=? ORDER BY id DESC", (sid,))]
    runs = [{"id": r["id"], "rev": r["rev"], "at": r["at"], "tried": r["tried"], "verdict": r["verdict"], **json.loads(r["data"])}
            for r in c.execute("SELECT * FROM runs WHERE setup_id=? ORDER BY id DESC", (sid,))]
    files = {r["rev"]: r["name"] for r in c.execute("SELECT rev,name FROM files WHERE setup_id=?", (sid,))}
    return setup_json(s) | {"revisions": revs, "runs": runs, "files": files}


@app.get("/api/setups/{sid}", dependencies=[Depends(allowed)])
def read_setup(sid: int):
    with db() as c:
        return full_setup(c, sid)


@app.put("/api/setups/{sid}", dependencies=[Depends(allowed)])
def update_setup(sid: int, b: SetupBody):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        s = get_setup(c, sid)
        vals = clean(the_car(s["car"], b.track_type), b.vals)
        if b.rev is not None and b.rev != s["rev"]:
            raise HTTPException(409, "This setup was changed on another device. Reopen it to see the latest numbers.")
        rev = s["rev"]
        if vals != s["vals"]:
            rev += 1
            add_rev(c, sid, rev, vals)
        c.execute("UPDATE setups SET name=?,track=?,track_type=?,notes=?,vals=?,rev=?,updated=? WHERE id=?",
                  (b.name, b.track, b.track_type, b.notes, vals, rev, int(time.time()), sid))
    return {"rev": rev}


@app.delete("/api/setups/{sid}", dependencies=[Depends(allowed)])
def delete_setup(sid: int):
    with db() as c:
        get_setup(c, sid)
        c.execute("DELETE FROM setups WHERE id=?", (sid,))
    return {"ok": True}


@app.post("/api/setups/{sid}/copy", dependencies=[Depends(allowed)])
def copy_setup(sid: int):
    with db() as c:
        s = get_setup(c, sid)
        new = insert_setup(c, s["author"], s["car"], s["name"][:73] + " (copy)", s["track"], s["track_type"], s["notes"], s["vals"])
        add_rev(c, new, 1, s["vals"])
        c.execute("INSERT INTO files SELECT ?,1,name,folder,data FROM files WHERE setup_id=? AND rev=?", (new, sid, s["rev"]))
    return {"id": new}


# ---------- sharing files ----------
@app.get("/api/setups/{sid}/export", dependencies=[Depends(allowed)])
def export_setup(sid: int):
    with db() as c:
        d = full_setup(c, sid)
        me_ = c.execute("SELECT value FROM settings WHERE key='driver'").fetchone()
        d["files"], room = [], 2_000_000
        for f in c.execute("SELECT * FROM files WHERE setup_id=? ORDER BY rev DESC", (sid,)):
            data = base64.b64encode(f["data"]).decode()
            room -= len(data)
            if room < 0:
                break  # keeps the file small enough to import; the newest versions matter most
            d["files"].append({"rev": f["rev"], "name": f["name"], "folder": f["folder"], "data": data})
    d["author"] = d["author"] or (me_[0] if me_ else "")
    for k in ("id", "updated"):
        d.pop(k)
    for r in d["runs"]:
        r.pop("id")
    fname = re.sub(r"[^A-Za-z0-9 _-]+", "", f"{d['track']} - {d['name']}").strip()[:90] or "setup"
    return Response(json.dumps({"kind": "setup-helper", "format": 1} | d, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{fname}.setup.json"'})


@app.post("/api/import", dependencies=[Depends(allowed)])
def import_setup(b: SetupFile):
    car = the_car(b.car, b.track_type)
    vals, actions = clean(car, b.vals), {a["id"] for a in car["actions"]}
    with db() as c:
        sid = insert_setup(c, b.author, b.car, b.name, b.track, b.track_type, b.notes, vals, b.rev)
        for r in reversed(b.revisions):  # files list newest first
            add_rev(c, sid, r.rev, clean(car, r.vals), r.at)
        if not b.revisions:
            add_rev(c, sid, b.rev, vals)
        for f in b.files:
            try:
                data = base64.b64decode(f.data, validate=True)
            except (binascii.Error, ValueError):
                continue
            if data and garage.fits(car, f.folder):
                c.execute("INSERT OR IGNORE INTO files VALUES(?,?,?,?,?)", (sid, f.rev, f.name, f.folder, data))
        for r in reversed(b.runs):
            tried = r.tried if r.tried in actions else ""
            c.execute("INSERT INTO runs(setup_id,rev,at,data,tried,verdict) VALUES(?,?,?,?,?,?)",
                      (sid, r.rev, r.at, RunBody(**r.model_dump(include=set(RunBody.model_fields))).model_dump_json(),
                       tried, r.verdict if tried else ""))
    return {"id": sid}


# ---------- iRacing ----------
def ask_iracing(fn):
    try:
        return fn()
    except iracing.NotRunning as e:
        raise HTTPException(409, str(e))
    except Exception:
        logging.getLogger("setup-helper").exception("Reading iRacing failed")
        raise HTTPException(502, "Car Chief couldn't read iRacing's data. Type it in for now.")


@app.get("/api/iracing", dependencies=[Depends(allowed)])
def live_conditions():
    return ask_iracing(iracing.read_conditions)


@app.get("/api/iracing/tires", dependencies=[Depends(allowed)])
def live_tires():
    return ask_iracing(iracing.read_tires)


def live_garage(car):
    g = ask_iracing(iracing.read_garage)
    if car["garage"]["car_path"] not in g["car_path"].lower():
        raise HTTPException(409, f"iRacing has the {g['car_name']} loaded. This setup is for the {car['name']}.")
    raw, extra = garage.read(car, g.pop("setup"))
    if not raw:
        raise HTTPException(409, "iRacing hasn't loaded a setup yet. Get in the car or open the garage, then try again.")
    return g, raw, extra


@app.get("/api/iracing/garage", dependencies=[Depends(allowed)])
def new_from_garage(car: str = "arca"):
    """Everything needed to start a new setup from what's in the garage."""
    if car not in CARS:
        raise HTTPException(400, "Unknown car.")
    g, raw, extra = live_garage(CARS[car])
    return g | {"vals": garage.compare(CARS[car], {}, raw)[0], "extra": extra}


@app.get("/api/setups/{sid}/garage", dependencies=[Depends(allowed)])
def compare_garage(sid: int):
    with db() as c:
        s = get_setup(c, sid)
        run = c.execute("SELECT tried, verdict FROM runs WHERE setup_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    car, old = CARS[s["car"]], json.loads(s["vals"])
    g, raw, extra = live_garage(car)
    vals, changes = garage.compare(car, old, raw)
    a = next((a for a in car["actions"] if run and run["tried"] == a["id"] and not run["verdict"]), None)
    return g | {"rev": s["rev"], "vals": vals, "changes": changes, "extra": extra, "trying": garage.progress(a, old, changes) if a else None}


@app.post("/api/setups/{sid}/file", dependencies=[Depends(allowed)])
def keep_file(sid: int):
    """Keeps a copy of the .sto file iRacing has loaded with the current version, if the two really match."""
    with db() as c:
        s = get_setup(c, sid)
    car = CARS[s["car"]]
    g, raw, _ = live_garage(car)
    if garage.compare(car, json.loads(s["vals"]), raw)[1]:
        raise HTTPException(409, f"iRacing's garage doesn't match version {s['rev']}. Load it from iRacing and save first.")
    if g["fixed"]:
        raise HTTPException(409, "This is a fixed setup, and iRacing doesn't give out a file for those.")
    if g["modified"]:
        raise HTTPException(409, "Save the setup in iRacing's garage too, then press Keep iRacing file on History.")
    try:
        data = garage.find_file(car, g["car_path"], g["name"])
    except garage.FileProblem as e:
        raise HTTPException(409, str(e))
    with db() as c:
        if get_setup(c, sid)["rev"] != s["rev"]:
            raise HTTPException(409, "This setup was changed on another device. Reopen it and try again.")
        c.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?)", (sid, s["rev"], g["name"], g["car_path"], data))
    return {"name": g["name"]}


@app.post("/api/setups/{sid}/file/{rev}/put", dependencies=[Depends(allowed)])
def put_in_iracing(sid: int, rev: int):
    with db() as c:
        s = get_setup(c, sid)
        f = c.execute("SELECT * FROM files WHERE setup_id=? AND rev=?", (sid, rev)).fetchone()
    if not f:
        raise HTTPException(404, "There's no iRacing file kept with that version.")
    try:
        return {"name": garage.put_file(CARS[s["car"]], f["folder"], f"{s['track']} {s['name']} v{rev}", f["data"])}
    except garage.FileProblem as e:
        raise HTTPException(409, str(e))
    except OSError:
        raise HTTPException(409, "Windows didn't let Car Chief save into iRacing's setups folder.")


# ---------- runs and advice ----------


@app.post("/api/setups/{sid}/runs", dependencies=[Depends(allowed)])
def add_run(sid: int, b: RunBody):
    with db() as c:
        s = get_setup(c, sid)
        rid = c.execute("INSERT INTO runs(setup_id,rev,at,data) VALUES(?,?,?,?)",
                        (sid, s["rev"], int(time.time()), b.model_dump_json())).lastrowid
        c.execute("UPDATE setups SET updated=? WHERE id=?", (int(time.time()), sid))
    return {"id": rid}


def get_run(c, rid):
    r = c.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
    if not r:
        raise HTTPException(404, "Run not found.")
    return r, get_setup(c, r["setup_id"])


def advice_for(c, r, s):
    prev = c.execute("SELECT data FROM runs WHERE setup_id=? AND id<? ORDER BY id DESC LIMIT 1", (s["id"], r["id"])).fetchone()
    worse = [x[0] for x in c.execute("SELECT tried FROM runs WHERE setup_id=? AND id<? AND verdict='worse'", (s["id"], r["id"]))]
    d = json.loads(r["data"])
    return advise(CARS[s["car"]], s["track_type"], d, d, json.loads(prev[0]) if prev else {}, worse)


@app.get("/api/runs/{rid}/advice", dependencies=[Depends(allowed)])
def run_advice(rid: int):
    with db() as c:
        return advice_for(c, *get_run(c, rid))


class AskBody(BaseModel):
    question: str = Field("", max_length=600)


@app.post("/api/runs/{rid}/prompt", dependencies=[Depends(allowed)])
def ask_text(rid: int, b: AskBody):
    """The setup, runs and question as plain text, to paste into any AI chat app. Nothing is sent from here."""
    with db() as c:
        r, s = get_run(c, rid)
        full, adv = full_setup(c, s["id"]), advice_for(c, r, s)
    full["runs"] = [x for x in full["runs"] if x["id"] <= rid]
    return {"text": build_prompt(CARS[s["car"]], full, adv, b.question)}


@app.post("/api/setups/{sid}/advice", dependencies=[Depends(allowed)])
def preview_advice(sid: int, b: RunBody):
    """Advice for a run that hasn't been saved yet."""
    with db() as c:
        s = get_setup(c, sid)
        prev = c.execute("SELECT data FROM runs WHERE setup_id=? ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
        worse = [x[0] for x in c.execute("SELECT tried FROM runs WHERE setup_id=? AND verdict='worse'", (sid,))]
    d = b.model_dump()
    return advise(CARS[s["car"]], s["track_type"], d, d, json.loads(prev[0]) if prev else {}, worse)


@app.patch("/api/runs/{rid}", dependencies=[Depends(allowed)])
def patch_run(rid: int, b: RunPatch):
    with db() as c:
        _, s = get_run(c, rid)
        if b.tried is not None:
            if b.tried and b.tried not in [a["id"] for a in CARS[s["car"]]["actions"]]:
                raise HTTPException(400, "Unknown change.")
            c.execute("UPDATE runs SET tried=?, verdict='' WHERE id=?", (b.tried, rid))
        if b.verdict is not None:
            c.execute("UPDATE runs SET verdict=? WHERE id=?", (b.verdict, rid))
    return {"ok": True}


@app.delete("/api/runs/{rid}", dependencies=[Depends(allowed)])
def delete_run(rid: int):
    with db() as c:
        get_run(c, rid)
        c.execute("DELETE FROM runs WHERE id=?", (rid,))
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/", StaticFiles(directory=STATIC))
