"""The field's actor sprite files (dw2003recomp docs/FORMATS.md "Actor sprites"): an offset table of sub-files; an
animation table of 12-byte records {s16 anim; s16 script[5]} ended by anim 0 (a script per direction slot 0-4, slots
5-7 mirror 3-1); scripts of {s32 time, frame, x, y} (time 0 loops, -1 ends); frames are 4-bit TIMs with a CLUT."""
import struct


def sub(d, i):
    """The byte offset of sub-file `i`."""
    return struct.unpack_from("<i", d, i * 4)[0]


def count(d):
    """The number of sub-files (the first offset is the table's size)."""
    return sub(d, 0) // 4


def anims(d, table):
    """[(anim, [script sub-file per slot 0-4])] of the animation table at sub-file `table`."""
    out, p = [], sub(d, table)
    while True:
        a, *s = struct.unpack_from("<6h", d, p)
        if a == 0:
            return out
        out.append((a, list(s)))
        p += 12


def script(d, idx):
    """[(time, frame, x, y)] up to and with the entry that loops or ends."""
    p, out = sub(d, idx), []
    while len(out) < 256:
        t, f, x, y = struct.unpack_from("<4i", d, p)
        out.append((t, f, x, y))
        if t <= 0:
            break
        p += 16
    return out


def is_tim(d, idx):
    p = sub(d, idx)
    return 0 < p < len(d) - 8 and struct.unpack_from("<II", d, p) == (0x10, 8)


def tim(d, idx):
    """(clut: 16 RGB555 words, w, h, pixels: bytes of w*h indices) of frame `idx`."""
    q = sub(d, idx) + 8
    ln, _, _, cw, ch = struct.unpack_from("<IHHHH", d, q)
    clut = list(struct.unpack_from("<16H", d, q + 12))
    q += ln
    _, _, _, w16, h = struct.unpack_from("<IHHHH", d, q)
    raw, w = d[q + 12:q + 12 + w16 * 2 * h], w16 * 4
    px = bytearray(w * h)
    for i in range(w * h):
        px[i] = (raw[i >> 1] >> (4 if i & 1 else 0)) & 15
    return clut, w, h, bytes(px)


def rgb(c):
    """An RGB555 word as an (r, g, b) of 0-255, the way the kit compares colours (the low 3 bits zero)."""
    return ((c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3)


def rgb555(r, g, b):
    return (r >> 3) | (g >> 3) << 5 | (b >> 3) << 10
