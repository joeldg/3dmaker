import httpx
import pytest
from fastapi.testclient import TestClient

from maker import printers, slicers
from maker.build import build
from maker.printers import PrinterError, send, slice_part, sliced_state
from maker.server import create_app
from maker.slicers import SliceError

U1 = dict(name="U1", slicer="snapmaker", vendor="Snapmaker", machine="U1", process="Fine", filament="PLA",
          send="moonraker", host="192.168.1.50", api_key="k3y")


class FakePrinter:
    """Answers like Moonraker and remembers what it was asked to do."""
    def __init__(self, state="standby"):
        self.state, self.calls, self.uploaded = state, [], b""
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, req):
        self.calls.append(req.url.path)
        assert req.url.host == "192.168.1.50" and req.url.port == 7125 and req.headers["x-api-key"] == "k3y"
        if req.url.path == "/printer/info":
            return httpx.Response(200, json={"result": {"state": "ready"}})
        if req.url.path == "/printer/objects/query":
            return httpx.Response(200, json={"result": {"status": {"print_stats": {"state": self.state}}}})
        if req.url.path == "/server/files/upload":
            self.uploaded = req.read()
            return httpx.Response(201, json={"item": {"path": "test-cube--u1.gcode"}, "print_started": False})
        if req.url.path == "/printer/print/start":
            assert req.url.params["filename"] == "test-cube--u1.gcode"
            return httpx.Response(200, json={"result": "ok"})
        return httpx.Response(404)


@pytest.fixture
def ready(cube, slicer):
    build(cube)
    pid = printers.save(U1)
    slice_part(cube, "part", pid, slicer)
    return cube, pid


def test_profiles_are_flattened_in_the_slicers_own_order(slicer):
    s = slicer["snapmaker"]
    pla = s.ready("Snapmaker", "filament", "PLA")
    assert (pla["speed"], pla["temp"], pla["fan"]) == ("9", "210", "80")  # inherited, included, own
    assert "inherits" not in pla and "include" not in pla and pla["name"] == "PLA"
    o = s.options("Snapmaker", "U1")
    assert o["processes"] == ["Bad", "Fine"] and o["filaments"] == ["PLA"]
    assert (o["default_process"], o["default_filament"], o["bed"]) == ("Fine", "PLA", [270, 270, 270])
    assert s.machines() == [{"vendor": "Snapmaker", "name": "U1"}]


def test_slice_then_print(ready):
    cube, pid = ready
    s = sliced_state(cube, "part", pid, printers.get(pid))
    assert s == {"ready": True, "filename": "test-cube--u1.gcode", "time": "12m 5s", "grams": 3.4}
    p = FakePrinter()
    assert send(cube, "part", pid, transport=p.transport)["started"]
    assert p.calls[-2:] == ["/server/files/upload", "/printer/print/start"] and b"G28" in p.uploaded


@pytest.mark.parametrize("state", ["printing", "paused", "error", "unknown"])
def test_busy_or_faulted_printer_gets_nothing(ready, state):
    cube, pid = ready
    p = FakePrinter(state)
    with pytest.raises(PrinterError, match="Nothing was sent"):
        send(cube, "part", pid, transport=p.transport)
    assert "/server/files/upload" not in p.calls


def test_stale_slices_are_refused(ready):
    cube, pid = ready
    p = FakePrinter()
    build(cube, {"size": 21})
    with pytest.raises(PrinterError, match="part has changed"):
        send(cube, "part", pid, transport=p.transport)
    build(cube, {})
    assert sliced_state(cube, "part", pid, printers.get(pid))["ready"]
    printers.save({**U1, "process": "Bad"}, pid)
    with pytest.raises(PrinterError, match="setup has changed"):
        send(cube, "part", pid, transport=p.transport)
    assert p.calls == []


def test_unreachable_printer(ready):
    cube, pid = ready
    def down(req): raise httpx.ConnectError("no route")
    with pytest.raises(PrinterError, match="Can't reach"):
        send(cube, "part", pid, transport=httpx.MockTransport(down))


def test_too_big_and_slicer_failure(cube, slicer):
    pid = printers.save({**U1, "process": "Bad"})
    build(cube)
    with pytest.raises(SliceError, match="Nozzle too close"):
        slice_part(cube, "part", pid, slicer)
    build(cube, {"size": 300})
    with pytest.raises(PrinterError, match="bigger than"):
        slice_part(cube, "part", pid, slicer)


def test_bambu_goes_to_connect_or_the_slicer(cube, slicer, apps):
    build(cube)
    pid = printers.save({**U1, "name": "P1S", "send": "bambu"})
    slice_part(cube, "part", pid, slicer)
    opened = []
    r = send(cube, "part", pid, opener=opened.append, app_dirs=[apps], slicers=slicer)
    assert not r["started"] and opened[0][0] == "-a" and opened[0][2].endswith("test-cube--p1s.gcode.3mf")
    (apps / "Bambu Connect.app").mkdir()
    send(cube, "part", pid, opener=opened.append, app_dirs=[apps], slicers=slicer)
    assert opened[1][0].startswith("bambu-connect://import-file?path=%2F") and "&name=test-cube--p1s.gcode.3mf&version=1.0.0" in opened[1][0]


@pytest.mark.parametrize("host", ["", "http://x", "a b", "x/../y", "1.2.3.4:99999999"])
def test_bad_address(root, host):
    with pytest.raises(PrinterError, match="network address"):
        printers.save({**U1, "host": host})


def client(slicer, origin="http://127.0.0.1:8733"):
    return TestClient(create_app(8733, lambda: slicer), base_url="http://127.0.0.1:8733", headers={"origin": origin} if origin else {})


def test_web_routes(cube, slicer):
    c = client(slicer)
    assert c.get("/api/parts/test-cube").json()["built"] is False
    assert c.post("/api/parts/test-cube/build", json={"params": None}).status_code == 200
    assert c.get("/api/parts/test-cube/files/part.3mf").content[:2] == b"PK"
    r = c.post("/api/parts/test-cube/build", json={"params": {"size": 999}})
    assert r.status_code == 400 and "between" in r.json()["detail"]
    assert c.get("/api/parts/test-cube").json()["stale"] is False
    with (cube.path / "model.py").open("a") as f:
        f.write("# edited\n")
    assert c.get("/api/parts/test-cube").json()["stale"] is True
    pid = c.post("/api/printers", json=U1).json()["id"]
    assert "k3y" not in c.get("/api/printers").text
    t = {"slug": "test-cube", "variant": "part", "printer": pid}
    assert c.post("/api/slice", json=t).status_code == 200
    assert c.post("/api/print", json=t).json()["detail"] == "Confirm the print first."
    assert c.get("/api/parts/..%2f..%2fetc/files/part.stl").status_code in (400, 404)
    # editing without retyping the key keeps it
    c.put(f"/api/printers/{pid}", json={**U1, "api_key": ""})
    assert printers.get(pid)["api_key"] == "k3y"


def test_other_websites_cannot_reach_in(cube, slicer):
    evil = client(slicer, "https://evil.example")
    assert evil.post("/api/print", json={"slug": "x", "printer": "y", "confirmed": True}).status_code == 403
    assert evil.delete("/api/printers/u1").status_code == 403
    ok = client(slicer)
    assert ok.post("/api/print", content="{}", headers={"content-type": "text/plain"}).status_code == 403
    assert ok.get("/api/parts", headers={"host": "evil.example"}).status_code == 403
