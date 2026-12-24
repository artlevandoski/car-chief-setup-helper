"""Runs Car Chief against a saved iRacing telemetry file, so the iRacing features can be tried without the sim.

    python tools/replay_ibt.py "C:/path/to/file.ibt"
    python tools/replay_ibt.py file.ibt --set "FrontBrakeBias: 65.0%=FrontBrakeBias: 64.0%"

It uses its own port (8195) and a temporary data folder, never your real setups or iRacing's setups folder.
--row 0 is the start of the file and --row -1 (the usual) is the end. --set replaces the first match in iRacing's
session text, to act out a garage change; repeat it for more. Stop with Ctrl+C.
"""
import argparse
import os
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def snapshot(ibt, out, row, swaps):
    """Rebuilds the part of iRacing's live memory that pyirsdk reads: header, channel list, session text, one row of data."""
    with open(ibt, "rb") as f:
        head = f.read(144)
        text_len, text_at, count, list_at, _, row_len = struct.unpack_from("6i", head, 16)
        data_at = struct.unpack_from("4i", head, 48)[1]
        f.seek(list_at)
        channels = f.read(144 * count)
        f.seek(text_at)
        text = f.read(text_len).split(b"\0")[0]
        rows = (os.path.getsize(ibt) - data_at) // row_len
        f.seek(data_at + (row % rows) * row_len)
        data = f.read(row_len)
    for s in swaps:
        old, new = (x.encode("cp1252") for x in s.split("=", 1))
        if old not in text:
            sys.exit(f"Not found in the session text: {old.decode('cp1252')}")
        text = text.replace(old, new, 1)
    text_new = 112 + len(channels)
    data_new = text_new + len(text) + 16
    header = struct.pack("12i", 2, 1, 60, 1, len(text), text_new, count, 112, 3, row_len, 0, 0)
    header += b"".join(struct.pack("4i", 7 + i, data_new, 0, 0) for i in range(3))
    Path(out).write_bytes(header.ljust(112, b"\0") + channels + text.ljust(len(text) + 16, b"\0") + data)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ibt")
    p.add_argument("--row", type=int, default=-1)
    p.add_argument("--set", action="append", default=[], metavar="OLD=NEW")
    p.add_argument("--port", type=int, default=8195)
    a = p.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        memory = os.path.join(tmp, "memory.bin")
        snapshot(a.ibt, memory, a.row, a.set)
        os.environ["SETUP_HELPER_DATA"] = os.path.join(tmp, "data")
        os.environ["CAR_CHIEF_SETUPS"] = os.path.join(tmp, "setups")
        os.makedirs(os.environ["CAR_CHIEF_SETUPS"])
        import irsdk
        import uvicorn
        from app import iracing
        from app.main import app

        def connect():
            ir = irsdk.IRSDK()
            if not ir.startup(test_file=memory):
                raise iracing.NotRunning("That telemetry file couldn't be read.")
            return ir
        iracing._connect = connect
        print(f"Car Chief with {os.path.basename(a.ibt)}: http://localhost:{a.port}")
        uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning", proxy_headers=False)


if __name__ == "__main__":
    main()
