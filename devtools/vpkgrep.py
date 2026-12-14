"""Minimal VPK v2 reader: list files matching a substring, or extract one. Usage:
  vpkgrep.py <pak01_dir.vpk> list <substr>
  vpkgrep.py <pak01_dir.vpk> get <path> <outfile>
"""
import os, struct, sys

def read_cstr(f):
    b = bytearray()
    while True:
        c = f.read(1)
        if not c or c == b"\0":
            return b.decode("utf-8", "replace")
        b += c

def entries(path):
    with open(path, "rb") as f:
        sig, ver, tree = struct.unpack("<III", f.read(12))
        if ver == 2:
            f.read(16)
        hdr = f.tell()
        while True:
            ext = read_cstr(f)
            if not ext:
                break
            while True:
                d = read_cstr(f)
                if not d:
                    break
                while True:
                    n = read_cstr(f)
                    if not n:
                        break
                    crc, pre, arc, off, ln, term = struct.unpack("<IHHIIH", f.read(18))
                    predata = f.read(pre)
                    full = (d.strip() + "/" if d.strip() not in ("", " ") else "") + n + "." + ext
                    yield full, arc, off, ln, predata, hdr + tree

def main():
    vpk, cmd = sys.argv[1], sys.argv[2]
    base = vpk[: -len("_dir.vpk")]
    for full, arc, off, ln, pre, dataStart in entries(vpk):
        if cmd == "list" and sys.argv[3] in full:
            print(full, ln + len(pre))
        elif cmd == "get" and full == sys.argv[3]:
            if arc == 0x7FFF:
                with open(vpk, "rb") as f:
                    f.seek(dataStart + off); data = pre + f.read(ln)
            else:
                with open("%s_%03d.vpk" % (base, arc), "rb") as f:
                    f.seek(off); data = pre + f.read(ln)
            open(sys.argv[4], "wb").write(data)
            print("wrote", len(data))
            return

main()
