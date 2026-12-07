"""The user's disc: Digimon World 2003 (PAL, SLES-03936), a MODE2/2352 .bin (or the .cue naming it).

The game names files by ID, an index into the EXE's file table (dw2003recomp docs/FORMATS.md "Disc access"); the EXE
is read from the disc itself, so nothing but the user's own image is needed. No game data is stored in this kit."""
import mmap
import re
import struct
from pathlib import Path

RAW, USER = 2352, 24  # a MODE2/2352 sector; its 2048 data bytes start after sync, header and subheader
EXE_NAME = "SLES_039.36"
EXE_OFF = 0x80010000 - 0x800  # a PS1 address in the EXE file: minus the load address, plus the 0x800 header
FILETABLE_LBA, FILETABLE_SECTORS, FILE_COUNT = 0x80044F6C, 0x800474A4, 2382


class DiscError(Exception):
    pass


def _bin_of(path):
    """A .cue's first data track file, or the path itself."""
    p = Path(path).expanduser()
    if p.suffix.lower() != ".cue":
        return p
    m = re.search(r'FILE\s+"([^"]+)"', p.read_text(errors="replace"))
    if not m:
        raise DiscError(f"{p}: no FILE line")
    return p.parent / m.group(1)


class Disc:
    def __init__(self, path):
        self.path = _bin_of(path)
        if not self.path.is_file():
            raise DiscError(f"{self.path}: not found")
        self._f = open(self.path, "rb")
        self._iso = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        exe = self._file_by_name(EXE_NAME)
        if exe is None:
            raise DiscError(f"{self.path}: no {EXE_NAME} (the PAL Digimon World 2003 disc is needed)")
        self.lba = struct.unpack_from(f"<{FILE_COUNT}I", exe, FILETABLE_LBA - EXE_OFF)
        self.sectors = struct.unpack_from(f"<{FILE_COUNT}H", exe, FILETABLE_SECTORS - EXE_OFF)
        self._cache = {}

    def _sector(self, lba, n=1):
        return b"".join(self._iso[(lba + i) * RAW + USER:(lba + i) * RAW + USER + 2048] for i in range(n))

    def _file_by_name(self, name):
        """A file of the root directory, by name (the EXE)."""
        pvd = self._sector(16)
        if pvd[1:6] != b"CD001":
            raise DiscError(f"{self.path}: not a MODE2/2352 ISO 9660 image")
        root_lba, root_size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
        data, o = self._sector(root_lba, (root_size + 2047) // 2048), 0
        while o < root_size:
            n = data[o]
            if n == 0:
                o = (o // 2048 + 1) * 2048
                continue
            nl = data[o + 32]
            if data[o + 33:o + 33 + nl].decode(errors="replace").split(";")[0] == name:
                lba, size = struct.unpack_from("<I", data, o + 2)[0], struct.unpack_from("<I", data, o + 10)[0]
                return self._sector(lba, (size + 2047) // 2048)[:size]
            o += n
        return None

    def read(self, fid):
        """File `fid` as the game loads it: its table's whole sectors."""
        if fid not in self._cache:
            self._cache[fid] = self._sector(self.lba[fid], self.sectors[fid])
        return self._cache[fid]
