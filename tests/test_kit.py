#!/usr/bin/env python3
"""The kit end to end with the disc's own frames (no art): a project drawn from them, the pack it builds applied by
simulate.py, an Aseprite sheet made from them and imported back, the web API, and the MCP server (when the `mcp` extra
is installed). Needs the disc: --disc PATH, $DW3_DISC, or the dw2003recomp checkout this kit sits in (iso/dw2003.cue).
Usage: python tests/test_kit.py [--disc PATH]"""
import argparse
import asyncio
import json
import os
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from spritekit import build, game, importers, pfile, simulate  # noqa: E402
from spritekit.disc import Disc  # noqa: E402
from spritekit.project import Frame, Project  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def mirrored(f):
    return Frame(f.x, f.y, f.w, f.h, bytes(f.pixels[y * f.w + f.w - 1 - x] for y in range(f.h) for x in range(f.w)))


def screen_of(f, pal):
    return {(f.x + i % f.w, f.y + i // f.w): pal[v] for i, v in enumerate(f.pixels) if v}


def find_disc(arg):
    for c in (arg, os.environ.get("DW3_DISC"), ROOT.parents[1] / "iso/dw2003.cue", ROOT.parent / "dw2003recomp/iso/dw2003.cue"):
        if c and Path(c).exists():
            return Path(c)
    return None


def test_build(disc, tmp):
    pal = game.palette_of(disc, game.KAILI_FILE, game.KAILI_TABLE)
    p = Project.create(tmp / "p", "Test", disc.path, pal, author="Tester")
    # The ladder's top, north-west: one game frame slides along many steps; each step gets a drawing of its own (the
    # game's frame of that step, mirrored, one pixel lower per step), so the file must grow.
    key, slot = "3CC:29", 3
    ref = game.reference(disc, 0x3CC, 29, slot)
    want = []
    for i, s in enumerate(ref):
        px = bytearray(s["pixels"])
        px[i] = 1  # a mark per step: as many drawings as steps, more than the game's frames there
        f = mirrored(Frame(s["x"], s["y"] + i, s["w"], s["h"], bytes(px))).trimmed()
        p.set_frame(key, slot, i, f, save=False)
        want.append(f)
    # Kick, south: two steps left to the game (null)
    kick = game.reference(disc, 0x3CB, 8, 0)
    for i in (0, 2):
        s = kick[i]
        p.set_frame("3CB:8", 0, i, Frame(s["x"] + 1, s["y"], s["w"], s["h"], s["pixels"]), save=False)
    p.save()
    errs = [c for c in build.check(p, disc) if c[0] == "error"]
    check(not errs, f"the project checks out: {errs}")
    pack, report = build.build(p, disc)
    flags, recs = build.read_pack(pack)
    check(flags == 1, "the pack is for Kaili (flag 1)")
    new = [r for r in recs if r["type"] == build.REC_NEW and r["file"] == 0x3CC]
    ap = simulate.Applied(disc, 0x3CC, recs)
    got = ap.steps(29, slot)
    check(len(new) > 0 and len({st["frame"] for st in got}) == len(ref),
          f"the ladder file grows ({len(new)} new frames): a frame per step")
    rgb = [tuple(pfile.rgb(c)) for c in pal]
    good = all(st["drawn"] and {k: tuple(pfile.rgb(v)) for k, v in simulate.screen(st).items()} == screen_of(w, rgb)
               for st, w in zip(got, want))
    check(good, "every ladder step shows its drawing where the project put it")
    other = simulate.Applied(disc, 0x3CC, [])
    same = all(simulate.screen(a) == simulate.screen(b) for anim in ap.anims if anim != 29 for s in range(5)
               for a, b in zip(ap.steps(anim, s), other.steps(anim, s)) if not a["drawn"])
    check(same, "the steps the project does not draw are the game's")
    kap = simulate.Applied(disc, 0x3CB, recs).steps(8, 0)
    check([k["drawn"] for k in kap[:3]] == [True, False, True], "a null step stays the game's")
    # The pack back into a project, and built again: the game shows the same
    q = Project.create(tmp / "q", "Round trip", disc.path, pal)
    importers.import_pack(q, disc, pack)
    _, recs2 = build.read_pack(build.build(q, disc)[0])
    same = all(simulate.screen(a) == simulate.screen(b) and a["drawn"] == b["drawn"]
               for fid in game.HERO_FILES for x, y in [(simulate.Applied(disc, fid, recs),
                                                         simulate.Applied(disc, fid, recs2))]
               for anim in x.anims for s in range(5) for a, b in zip(x.steps(anim, s), y.steps(anim, s)))
    check(same, "a pack imported back and built again shows the same")
    return p


def test_aseprite(disc, tmp, p):
    # A sheet made from Kaili's own idle and walk (P011MINO), cels 40x48 with the actor's point at (20, 40), a tag per
    # direction (W given as E: mirrored on import), and a slice "anchor".
    d = disc.read(game.KAILI_FILE)
    walk = dict(pfile.anims(d, game.KAILI_TABLE))[4]
    cw, ch, ax, ay = 40, 48, 20, 40
    pal = [tuple(pfile.rgb(c)) for c in p.palette]
    cels, tags, frames_want = [], [], {}
    for slot, name in ((0, "S"), (2, "E")):
        steps = [st for st in pfile.script(d, walk[slot]) if st[0] > 0]
        start = len(cels)
        for t, f, x, y in steps:
            clut, w, h, px = pfile.tim(d, f)
            cel = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            for i, v in enumerate(px):
                if v:
                    cel.putpixel((ax + x + i % w, ay + y + i // w), pal[v] + (255,))
            cels.append(cel)
            fr = Frame(x, y, w, h, px).trimmed()
            frames_want.setdefault(slot, []).append(mirrored(Frame(-(fr.x + fr.w), fr.y, fr.w, fr.h, fr.pixels))
                                                    if name == "E" else fr)
        tags.append({"name": name, "from": start, "to": len(cels) - 1, "direction": "forward"})
    sheet = Image.new("RGBA", (cw * len(cels), ch))
    for i, c in enumerate(cels):
        sheet.paste(c, (i * cw, 0))
    sheet.save(tmp / "sheet.png")
    meta = {"image": "sheet.png", "frameTags": tags,
            "slices": [{"name": "anchor", "keys": [{"frame": 0, "bounds": {"x": ax, "y": ay, "w": 1, "h": 1}}]}]}
    frames = [{"filename": f"{i}", "frame": {"x": i * cw, "y": 0, "w": cw, "h": ch}, "duration": 100}
              for i in range(len(cels))]
    (tmp / "sheet.json").write_text(json.dumps({"frames": frames, "meta": meta}))
    rep = importers.import_aseprite(p, "187:4", tmp / "sheet.json")
    got = {s: [(f.x, f.y, f.w, f.h, f.pixels) for f in p.frames("187:4", s)] for s in (0, 2)}
    want = {s: [(f.x, f.y, f.w, f.h, f.pixels) for f in fs] for s, fs in frames_want.items()}
    check(got[0] == want[0], "Aseprite: the S tag's frames land at the game's own offsets")
    check(got[2] == want[2], "Aseprite: an E tag comes in mirrored as W")
    check(not any("nearest" in r for r in rep), "Aseprite: the palette's colours stay exact")


def test_web(p):
    from spritekit.server import make_handler
    from spritekit.service import Service
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Service(p.root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(name, body=None, **q):
        url = f"{base}/api/{name}" + ("?" + "&".join(f"{k}={v}" for k, v in q.items()) if q else "")
        data = None if body is None else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(url, data=data)) as r:
            return json.loads(r.read())

    rev = call("rev")["rev"]
    call("frame", {"key": "3C9:23", "slot": 1, "step": 0, "frame": {"x": -1, "y": -2, "w": 2, "h": 2, "px": "1230"}})
    fr = call("frames", key="3C9:23", slot=1)[0]
    check(fr == {"x": -1, "y": -2, "w": 2, "h": 2, "px": "1230"} and call("rev")["rev"] == rev + 1,
          "web: a frame saved and read back; rev moves")
    check(len(call("reference", key="3C9:23", slot=1)) == len(call("frames", key="3C9:23", slot=1)),
          "web: as many project steps as the game's")
    with urllib.request.urlopen(base + "/") as r:
        check(b"dw3-sprite-kit" in r.read(), "web: the page is served")
    try:
        urllib.request.urlopen(base + "/../project.json")
        check(False, "web: a path outside web/ is refused")
    except urllib.error.HTTPError as e:
        check(e.code == 404, "web: a path outside web/ is refused")
    call("clear", {"key": "3C9:23", "slot": 1})
    httpd.shutdown()


async def test_mcp(p):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-m", "spritekit.cli", "mcp", str(p.root)],
                                   env={**os.environ, "PYTHONPATH": str(ROOT)})
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            await s.call_tool("set_frame", {"key": "3C9:25", "slot": 2, "step": 1, "x": 0, "y": -3,
                                            "rows": [".a.", "aba", ".a."]})
            text = (await s.call_tool("get_frames", {"key": "3C9:25", "slot": 2})).content[0].text
            check("step 2 (shown" in text and ".a.\naba\n.a." in text, "MCP: a frame written and read back as text")
            shot = (await s.call_tool("preview", {"key": "3C9:25", "slot": 2})).content[0]
            check(shot.type == "image", "MCP: the preview is an image")
            bad = await s.call_tool("get_frames", {"key": "nope", "slot": 0})
            err = getattr(bad, "is_error", getattr(bad, "isError", False))
            check(err and "not an animation" in bad.content[0].text, "MCP: a bad key is said, not crashed")
    p.reload()
    check(p.frames("3C9:25", 2)[1].pixels == bytes([0, 10, 0, 10, 11, 10, 0, 10, 0]), "MCP: the project has it")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disc")
    disc_path = find_disc(ap.parse_args().disc)
    if disc_path is None:
        print("skip: no disc (--disc, $DW3_DISC or ../../iso/dw2003.cue)")
        return 0
    disc = Disc(disc_path)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        p = test_build(disc, tmp)
        test_aseprite(disc, tmp, p)
        test_web(p)
        try:
            import mcp  # noqa: F401
        except ImportError:
            print("skip MCP: the `mcp` extra is not installed")
        else:
            asyncio.run(test_mcp(Project(p.root)))
    print("dw3-sprite-kit:", "FAIL" if FAILS else "pass")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
