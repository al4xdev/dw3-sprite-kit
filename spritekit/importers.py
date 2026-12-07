"""Bringing an artist's drawings into a project, in screen space (project.py).

- `dw3-sprites` export: one folder per action, "NN - name/" with spritesheet.png (RGBA, a row per
  direction, cels of a fixed size) and parametros.json (directions, frames, cel rectangles). Its cels place the
  actor's point at a fixed cel pixel per direction; it is measured from Idle when that is the disc's own frames.
- Aseprite's "Export Sprite Sheet" (PNG + JSON data, Array or Hash): one tag per direction (S, SW, W, NW, N, or the
  slot 0-4); the actor's point from a slice named "anchor" (its pivot if set, else its top-left), else given.
- A pack (.dwsp): every step it draws, back into frames (the game's built-in pack, or one whose project is lost).
Colours become the project palette's (the exact one, else the nearest: counted and reported)."""
import json
from pathlib import Path

from PIL import Image

from . import build, game, pfile, simulate
from .project import Frame

DIRECTION_NAMES = {  # every name an export may use for a slot
    0: ("s", "south", "sul", "0", "frontal"), 1: ("sw", "south-west", "southwest", "sudoeste", "1"),
    2: ("w", "west", "oeste", "2"), 3: ("nw", "north-west", "northwest", "noroeste", "3"),
    4: ("n", "north", "norte", "4"),
}
MIRRORED = {1: ("se", "south-east", "southeast", "sudeste"), 2: ("e", "east", "leste"),
            3: ("ne", "north-east", "northeast", "nordeste")}
# dw3-sprites action numbers -> the game's animations, where the frame counts per direction match. Idle (00) and
# Walking (02) are the disc frames, which Girls Power already gives Junior's idle and walk.
DW3_SPRITES_ACTIONS = {
    "03": ["187:5", "186:5"], "04": ["187:6", "186:6"], "05": ["3CB:8"],
    "06": ["3CC:26"], "07": ["3CC:28"], "08": ["3CC:29"], "09": ["3CC:27"], "10": ["3CC:30"],
    "11": ["3CC:31"], "12": ["3CC:32"], "13": ["3C9:22"], "15": ["3C9:24"], "16": ["3C9:25"],
    "17": ["3CA:21"], "18": ["3CA:17"], "23": ["187:7", "186:7"],
}
DW3_SPRITES_ANCHORS = {0: (37, 59), 1: (38, 58), 2: (38, 59), 3: (38, 60), 4: (37, 61)}  # 74x77 cels


def slot_of(name):
    """(slot, mirrored) of a direction's name, or (None, False)."""
    n = name.strip().lower()
    for s, names in DIRECTION_NAMES.items():
        if n in names:
            return s, False
    for s, names in MIRRORED.items():
        if n in names:
            return s, True
    return None, False


class Palette:
    """The project's colours, and the count of pixels that had none of them."""

    def __init__(self, words):
        self.rgb = {i: pfile.rgb(c) for i, c in enumerate(words) if i}
        self.moved = 0

    def index(self, r, g, b):
        c = (r & ~7, g & ~7, b & ~7)
        for i, v in self.rgb.items():
            if v == c:
                return i
        self.moved += 1
        return min(self.rgb, key=lambda i: sum((a - b) ** 2 for a, b in zip(self.rgb[i], c)))


def cel_frame(img, box, anchor, pal, mirror=False):
    """A cel of an RGBA sheet as a Frame in screen space."""
    cel = img.crop(box)
    if mirror:  # about the actor's point, the left edge of the anchor's pixel: screen x -> -x - 1
        cel = cel.transpose(Image.FLIP_LEFT_RIGHT)
        anchor = (cel.width - anchor[0], anchor[1])
    px = cel.load()
    out = bytearray(cel.width * cel.height)
    for y in range(cel.height):
        for x in range(cel.width):
            r, g, b, a = px[x, y]
            if a >= 128:
                out[y * cel.width + x] = pal.index(r, g, b)
    return Frame(-anchor[0], -anchor[1], cel.width, cel.height, bytes(out)).trimmed()


def dw3_sprites_anchors(disc, export):
    """Anchor per slot, from the Idle cels against the disc idle (NPC file's animation 1); else the known."""
    idle = [p for p in Path(export).iterdir() if p.name.startswith("00 - ")]
    if not idle:
        return dict(DW3_SPRITES_ANCHORS), "the known values (no Idle card to measure)"
    j = json.loads((idle[0] / "parametros.json").read_text())
    sheet = Image.open(idle[0] / "spritesheet.png").convert("RGBA")
    d = disc.read(game.KAILI_FILE)
    scripts = dict(pfile.anims(d, game.KAILI_TABLE))[1]
    found = {}
    for dr in j["direcoes"]:
        slot, mirrored = slot_of(dr["nome"])
        if slot is None or mirrored or not dr["quadros"]:
            continue
        t, f, sx, sy = pfile.script(d, scripts[slot])[0]
        _, w, h, px = pfile.tim(d, f)
        disc_fr = Frame(sx, sy, w, h, px).trimmed()
        c = dr["quadros"][0]["cel_png"]
        cel = sheet.crop((c["x"], c["y"], c["x"] + c["largura"], c["y"] + c["altura"]))
        bb = cel.getbbox()
        if bb is None:
            continue
        found[slot] = (bb[0] - disc_fr.x, bb[1] - disc_fr.y)
    if len(found) == 5:
        return found, "measured from the Idle card"
    return dict(DW3_SPRITES_ANCHORS), "the known values (the Idle card did not match the disc)"


def import_dw3_sprites(project, disc, export, only=None):
    """Imports every card DW3_SPRITES_ACTIONS maps (or the `only` numbers). Returns a report (lines)."""
    export = Path(export)
    pal = Palette(project.palette)
    anchors, how = dw3_sprites_anchors(disc, export)
    report = [f"anchors: {how}"]
    actions = {a["key"]: a for a in game.actions(disc)}
    for card in sorted(p for p in export.iterdir() if p.is_dir()):
        num = card.name.split(" - ")[0].strip()
        if num not in DW3_SPRITES_ACTIONS or (only and num not in only):
            continue
        j = json.loads((card / "parametros.json").read_text())
        sheet = Image.open(card / "spritesheet.png").convert("RGBA")
        dirs = {}
        for dr in j["direcoes"]:
            slot, mirrored = slot_of(dr["nome"])
            if slot is not None and dr["quadros"]:
                dirs.setdefault(slot, []).append((mirrored, dr))
        for key in DW3_SPRITES_ACTIONS[num]:
            act = actions[key]
            for slot in range(5):
                cands = sorted(dirs.get(slot, []), key=lambda m: m[0])  # the unmirrored one first
                if not cands:
                    continue
                mirrored, dr = cands[0]
                ax, ay = anchors[slot]
                if mirrored:  # an east-facing cel: the mirror image of the west-facing one, anchor included
                    ax = dr["quadros"][0]["cel_png"]["largura"] - ax
                frames = []
                for q in dr["quadros"]:
                    c = q["cel_png"]
                    frames.append(cel_frame(sheet, (c["x"], c["y"], c["x"] + c["largura"], c["y"] + c["altura"]),
                                            (ax, ay), pal, mirror=mirrored))
                if len(frames) != act["steps"][slot]:
                    report.append(f"{key} {act['name']} {game.SLOTS[slot]}: {len(frames)} drawings for "
                                  f"{act['steps'][slot]} steps; not imported")
                    continue
                project.clear_direction(key, slot, save=False)
                for i, fr in enumerate(frames):
                    project.set_frame(key, slot, i, fr, save=False)
                report.append(f"{key} {act['name']} {game.SLOTS[slot]}: {len(frames)} frames"
                              f"{' (mirrored)' if mirrored else ''} from {card.name}")
    project.save()
    if pal.moved:
        report.append(f"{pal.moved} pixels had no colour of the palette: the nearest was used")
    return report


def import_aseprite(project, key, sheet_json, anchor=None):
    """Imports an action from an Aseprite sheet export. Returns a report (lines)."""
    sheet_json = Path(sheet_json)
    j = json.loads(sheet_json.read_text())
    frames = j["frames"] if isinstance(j["frames"], list) else list(j["frames"].values())
    sheet = Image.open(sheet_json.parent / j["meta"]["image"]).convert("RGBA")
    if anchor is None:
        for sl in j["meta"].get("slices", []):
            if sl.get("name", "").lower() in ("anchor", "pivot", "feet") and sl.get("keys"):
                k = sl["keys"][0]
                piv = k.get("pivot", {"x": 0, "y": 0})
                anchor = (k["bounds"]["x"] + piv["x"], k["bounds"]["y"] + piv["y"])
                break
    if anchor is None:
        raise ValueError("no actor point: add a slice named 'anchor' (its pivot between the feet) or pass --anchor")
    pal = Palette(project.palette)
    report = []
    tags = j["meta"].get("frameTags", [])
    own = {slot_of(t["name"])[0] for t in tags if not slot_of(t["name"])[1]}
    for tag in tags:
        slot, mirrored = slot_of(tag["name"])
        if slot is None:
            report.append(f"tag {tag['name']!r}: not a direction; skipped")
            continue
        if mirrored and slot in own:
            report.append(f"tag {tag['name']!r}: the sheet has {game.SLOTS[slot]} itself; skipped")
            continue
        project.clear_direction(key, slot, save=False)
        for i, n in enumerate(range(tag["from"], tag["to"] + 1)):
            fr = frames[n]["frame"]
            box = (fr["x"], fr["y"], fr["x"] + fr["w"], fr["y"] + fr["h"])
            project.set_frame(key, slot, i, cel_frame(sheet, box, anchor, pal, mirror=mirrored), save=False)
        report.append(f"{key} {game.SLOTS[slot]}: {tag['to'] - tag['from'] + 1} frames from tag {tag['name']!r}")
    project.save()
    if pal.moved:
        report.append(f"{pal.moved} pixels had no colour of the palette: the nearest was used")
    return report


def import_pack(project, disc, pack):
    """Every step a pack draws, as the project's frames (what the game shows: simulate.py). Returns a report."""
    _, records = build.read_pack(pack)
    pal = Palette(project.palette)
    report = []
    for fid in game.HERO_FILES:
        if not any(r["file"] == fid for r in records):
            continue
        ap = simulate.Applied(disc, fid, records)
        for anim in ap.anims:
            key = game.key(fid, anim)
            for slot in range(5):
                steps = ap.steps(anim, slot)
                if not any(st["drawn"] for st in steps):
                    continue
                project.clear_direction(key, slot, save=False)
                for i, st in enumerate(steps):
                    if not st["drawn"]:
                        continue
                    same = list(st["clut"]) == list(project.palette)
                    px = bytes(v if same or not v else pal.index(*pfile.rgb(st["clut"][v])) for v in st["pixels"])
                    project.set_frame(key, slot, i, Frame(st["x"], st["y"], st["w"], st["h"], px), save=False)
                n = sum(st["drawn"] for st in steps)
                report.append(f"{key} {game.ANIM_NAMES.get((fid, anim), '')} {game.SLOTS[slot]}: {n} of {len(steps)}")
    project.save()
    if pal.moved:
        report.append(f"{pal.moved} pixels had no colour of the palette: the nearest was used")
    return report
