"""A sprite project: a directory with project.json and frames/ (one indexed PNG per drawn step).

Frames are kept in screen space: each is its drawing (trimmed to its pixels) and the offset of its top-left corner
from the actor's point (the spot the game places a person at, between the feet). That is the one frame of reference
the game, the editor, the importers and the pack builder share, so a frame moved in one is moved in all. The PNGs use
the project's 16-colour palette, index 0 transparent: Aseprite (or any indexed editor) can open and save them.

project.json: {"kit": 1, "name", "author", "mod_id", "description", "flags": ["kaili"], "disc": path,
"palette": [16 RGB555 words], "rev": n, "actions": {"187:5": {"0": [{"png", "x", "y"} or null, ...], ...}}}"""
import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from . import pfile

MAX_SIDE = 32  # the field's frames are at most 32x32 (their VRAM place)


@dataclass
class Frame:
    x: int  # the top-left corner, from the actor's point
    y: int
    w: int
    h: int
    pixels: bytes  # w*h palette indices, 0 transparent

    def trimmed(self):
        pts = [(i % self.w, i // self.w) for i, v in enumerate(self.pixels) if v] if self.w else []
        if not pts:
            return Frame(0, 0, 0, 0, b"")
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
        w, h = x1 - x0 + 1, y1 - y0 + 1
        px = bytes(self.pixels[(y0 + y) * self.w + x0 + x] for y in range(h) for x in range(w))
        return Frame(self.x + x0, self.y + y0, w, h, px)

    def to_json(self):
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h, "pixels": list(self.pixels)}

    @staticmethod
    def from_json(j):
        w, h = int(j["w"]), int(j["h"])
        px = bytes(int(v) & 15 for v in j["pixels"])
        if len(px) != w * h:
            raise ValueError(f"a {w}x{h} frame needs {w * h} pixels, not {len(px)}")
        return Frame(int(j["x"]), int(j["y"]), w, h, px)


class Project:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.data = json.loads((self.root / "project.json").read_text())
        if self.data.get("kit") != 1:
            raise ValueError(f"{self.root}: not a sprite kit project (kit 1)")

    @staticmethod
    def create(root, name, disc, palette, author="", mod_id=None, description="", flags=("kaili",)):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        if (root / "project.json").exists():
            raise FileExistsError(f"{root}: already a project")
        (root / "frames").mkdir(exist_ok=True)
        mod_id = mod_id or "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_") or "sprites"
        data = {"kit": 1, "name": name, "author": author, "mod_id": mod_id, "description": description,
                "flags": list(flags), "disc": str(Path(disc).expanduser().resolve()), "palette": list(palette),
                "rev": 0, "actions": {}}
        (root / "project.json").write_text(json.dumps(data, indent=1))
        return Project(root)

    # ---- the file ----
    def save(self):
        self.data["rev"] = self.data.get("rev", 0) + 1
        tmp = self.root / "project.json.tmp"
        tmp.write_text(json.dumps(self.data, indent=1))
        tmp.replace(self.root / "project.json")

    def reload(self):
        self.data = json.loads((self.root / "project.json").read_text())

    @property
    def palette(self):
        return self.data["palette"]

    def palette_rgb(self):
        return [pfile.rgb(c) for c in self.palette]

    # ---- frames ----
    def directions(self, key):
        """{slot: [Frame or None]} of an action."""
        out = {}
        for s, frames in self.data["actions"].get(key, {}).items():
            out[int(s)] = [self._read(f) for f in frames]
        return out

    def frames(self, key, slot):
        return [self._read(f) for f in self.data["actions"].get(key, {}).get(str(slot), [])]

    def _read(self, ref):
        if ref is None:
            return None
        im = Image.open(self.root / ref["png"])
        if im.mode != "P":
            raise ValueError(f"{ref['png']}: not an indexed PNG")
        return Frame(ref["x"], ref["y"], im.width, im.height, bytes(v & 15 for v in im.tobytes()))

    def _png_name(self, key, slot, step):
        return f"frames/{key.replace(':', '_')}/{slot}_{step:02d}.png"

    def write_png(self, path, frame):
        im = Image.frombytes("P", (frame.w, frame.h), frame.pixels)
        pal = []
        for r, g, b in self.palette_rgb():
            pal += [r, g, b]
        im.putpalette(pal + [0] * (768 - len(pal)))
        path.parent.mkdir(parents=True, exist_ok=True)
        im.save(path, transparency=0)

    def set_frame(self, key, slot, step, frame, save=True):
        """Stores a step's frame (trimmed); None or an empty frame clears it."""
        dirs = self.data["actions"].setdefault(key, {})
        lst = dirs.setdefault(str(slot), [])
        while len(lst) <= step:
            lst.append(None)
        frame = frame.trimmed() if frame is not None else None
        if frame is None or frame.w == 0:
            lst[step] = None
        else:  # a drawing over MAX_SIDE is kept: check() names it, the artist trims it
            name = self._png_name(key, slot, step)
            self.write_png(self.root / name, frame)
            lst[step] = {"png": name, "x": frame.x, "y": frame.y}
        while lst and lst[-1] is None:
            lst.pop()
        if not lst:
            del dirs[str(slot)]
        if not dirs:
            del self.data["actions"][key]
        if save:
            self.save()

    def clear_direction(self, key, slot, save=True):
        self.data["actions"].get(key, {}).pop(str(slot), None)
        if key in self.data["actions"] and not self.data["actions"][key]:
            del self.data["actions"][key]
        if save:
            self.save()

    def nudge(self, key, slot, dx, dy, step=None, save=True):
        """Moves a direction's frames (or one step's) on screen."""
        for i, ref in enumerate(self.data["actions"].get(key, {}).get(str(slot), [])):
            if ref is not None and (step is None or i == step):
                ref["x"] += dx
                ref["y"] += dy
        if save:
            self.save()
