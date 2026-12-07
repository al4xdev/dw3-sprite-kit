"""A project -> a pack (.dwsp, dw2003recomp docs/definitive-edition/sprite-packs.md), checked first.

Each drawn step goes on screen where the project puts it: its script entry gets the drawing's frame and the offsets
that place it so. A drawing repaints the game's frame of that step when every step showing that frame (in any
animation of the file) shows this same drawing and it fits; otherwise it gets a frame of its own (the file grows).
The game draws a frame from its top-left corner, so the drawing stands on the frame's bottom, centred."""
import struct
from collections import defaultdict

from . import game, pfile
from .project import MAX_SIDE

REC_NEW, REC_PAINT, REC_ENTRY = 1, 2, 3


def _file_info(disc, fid):
    d = disc.read(fid)
    table = game.HERO_FILES[fid][1]
    anims = dict(pfile.anims(d, table))
    scripts, users, dims = {}, defaultdict(set), {}
    for sc in anims.values():
        for s in set(sc):
            scripts[s] = pfile.script(d, s)
            for e, (t, f, _, _) in enumerate(scripts[s]):
                if t > 0:
                    users[f].add((s, e))
    for f in users:
        _, w, h, _ = pfile.tim(d, f)
        dims[f] = (w, h)
    return d, anims, scripts, users, dims


def check(project, disc):
    """[(level, where, message)]: "error" stops a build, "warning" does not."""
    out = []
    pal = project.palette
    if len(pal) != 16:
        out.append(("error", "palette", f"{len(pal)} colours; a palette has 16 (index 0 transparent)"))
    unknown = [f for f in project.data.get("flags", []) if f not in game.FLAGS]
    if unknown:
        out.append(("error", "flags", f"unknown: {', '.join(unknown)}"))
    acts = {a["key"]: a for a in game.actions(disc)}
    shared = defaultdict(list)  # (file, script) -> [(key, slot)]
    for key, dirs in project.data["actions"].items():
        if key not in acts:
            out.append(("error", key, "not an animation of the hero's files"))
            continue
        act = acts[key]
        fid, anim = game.parse_key(key)
        d = disc.read(fid)
        scripts = dict(pfile.anims(d, game.HERO_FILES[fid][1]))[anim]
        for s in dirs:
            slot = int(s)
            where = f"{key} {act['name']} {game.SLOTS.get(slot, s)}"
            if slot not in game.SLOTS:
                out.append(("error", where, "not a direction slot (0-4)"))
                continue
            frames = project.frames(key, slot)
            steps = act["steps"][slot]
            if len(frames) > steps:
                out.append(("error", where, f"{len(frames)} frames for {steps} steps"))
            elif len(frames) < steps or any(f is None for f in frames):
                missing = steps - sum(1 for f in frames if f is not None)
                out.append(("warning", where, f"{missing} of {steps} steps not drawn: the game's frame stays there"))
            for i, f in enumerate(frames):
                if f is None:
                    continue
                if f.w > MAX_SIDE or f.h > MAX_SIDE:
                    out.append(("error", f"{where} step {i + 1}", f"{f.w}x{f.h}: at most {MAX_SIDE}x{MAX_SIDE}"))
                if not -32768 <= f.x <= 32767 or not -32768 <= f.y <= 32767:
                    out.append(("error", f"{where} step {i + 1}", "offset out of range"))
            shared[(fid, scripts[slot])].append((key, slot))
    for (fid, s), users in shared.items():
        drawn = {}
        for key, slot in users:
            drawn[(key, slot)] = [(f.x, f.y, f.w, f.h, f.pixels) if f else None for f in project.frames(key, slot)]
        if len({tuple(v) for v in drawn.values()}) > 1:
            names = ", ".join(f"{k} {game.SLOTS[sl]}" for k, sl in users)
            out.append(("warning", names, "these directions use the same script in the game and differ: "
                                          "the last one wins"))
    return out


def build(project, disc):
    """(pack bytes, report lines). Raises ValueError with the errors when check() finds any."""
    errors = [c for c in check(project, disc) if c[0] == "error"]
    if errors:
        raise ValueError("\n".join(f"{w}: {m}" for _, w, m in errors))
    clut = struct.pack("<16H", *project.palette)
    flags = 0
    for f in project.data.get("flags", []):
        flags |= game.FLAGS[f]
    records, report = [], []
    by_file = defaultdict(list)
    for key in project.data["actions"]:
        by_file[game.parse_key(key)[0]].append(key)
    for fid in game.HERO_FILES:
        if fid not in by_file:
            continue
        d, anims, scripts, users, dims = _file_info(disc, fid)
        n = pfile.count(d)
        assign = {}  # (script, entry) -> (drawing, x, y)
        for key in by_file[fid]:
            anim = game.parse_key(key)[1]
            for slot, frames in project.directions(key).items():
                s = anims[anim][slot]
                shown = [e for e, (t, *_) in enumerate(scripts[s]) if t > 0]
                for e, fr in zip(shown, frames):
                    if fr is not None:
                        assign[(s, e)] = ((fr.w, fr.h, fr.pixels), fr.x, fr.y)
        by_drawing = defaultdict(list)
        for se, (dr, x, y) in assign.items():
            by_drawing[dr].append((se, x, y))
        n_new = n_paint = 0
        template = next(f for f in sorted(dims) if dims[f] == (MAX_SIDE, MAX_SIDE))
        for dr, ents in by_drawing.items():
            dw, dh, px = dr
            chosen = None
            for f in sorted({scripts[s][e][1] for (s, e), _, _ in ents}):
                w, h = dims[f]
                if dw <= w and dh <= h and all(assign.get(u, (None,))[0] == dr for u in users[f]):
                    chosen = (f, w, h)
                    break
            if chosen is None:
                chosen = (n + n_new, MAX_SIDE, MAX_SIDE)
                n_new += 1
            f, w, h = chosen
            x0, y0 = (w - dw) // 2, h - dh
            img = bytearray(w * h)
            for y in range(dh):
                img[(y0 + y) * w + x0:(y0 + y) * w + x0 + dw] = px[y * dw:(y + 1) * dw]
            if f >= n:
                records.append(struct.pack("<BBHHBB", REC_NEW, 0, fid, template, w, h) + clut + bytes(img))
            else:
                n_paint += 1
                records.append(struct.pack("<BBHHBB", REC_PAINT, 0, fid, f, w, h) + clut + bytes(img))
            for (s, e), sx, sy in ents:
                records.append(struct.pack("<BBHHHHhh", REC_ENTRY, 0, fid, s, e, f, sx - x0, sy - y0))
        report.append(f"{game.HERO_FILES[fid][0]}: {len(assign)} steps, {n_paint} frames repainted, {n_new} new")
    pack = b"DWSP" + struct.pack("<III", 1, flags, len(records)) + b"".join(records)
    report.append(f"{len(records)} records, {len(pack)} bytes")
    return pack, report


def read_pack(data):
    """(flags, [records as dicts]) of a pack; for the tests and the frontend's checks."""
    if data[:4] != b"DWSP" or struct.unpack_from("<I", data, 4)[0] != 1:
        raise ValueError("not a DWSP v1 pack")
    flags, count = struct.unpack_from("<II", data, 8)
    p, out = 16, []
    for _ in range(count):
        t, _, fid = struct.unpack_from("<BBH", data, p)
        if t in (REC_NEW, REC_PAINT):
            f, w, h = struct.unpack_from("<HBB", data, p + 4)
            out.append({"type": t, "file": fid, "frame": f, "w": w, "h": h,
                        "clut": list(struct.unpack_from("<16H", data, p + 8)), "pixels": data[p + 40:p + 40 + w * h]})
            p += 40 + w * h
        elif t == REC_ENTRY:
            s, e, f, x, y = struct.unpack_from("<HHHhh", data, p + 4)
            out.append({"type": t, "file": fid, "script": s, "entry": e, "frame": f, "x": x, "y": y})
            p += 14
        else:
            raise ValueError(f"record type {t} at {p}")
    return flags, out


def _description(d):
    text = d.get("description", "")
    if d.get("author") and d["author"] not in text:
        text = (text + " " if text else "") + f"Art by {d['author']}."
    return text


def mod_files(project, pack):
    """{name: bytes} of the data mod (mod.json and the pack), for the settings directory's mods/<id>/."""
    import json
    d = project.data
    manifest = {"schema": 1, "id": d["mod_id"], "name": d["name"], "version": d.get("version", "1.0"),
                "kind": "data", "requires_port": 1, "description": _description(d),
                "sprites": {"pack": "sprites.dwsp"}}
    return {"mod.json": (json.dumps(manifest, indent=2) + "\n").encode(), "sprites.dwsp": pack}
