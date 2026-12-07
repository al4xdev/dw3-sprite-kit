"""The kit's operations on one project, as plain data: the web frontend's API and the MCP server both call these, so
an artist in the browser and an agent over MCP edit the same files the same way (and the browser sees the agent's
changes: project.json's "rev" moves with each save).

Frames travel as {x, y, w, h, px}: px one hex digit per pixel (palette index, 0 transparent), row by row."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import build, game, importers, preview
from .disc import Disc
from .project import Frame, Project


def frame_out(f):
    if f is None:
        return None
    return {"x": f.x, "y": f.y, "w": f.w, "h": f.h, "px": _hex(f.pixels)}


def _hex(px):
    return "".join("0123456789abcdef"[v & 15] for v in px)


def frame_in(j):
    if j is None:
        return None
    w, h, px = int(j["w"]), int(j["h"]), str(j["px"])
    if len(px) != w * h:
        raise ValueError(f"a {w}x{h} frame has {w * h} pixels, not {len(px)}")
    return Frame(int(j["x"]), int(j["y"]), w, h, bytes(int(c, 16) for c in px))


def default_settings_dir():
    """Where the game keeps its settings (and the user's data mods): the launcher's SDL pref path."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / "dw2003"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "dw2003"


class Service:
    def __init__(self, root):
        self.project = Project(root)
        self.disc = Disc(self.project.data["disc"])
        self._actions = game.actions(self.disc)

    def _fresh(self):
        self.project.reload()
        return self.project

    def _key(self, key):
        if key not in {a["key"] for a in self._actions}:
            raise ValueError(f"{key}: not an animation of the hero's files (see actions)")
        return key

    # ---- reading ----
    def info(self):
        p = self._fresh()
        d = p.data
        return {"name": d["name"], "author": d.get("author", ""), "mod_id": d["mod_id"],
                "description": d.get("description", ""), "flags": d.get("flags", []), "rev": d.get("rev", 0),
                "root": str(p.root), "disc": d["disc"], "game": d.get("game", ""),
                "settings_dir": d.get("settings_dir", "") or str(default_settings_dir()),
                "palette": [list(c) for c in p.palette_rgb()], "palette555": p.palette,
                "slots": game.SLOT_NAMES, "files": {f"{k:03X}": v[2] for k, v in game.HERO_FILES.items()}}

    def rev(self):
        return self._fresh().data.get("rev", 0)

    def actions(self):
        p = self._fresh()
        out = []
        for a in self._actions:
            drawn = {}
            for slot in range(5):
                frames = p.data["actions"].get(a["key"], {}).get(str(slot), [])
                drawn[slot] = sum(1 for f in frames if f is not None)
            out.append({**a, "drawn": drawn})
        return out

    def frames(self, key, slot):
        p = self._fresh()
        act = next(a for a in self._actions if a["key"] == self._key(key))
        frames = p.frames(key, int(slot))
        n = act["steps"][int(slot)]
        return [frame_out(frames[i]) if i < len(frames) else None for i in range(n)]

    def reference(self, key, slot):
        fid, anim = game.parse_key(self._key(key))
        out = []
        for s in game.reference(self.disc, fid, anim, int(slot)):
            out.append({"time": s["time"], "x": s["x"], "y": s["y"], "w": s["w"], "h": s["h"], "px": _hex(s["pixels"]),
                        "palette": [list(preview.rgb(c)) for c in s["clut"]]})
        return out

    # ---- changing ----
    def set_frame(self, key, slot, step, frame):
        p = self._fresh()
        p.set_frame(self._key(key), int(slot), int(step), frame_in(frame))
        return p.data["rev"]

    def nudge(self, key, slot, dx, dy, step=None):
        p = self._fresh()
        p.nudge(self._key(key), int(slot), int(dx), int(dy), None if step is None else int(step))
        return p.data["rev"]

    def clear(self, key, slot):
        p = self._fresh()
        p.clear_direction(self._key(key), int(slot))
        return p.data["rev"]

    def copy(self, key, slot, to_key, to_slot, mirror=False):
        """A direction's frames onto another action's (the field's run onto the scenes' run), mirrored if asked."""
        p = self._fresh()
        src = p.frames(self._key(key), int(slot))
        p.clear_direction(self._key(to_key), int(to_slot), save=False)
        for i, f in enumerate(src):
            if f is not None and mirror:
                f = Frame(-(f.x + f.w), f.y, f.w, f.h,  # about the actor's point: screen x -> -x - 1
                          bytes(f.pixels[y * f.w + f.w - 1 - x] for y in range(f.h) for x in range(f.w)))
            p.set_frame(to_key, int(to_slot), i, f, save=False)
        p.save()
        return p.data["rev"]

    def set_meta(self, **meta):
        p = self._fresh()
        for k in ("name", "author", "description", "mod_id", "game", "settings_dir"):
            if k in meta and meta[k] is not None:
                p.data[k] = str(meta[k])
        if meta.get("flags") is not None:
            p.data["flags"] = [f for f in meta["flags"] if f in game.FLAGS]
        p.save()
        return p.data["rev"]

    def import_dw3_sprites(self, export_dir, only=None):
        return importers.import_dw3_sprites(self._fresh(), self.disc, Path(export_dir).expanduser(), only)

    def import_pack(self, pack_path):
        return importers.import_pack(self._fresh(), self.disc, Path(pack_path).expanduser().read_bytes())

    def import_aseprite(self, key, sheet_json, anchor=None):
        return importers.import_aseprite(self._fresh(), self._key(key), Path(sheet_json).expanduser(), anchor)

    # ---- checking, packing, trying ----
    def check(self):
        return [{"level": lv, "where": w, "message": m} for lv, w, m in build.check(self._fresh(), self.disc)]

    def build(self):
        """Writes build/<mod id>/ (mod.json + the pack) in the project. Returns {dir, report}."""
        p = self._fresh()
        pack, report = build.build(p, self.disc)
        out = p.root / "build" / p.data["mod_id"]
        out.mkdir(parents=True, exist_ok=True)
        for name, data in build.mod_files(p, pack).items():
            (out / name).write_bytes(data)
        return {"dir": str(out), "pack": str(out / "sprites.dwsp"), "report": report}

    def install(self):
        """Builds, then copies the data mod into the settings directory's mods/ (the launcher switches it on)."""
        b = self.build()
        p = self.project
        dest = Path(p.data.get("settings_dir") or default_settings_dir()).expanduser() / "mods" / p.data["mod_id"]
        dest.mkdir(parents=True, exist_ok=True)
        for f in Path(b["dir"]).iterdir():
            shutil.copy2(f, dest / f.name)
        return {**b, "installed": str(dest)}

    def play(self):
        """Builds, then starts the game with the pack (DW3_SPRITE_PACK; Girls Power on for a pack meant for Kaili)."""
        b = self.build()
        p = self.project
        exe = p.data.get("game")
        if not exe or not Path(exe).expanduser().is_file():
            raise ValueError("no game set: the path to dw2003 (or dw2003.exe) in the project's settings")
        env = dict(os.environ, DW3_SPRITE_PACK=b["pack"])
        if "kaili" in p.data.get("flags", []):
            env["DW3_GIRLS"] = "1"
        subprocess.Popen([str(Path(exe).expanduser())], env=env, cwd=str(Path(exe).expanduser().parent),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return {**b, "started": exe}

    def preview_png(self, key=None, slot=None, scale=3):
        """A PNG of what the game will show (the built pack applied): one direction, or every drawn one."""
        pack, _ = build.build(self._fresh(), self.disc)
        return preview.render(self.disc, pack, key, None if slot is None else int(slot), scale)
