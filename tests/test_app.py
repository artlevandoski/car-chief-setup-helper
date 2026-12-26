import os, tempfile
os.environ["SETUP_HELPER_DATA"] = tempfile.mkdtemp()
from fastapi.testclient import TestClient
from app.advisor import CARS, advise
from app.main import app, pairing

A = CARS["arca"]
def top(tt="intermediate", **f): return [x["id"] for x in advise(A, tt, f)["suggestions"]]

def test_advice():
    assert top(center="tight")[0] == "cross_down"
    assert top(center="loose")[0] == "cross_up"
    assert top(exit="loose")[0] == "rake_down"
    assert top(exit="tight")[0] == "rake_up"
    assert top(entry="loose")[0] == "cross_up"
    assert top(entry="tight")[0] == "toe_out"
    assert top(center="tight", exit="loose")[0] == "cross_down"
    assert top() == []
    assert not {"cross_down", "rake_up", "lr_soft"} & set(top("road", center="tight", exit="tight"))
    assert "skew_neg" in top("short", exit="loose") and "skew_neg" not in top("super", exit="loose")

def test_worse_goes_last_and_every_oval_combo_is_consistent():
    r = [x["id"] for x in advise(A, "short", {"center": "tight"}, marked_worse=["cross_down"])["suggestions"]]
    assert r[0] != "cross_down"
    eff = {a["id"]: a["effect"] for a in A["actions"]}
    for tt in ("super", "intermediate", "short", "road"):
        for e in ("tight", "ok"):
            for c in ("tight", "ok"):
                for x in ("tight", "ok"):
                    assert all(eff[i] == "loosen" for i in top(tt, entry=e, center=c, exit=x))

PC = dict(base_url="http://localhost:8095", client=("127.0.0.1", 5000))
LAN = dict(base_url="http://192.168.1.10:8095", client=("192.168.1.50", 5000))
BASE = {"name": "Race", "track": "Daytona", "track_type": "super", "vals": {"front.cross": "50.1", "bad.key": "x"}}

def test_pairing():
    pc, pad = TestClient(app, **PC), TestClient(app, **LAN)
    assert pc.get("/api/me").json()["local"]
    for path in ("/api/me", "/api/setups", "/api/cars", "/api/setups/1/export"):
        assert pad.get(path).status_code == 401
    # a tunnel or a rebound DNS name reaches loopback with a foreign host name: not trusted
    assert TestClient(app, base_url="http://evil.test:8095", client=("127.0.0.1", 1)).get("/api/me").status_code == 401
    assert pad.post("/api/pair", json={"code": ""}).status_code == 400
    code = pc.post("/api/pairing").json()["code"]
    wrong = "000000" if code != "000000" else "111111"
    assert pad.post("/api/pair", json={"code": wrong}).status_code == 400
    assert pad.post("/api/pair", json={"code": code[:3] + " " + code[3:]}).status_code == 200
    assert pad.get("/api/me").json()["local"] is False
    assert pad.post("/api/pairing").status_code == 403 and pad.get("/api/devices").status_code == 403
    d = pc.get("/api/devices").json()
    pc.delete(f"/api/devices/{d[0]['id']}")
    assert pad.get("/api/me").status_code == 401
    for _ in range(10): pad.post("/api/pair", json={"code": wrong})
    assert pad.post("/api/pair", json={"code": code}).status_code == 400
    code = pc.post("/api/pairing").json()["code"]
    pairing["until"] = 0
    assert pad.post("/api/pair", json={"code": code}).status_code == 400

def test_other_websites_blocked():
    pc = TestClient(app, **PC)
    assert pc.post("/api/pairing", headers={"origin": "https://evil.test"}).status_code == 403
    assert pc.post("/api/pairing", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert pc.post("/api/pairing", headers={"origin": "http://localhost:8095"}).status_code == 200

def test_setup_export_import():
    pc = TestClient(app, **PC)
    pc.put("/api/settings", json={"driver": "Driver A"})
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    rid = pc.post(f"/api/setups/{sid}/runs", json={"center": "tight", "track_temp": 90}).json()["id"]
    pc.patch(f"/api/runs/{rid}", json={"tried": "cross_down"}); pc.patch(f"/api/runs/{rid}", json={"verdict": "worse"})
    r2 = pc.post(f"/api/setups/{sid}/runs", json={"center": "tight"}).json()["id"]
    assert pc.get(f"/api/runs/{r2}/advice").json()["suggestions"][0]["id"] != "cross_down"
    up = BASE | {"vals": {"front.cross": "49.8"}, "rev": 1}
    assert pc.put(f"/api/setups/{sid}", json=up).json()["rev"] == 2
    assert pc.put(f"/api/setups/{sid}", json=up).status_code == 409
    r = pc.get(f"/api/setups/{sid}/export")
    assert 'filename="Daytona - Race.setup.json"' in r.headers["content-disposition"]
    f = r.json()
    new = pc.post("/api/import", json=f).json()["id"]
    a, b = pc.get(f"/api/setups/{sid}").json(), pc.get(f"/api/setups/{new}").json()
    strip = lambda d: [{k: v for k, v in x.items() if k != "id"} for x in d["runs"]]
    assert b["author"] == "Driver A" and a["vals"] == b["vals"] and a["revisions"] == b["revisions"] and strip(a) == strip(b)
    for bad in ({}, {"kind": "other"}, f | {"format": 9}, f | {"runs": [{"center": "sideways"}]}):
        assert pc.post("/api/import", json=bad).status_code == 422
    assert pc.post("/api/import", json=f | {"car": "spaceship"}).status_code == 400
    assert pc.delete(f"/api/setups/{sid}").status_code == 200 and pc.get(f"/api/setups/{sid}").status_code == 404


# ---------- what each setting does ----------
def test_every_setting_is_explained_once():
    keys = [f"{s['id']}.{f[0]}" for s in A["sections"] for f in s["fields"]]
    assert sorted(k for e in A["help"] for k in e["for"]) == sorted(keys)
    for e in A["help"]:
        assert e["source"] in ("manual", "general") and e["what"]
        assert ("up" in e) == ("down" in e) and (e.get("up") or e.get("tip"))
        assert e.get("up_effect") in (None, "loosen", "tighten")
    for c in A["sheet_checks"]:
        assert c["a"] in keys and (isinstance(c["b"], (int, float)) or c["b"] in keys)

def test_guide_agrees_with_advice():
    up = {k: e.get("up_effect") for e in A["help"] for k in e["for"]}
    act = {a["id"]: a["effect"] for a in A["actions"]}
    flip = {"loosen": "tighten", "tighten": "loosen"}
    assert act["cross_up"] == up["front.cross"] == up["lf.perch"] == up["rr.perch"] == flip[up["rf.perch"]] == flip[up["lr.perch"]]
    assert act["lr_stiff"] == up["lr.spring"] and act["farb_stiff"] == up["front.farb_dia"] and act["rake_up"] == up["rr.trackbar"]
    assert act["bias_fwd"] == up["front.brake_bias"] and act["toe_out"] == flip[up["lf.toe"]] and act["rarb_stiff"] == up["rear.rarb_dia"]

def test_question_text_and_old_ai_data_removed():
    from app import main
    pc = TestClient(app, **PC)
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    pc.put(f"/api/setups/{sid}", json=BASE | {"vals": {"front.cross": "49.8"}, "rev": 1})
    rid = pc.post(f"/api/setups/{sid}/runs", json={"center": "tight", "notes": "pushes bad"}).json()["id"]
    text = pc.post(f"/api/runs/{rid}/prompt", json={"question": "why push?"}).json()["text"]
    for want in ("Cross weight %: 49.8", "Take out crossweight", "pushes bad", "why push?", "WHAT EACH SETTING DOES", "50.1 to 49.8"):
        assert want in text
    assert pc.get("/api/ai").status_code == 404
    import sqlite3, subprocess, sys, tempfile
    d = tempfile.mkdtemp()
    c = sqlite3.connect(d + "/setup-helper.db")
    c.executescript("CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT); INSERT INTO settings VALUES('ai_key','raw:x'),('driver','Me'); CREATE TABLE ai_notes(id INTEGER)")
    c.close()
    subprocess.run([sys.executable, "-c", "import app.main"], env=dict(os.environ, SETUP_HELPER_DATA=d), check=True)
    c = sqlite3.connect(d + "/setup-helper.db")
    assert c.execute("SELECT key FROM settings").fetchall() == [("driver",)]
    assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='ai_notes'").fetchone()
    c.close()


# ---------- iRacing conditions ----------
FAKE = {"TrackTempCrew": 40.0, "AirTemp": 25.0, "RelativeHumidity": 0.55, "WindVel": 4.4704, "WindDir": 4.712, "Skies": 1, "SessionTimeOfDay": 70200.0,
        "FuelLevel": 37.85, "LapBestLapTime": 31.234, "SessionNum": 1, "WeekendInfo": {"TrackDisplayName": "Charlotte Motor Speedway"},
        "SessionInfo": {"Sessions": [{"SessionNum": 0, "SessionType": "Practice"}, {"SessionNum": 1, "SessionType": "Race", "SessionTrackRubberState": "moderate usage"}]}}

class FakeSim(dict):
    closed = False
    def __missing__(self, k): return None
    def shutdown(self): self.closed = True

def test_read_from_iracing(monkeypatch):
    from app import iracing
    pc, sim = TestClient(app, **PC), FakeSim(FAKE)
    assert TestClient(app, **LAN).get("/api/iracing").status_code == 401
    monkeypatch.setattr(iracing, "_connect", lambda: sim)
    r = pc.get("/api/iracing").json()
    assert r == {"track": "Charlotte Motor Speedway", "values": {"track_temp": 104, "air_temp": 77, "humidity": 55, "wind": 10, "wind_dir": "W", "sky": "partly",
        "time_of_day": "19:30", "fuel": 10.0, "best_lap": "31.234", "session": "Race", "rubber": "moderate usage"}} and sim.closed
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    assert pc.post(f"/api/setups/{sid}/runs", json=r["values"]).status_code == 200  # everything it reads can be saved
    run = pc.get(f"/api/setups/{sid}").json()["runs"][0]
    assert run["sky"] == "partly" and run["fuel"] == 10
    assert iracing.convert(FakeSim())["values"] == {}  # nothing available, nothing invented
    def boom(): raise RuntimeError
    monkeypatch.setattr(iracing, "_connect", boom)
    assert pc.get("/api/iracing").status_code == 502
    monkeypatch.undo()
    assert pc.get("/api/iracing").status_code == 409

def test_condition_changes_are_pointed_out():
    a = {"time_of_day": "13:00", "sky": "clear", "wind": 2, "track_temp": 120, "fuel": 18}
    b = {"time_of_day": "19:30", "sky": "overcast", "wind": 12, "track_temp": 90, "fuel": 17}
    text = " ".join(c["text"] for c in advise(A, "short", {}, b, a)["checks"])
    for want in ("30° cooler", "less crossweight", "10 mph more wind", "clear to overcast", "1:00 PM to 7:30 PM"): assert want in text
    assert "fuel" not in text
    assert advise(A, "short", {}, a, a)["checks"] == [] and advise(A, "short", {}, {"time_of_day": "23:50"}, {"time_of_day": "00:10"})["checks"] == []


# ---------- new look ----------
def test_garage_summary_and_live_advice():
    from app.main import lap_seconds
    assert lap_seconds("1:15.310") == 75.31 and lap_seconds("31.234") == 31.234 and lap_seconds("fast") == lap_seconds("") == 0
    pc = TestClient(app, **PC)
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    row = lambda: next(s for s in pc.get("/api/setups").json() if s["id"] == sid)
    assert row()["runs"] == 0 and "last" not in row() and row()["best"] == ""
    a = pc.post(f"/api/setups/{sid}/advice", json={"center": "tight"}).json()["suggestions"][0]
    assert a["id"] == "cross_down" and a["corners"] == ["Lower", "Raise", "Raise", "Lower"]
    assert row()["runs"] == 0  # looking at advice saves nothing
    pc.post(f"/api/setups/{sid}/runs", json={"best_lap": "49.900"})
    pc.post(f"/api/setups/{sid}/runs", json={"best_lap": "49.870", "exit": "loose"})
    pc.post(f"/api/setups/{sid}/runs", json={"best_lap": "50.100", "center": "tight"})
    assert row()["best"] == "49.870" and row()["runs"] == 3 and row()["last"]["center"] == "tight"
    assert pc.get("/api/setups").json()[0]["id"] == sid

def test_every_setting_has_a_place_on_the_sheet():
    keys = {f"{s['id']}.{f[0]}" for s in A["sections"] for f in s["fields"]}
    shown = set()
    for v in A["views"]:
        for s in A["sections"]:
            if s["id"] in v.get("sections", []) or s.get("corner"):
                shown |= {f"{s['id']}.{f[0]}" for f in s["fields"] if s["id"] in v.get("sections", []) or f[0] in v.get("fields", [])}
    assert shown == keys and set(A["key_fields"]) <= keys
    assert set(A["steps"]) <= {k.split(".")[1] for k in keys}

def test_tire_temps_against_feel():
    t = {"rf_temp": 215, "rr_temp": 198}
    say = lambda c: advise(A, "intermediate", {"center": c}, {**t, "center": c})["checks"][0]["text"]
    assert "crossweight should help" in say("tight") and "doesn't match" in say("ok")


# ---------- 0.6.0: driver tips, pit card, track bar ends, tire readings ----------
def test_driver_tips_only_where_they_apply():
    d = lambda **f: [(x["phase"]) for x in advise(A, "short", f)["driver"]]
    assert d(entry="tight") == ["entry"] and d(entry="loose", exit="tight") == ["entry", "exit"]
    assert d(center="tight") == [] and d() == []

def test_left_track_bar_end_is_for_entry():
    assert "bar_left_up" in top(entry="tight") and "bar_left_down" in top(entry="loose")
    assert top(entry="tight")[0] == "toe_out" and top(entry="loose")[0] == "cross_up"
    for f in ({"exit": "tight"}, {"exit": "loose"}, {"center": "tight"}, {}):
        assert not {"bar_left_up", "bar_left_down"} & set(top(**f))
    assert "bar_left_up" in top(entry="tight", exit="loose")
    assert not {"bar_left_up"} & set(top("road", entry="tight"))

def test_pit_card_agrees_with_the_garage():
    titles = {a["id"]: a for a in A["actions"]}
    up = {k: e.get("up_effect") for e in A["help"] for k in e["for"]}
    for way, effect in (("tight", "loosen"), ("loose", "tighten")):
        assert all(titles[i]["effect"] == effect for r in A["pit"][way] for i in r["actions"])
    assert up["lr.perch"] == "loosen" and up["rr.perch"] == "tighten" and up["rr.psi"] == "loosen"
    assert "left rear perch number up" in A["pit"]["tight"][0]["how"] and A["pit"]["tight"][1]["do"] == "Add air"

def test_tire_readings():
    say = lambda tt="short", **r: " ".join(c["text"] for c in advise(A, tt, r, r)["checks"])
    assert "Right front has 8 points less tread" in say(rf_wear=80, rr_wear=88) and "fits the tight" in say(rf_wear=80, rr_wear=88, center="tight")
    assert "Right rear has 9 points less tread" in say(rf_wear=90, rr_wear=81) and "within 5 points" in say(rf_wear=90, rr_wear=86)
    assert "hotter on the outside" in say(rf_in=200, rf_out=212) and "leaning too far" in say(rr_in=230, rr_out=200) and "look reasonable" in say(rf_in=210, rf_out=200)
    assert say("road", rf_wear=80, rr_wear=88, rf_in=200, rf_out=212) == ""
    pc = TestClient(app, **PC)
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    assert pc.post(f"/api/setups/{sid}/runs", json={"rf_wear": 101}).status_code == 422
    rid = pc.post(f"/api/setups/{sid}/runs", json={"entry": "loose", "rf_wear": 90, "rr_wear": 80, "rf_in": 210, "lf_in": 158, "lr_wear": 97}).json()["id"]
    assert pc.get(f"/api/runs/{rid}/advice").json()["driver"][0]["phase"] == "entry"
    text = pc.post(f"/api/runs/{rid}/prompt", json={}).json()["text"]
    assert "RR tread left % 80" in text and "LF inside F 158" in text and "LR tread left % 97" in text and "Driving tip already shown for entry" in text
    f = pc.get(f"/api/setups/{sid}/export").json()
    new = pc.post("/api/import", json=f).json()["id"]
    r = pc.get(f"/api/setups/{new}").json()["runs"][0]
    assert (r["rr_wear"], r["lf_in"], r["lr_wear"]) == (80, 158, 97)

def test_runs_saved_by_older_versions_still_work():
    from app import main
    pc = TestClient(app, **PC)
    sid = pc.post("/api/setups", json=BASE).json()["id"]
    with main.db() as c:
        rid = c.execute("INSERT INTO runs(setup_id,rev,at,data) VALUES(?,1,1,?)", (sid, '{"entry":"ok","center":"tight","exit":"ok","best_lap":"","notes":"","rf_temp":215,"rr_temp":198}')).lastrowid
    assert pc.get(f"/api/runs/{rid}/advice").status_code == 200 and pc.post(f"/api/runs/{rid}/prompt", json={}).status_code == 200
    assert pc.get("/api/setups").status_code == 200 and pc.post("/api/import", json=pc.get(f"/api/setups/{sid}/export").json()).status_code == 200


# ---------- 0.7.0: iRacing's garage, from a real Daytona telemetry file ----------
import copy, json, pathlib
import pytest
from app import garage, iracing

DAYTONA = json.loads((pathlib.Path(__file__).parent / "garage_daytona.json").read_text())
CAR = "stockcars2 arcachevy25"

@pytest.fixture
def sim(monkeypatch, tmp_path):
    """A stand-in for iRacing whose garage the test can change."""
    monkeypatch.setenv("CAR_CHIEF_SETUPS", str(tmp_path))
    (tmp_path / CAR / "league").mkdir(parents=True)
    (tmp_path / CAR / "league" / "mine.sto").write_bytes(b"one")
    g = {"setup": copy.deepcopy(DAYTONA), "car_path": CAR, "car_name": "ARCA Chevrolet SS", "name": "mine.sto", "modified": False,
         "fixed": False, "track": "Daytona International Speedway", "track_type": "super", "dir": tmp_path / CAR}
    monkeypatch.setattr(iracing, "read_garage", lambda: {k: copy.deepcopy(v) for k, v in g.items() if k != "dir"})
    return g

def test_every_garage_setting_is_read():
    raw, extra = garage.read(A, DAYTONA)
    sheet = {f"{s['id']}.{f[0]}" for s in A["sections"] for f in s["fields"]}
    assert extra == [] and sheet - set(raw) == {"rear.rarb_attach", "rear.rarb_dia", "rear.rarb_preload"}
    v, _ = garage.compare(A, {}, raw)
    assert (v["lf.psi"], v["rf.psi"], v["lr.spring"], v["rr.spring"], v["rf.spring"]) == ("30.0 psi", "52.0 psi", "800", "3000", "8500")
    assert (v["front.cross"], v["front.steer_ratio"], v["lf.camber"], v["rr.camber"], v["rear.gear"]) == ("53.7%", "10:1", "+5.0", "-1.9", "3.15")
    assert (v["lf.perch"], v["lr.trackbar"], v["lr.toe"], v["front.farb_attach"]) == ('-6.50"', '5.87"', '0.00"', "Attached")
    assert garage.compare(A, v, raw)[1] == []

def test_typed_numbers_that_match_are_left_alone():
    raw, _ = garage.read(A, DAYTONA)
    typed = {"front.cross": "53.7", "lf.psi": "30", "lf.perch": '-6 1/2"', "lr.trackbar": '5 7/8"', "rf.spring": "8500 lbs/in", "front.farb_dia": '2.000"', "front.steer_ratio": "10:1"}
    out, ch = garage.compare(A, typed, raw)
    assert not [c for c in ch if c["from"]] and out["lf.perch"] == '-6 1/2"'
    for k, v in {"lf.psi": "30.5", "lf.perch": '-6.625"', "rf.spring": "8450", "front.cross": "53.6", "lf.camber": "+4.9"}.items():
        assert [c["key"] for c in garage.compare(A, {k: v}, raw)[1] if c["from"]] == [k]

def test_every_change_has_moves_that_agree_with_its_effect():
    up = {k: e.get("up_effect") for e in A["help"] for k in e["for"]}
    for a in A["actions"]:
        assert a["moves"]
        for k, way in a["moves"].items():
            if up.get(k) and len(a["moves"]) != 2:
                assert (up[k] == a["effect"]) == (way > 0), (a["id"], k)

def test_garage_checks_off_the_change_being_tried(sim):
    pc = TestClient(app, **PC)
    g = pc.get("/api/iracing/garage").json()
    assert g["track_type"] == "super" and len(g["vals"]) == 57
    sid = pc.post("/api/setups", json={"track": g["track"], "name": "t", "track_type": "super", "vals": g["vals"]}).json()["id"]
    rid = pc.post(f"/api/setups/{sid}/runs", json={"center": "tight"}).json()["id"]
    pc.patch(f"/api/runs/{rid}", json={"tried": "cross_down"})
    see = lambda: pc.get(f"/api/setups/{sid}/garage").json()
    assert {x["state"] for x in see()["trying"]["steps"]} == {"todo"} and see()["changes"] == []
    ch = sim["setup"]["Chassis"]
    ch["LeftFront"]["SpringPerchOffset"], ch["RightFront"]["SpringPerchOffset"] = "-168 mm", "-94 mm"
    ch["LeftFront"]["RideHeight"], ch["Front"]["FrontBrakeBias"] = "129 mm", "64.0%"
    r = see()
    assert {x["key"]: x["state"] for x in r["trying"]["steps"]} == {"lf.perch": "done", "rf.perch": "wrong", "lr.perch": "todo", "rr.perch": "todo"}
    assert r["trying"]["others"] == ["front.brake_bias"]
    sim["car_path"] = "stockcars2 camry2015"
    assert pc.get(f"/api/setups/{sid}/garage").status_code == 409

def test_setup_files_are_kept_only_when_they_match_and_never_replaced(sim):
    pc = TestClient(app, **PC)
    v = pc.get("/api/iracing/garage").json()["vals"]
    sid = pc.post("/api/setups", json={"track": "Daytona", "name": "../../x", "track_type": "super", "vals": v}).json()["id"]
    keep = lambda: pc.post(f"/api/setups/{sid}/file")
    for k in ("fixed", "modified"):
        sim[k] = True; assert keep().status_code == 409; sim[k] = False
    sim["setup"]["Chassis"]["Front"]["CrossWeight"] = "53.0%"; assert keep().status_code == 409; sim["setup"]["Chassis"]["Front"]["CrossWeight"] = "53.7%"
    sim["name"] = "gone.sto"; assert keep().status_code == 409; sim["name"] = "mine.sto"
    (sim["dir"] / "mine.sto").write_bytes(b"two"); assert keep().status_code == 409; (sim["dir"] / "mine.sto").unlink()
    assert keep().status_code == 200
    put = lambda i=sid: pc.post(f"/api/setups/{i}/file/1/put")
    name = put().json()["name"]
    ours = sim["dir"] / "Car Chief"
    assert (ours / name).read_bytes() == b"one" and put().json()["name"] == name and len(list(ours.iterdir())) == 1
    (ours / name).write_bytes(b"driver's own edit")
    assert put().json()["name"] != name and (ours / name).read_bytes() == b"driver's own edit"
    assert pc.post(f"/api/setups/{sid}/file/2/put").status_code == 404
    f = pc.get(f"/api/setups/{sid}/export").json()
    new = pc.post("/api/import", json=f).json()["id"]
    assert put(new).status_code == 200 and pc.get(f"/api/setups/{new}").json()["files"] == {"1": "mine.sto"}
    for bad in ("..", "../arca", "arca/../..", "C:arca", "arca ", "stockcars2 camry2015"):
        f["files"][0]["folder"] = bad
        assert pc.get(f"/api/setups/{pc.post('/api/import', json=f).json()['id']}").json()["files"] == {}
    f.pop("files"); assert pc.post("/api/import", json=f).status_code == 200  # files exported by 0.6 and earlier
    assert TestClient(app, base_url="http://192.168.1.5:8095", client=("192.168.1.9", 5)).post(f"/api/setups/{sid}/file/1/put").status_code == 401

def test_tires_before_any_reading():
    class Sim(dict):
        def __getitem__(self, k): return self.get(k)
    full = Sim({f"{t}{n}{x}": v for t in ("RF", "RR") for n, v in (("tempC", 85.0), ("wear", 0.99)) for x in "LMR"})
    assert iracing.tires(full) == {"rf_in": 185, "rf_temp": 185, "rf_out": 185, "rf_wear": 99.0, "rr_in": 185, "rr_temp": 185, "rr_out": 185, "rr_wear": 99.0}
    # Inside is the edge nearest the car: the right edge on left side tires. A tire that hasn't been measured is left out.
    left = Sim(full | {f"LF{n}{x}": v for x, c, w in (("L", 90.0, 0.97), ("M", 80.0, 0.98), ("R", 70.0, 0.99)) for n, v in (("tempC", c), ("wear", w))})
    got = iracing.tires(left)
    assert (got["lf_in"], got["lf_temp"], got["lf_out"], got["lf_wear"]) == (158, 176, 194, 98.0) and got["rr_in"] == 185 and "lr_in" not in got
    assert iracing.tires(Sim()) == {} and iracing.tires(Sim({k: (1.0 if "wear" in k else 23.0) for k in full})) == {}


def test_this_version_has_a_whats_new_list():
    from app import __version__
    text = (pathlib.Path(__file__).parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split(f"\n## {__version__} (", 1)[1].split("\n## ", 1)[0]
    assert "\n- " in section
