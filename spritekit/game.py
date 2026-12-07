"""What the kit knows about dw2003recomp: the hero's sprite files, their animations' names, the direction slots, the
heroes' palettes. Facts about files (IDs, tables), never their contents: those come from the user's disc."""
from . import pfile

# file ID: (name, animation table sub-file, what it holds). Junior's files, which a hero pack redraws.
HERO_FILES = {
    0x187: ("P002PLAY", 0x70, "field: the hero the player walks"),
    0x186: ("P001PLAY", 0xCA, "scenes: the hero in the story's events"),
    0x3CB: ("P002PLYK", 0x1E, "the kick"),
    0x3CC: ("P002PLYL", 0x17, "ladders"),
    0x3C9: ("P002PLYD", 0x0B, "jumps"),
    0x3CA: ("P002PLYF", 0x64, "fishing"),
}
KAILI_FILE, KAILI_TABLE = 0x190, 0xA8  # P011MINO: Ivy/Kaili's own NPC frames, her palette
JUNIOR_FILE, JUNIOR_TABLE = 0x187, 0x70

# The direction slots of an animation; the east-facing ones are these mirrored by the game.
SLOTS = {0: "S", 1: "SW", 2: "W", 3: "NW", 4: "N"}
SLOT_NAMES = {0: "South", 1: "South-west", 2: "West", 3: "North-west", 4: "North"}

ANIM_NAMES = {
    (0x187, 1): "Idle", (0x187, 4): "Walk", (0x187, 5): "Run", (0x187, 6): "Stop running", (0x187, 7): "Talk",
    (0x186, 1): "Idle (scenes)", (0x186, 4): "Walk (scenes)", (0x186, 5): "Run (scenes)",
    (0x186, 6): "Stop running (scenes)", (0x186, 7): "Talk (scenes)", (0x186, 9): "Start (scenes)",
    (0x186, 12): "Nod (scenes)", (0x186, 51): "Hop (scenes)",
    (0x3CB, 8): "Kick",
    (0x3CC, 26): "Ladder: climb up", (0x3CC, 27): "Ladder: climb down", (0x3CC, 28): "Ladder: get on from below",
    (0x3CC, 29): "Ladder: get off at the top", (0x3CC, 30): "Ladder: get on from the top",
    (0x3CC, 31): "Ladder: get off below", (0x3CC, 32): "Ladder: hold still",
    (0x3C9, 22): "Jump: take-off", (0x3C9, 23): "Jump: in the air", (0x3C9, 24): "Jump: transition",
    (0x3C9, 25): "Jump: landing",
    (0x3CA, 17): "Fishing: take the rod", (0x3CA, 21): "Fishing: talk",
}

# Pack flags (dw2003recomp docs/definitive-edition/sprite-packs.md)
FLAGS = {"kaili": 1}  # only while Kaili is the hero (Girls Power)


def key(fid, anim):
    return f"{fid:03X}:{anim}"


def parse_key(k):
    f, a = k.split(":")
    return int(f, 16), int(a)


def actions(disc):
    """Every animation of the hero's files: [{key, file, file_name, anim, name, steps: {slot: n}}], in file order."""
    out = []
    for fid, (fname, table, _) in HERO_FILES.items():
        d = disc.read(fid)
        for anim, scripts in pfile.anims(d, table):
            steps = {s: sum(1 for t, *_ in pfile.script(d, sc) if t > 0) for s, sc in enumerate(scripts)}
            out.append({"key": key(fid, anim), "file": fid, "file_name": fname, "anim": anim,
                        "name": ANIM_NAMES.get((fid, anim), f"{fname} animation {anim}"), "steps": steps})
    return out


def palette_of(disc, fid, table):
    """The CLUT of the first frame of the file's first animation (an actor's frames share one): 16 RGB555 words."""
    d = disc.read(fid)
    first = [f for t, f, _, _ in pfile.script(d, pfile.anims(d, table)[0][1][0]) if t > 0][0]
    return pfile.tim(d, first)[0]


def reference(disc, fid, anim, slot):
    """The game's own steps of one animation and direction: [{time, frame, x, y, w, h, clut, pixels}]."""
    d = disc.read(fid)
    scripts = dict(pfile.anims(d, HERO_FILES[fid][1]))[anim]
    out = []
    for t, f, x, y in pfile.script(d, scripts[slot]):
        if t <= 0:
            break
        clut, w, h, px = pfile.tim(d, f)
        out.append({"time": t, "frame": f, "x": x, "y": y, "w": w, "h": h, "clut": clut, "pixels": px})
    return out
