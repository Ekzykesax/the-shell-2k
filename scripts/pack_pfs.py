"""
Pack a directory tree into an Artemis Engine pf8 archive (.pfs / .pfs.098 / .pfs.099).
Enforces the 2 GiB (0x7FFFFFFF) signed 32-bit fseek limit on Windows MSVC x64 builds.
"""
import hashlib
import os
import struct
import sys


def pack_pf8(src_dir: str, out_path: str) -> None:
    files = []
    for root, _, fnames in os.walk(src_dir):
        for fn in fnames:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src_dir).replace("/", "\\")
            files.append((rel, full, os.path.getsize(full)))

    files.sort(key=lambda x: x[0].lower())
    cnt = len(files)
    if cnt == 0:
        raise ValueError(f"No files found in {src_dir}")

    entries_meta_len = 4
    for rel, _, _ in files:
        entries_meta_len += 4 + len(rel.encode("utf-8")) + 12
    tail_len = 4 + (cnt + 1) * 8 + 4
    index_size = entries_meta_len + tail_len
    data_start = 7 + index_size

    total_data = sum(sz for _, _, sz in files)
    if data_start + total_data > 0x7FFFFFFF:
        raise OverflowError(
            f"Archive exceeds 2 GiB signed int32 limit: {(data_start + total_data) / 1024**3:.2f} GB. "
            "Split assets across .098 and .099."
        )

    idx_buf = bytearray()
    idx_buf += struct.pack("<I", cnt)
    cur_data_off = data_start
    tail_pairs = []
    for rel, _, sz in files:
        nb = rel.encode("utf-8")
        idx_buf += struct.pack("<I", len(nb))
        idx_buf += nb
        tail_pairs.append(len(idx_buf))
        idx_buf += struct.pack("<III", 0, cur_data_off, sz)
        cur_data_off += sz

    tail_start = len(idx_buf)
    idx_buf += struct.pack("<I", cnt + 1)
    for p in tail_pairs:
        idx_buf += struct.pack("<II", p, 0)
    idx_buf += struct.pack("<II", 0, 0)
    idx_buf += struct.pack("<I", tail_start)

    key = hashlib.sha1(idx_buf).digest()
    klen = len(key)
    CHUNK = 4 * 1024 * 1024
    rep_unit = key * (CHUNK // klen + 1)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp_path = out_path + ".tmp"
    with open(tmp_path, "wb") as out:
        out.write(b"pf8")
        out.write(struct.pack("<I", index_size))
        out.write(idx_buf)
        for _, full, sz in files:
            pos = 0
            with open(full, "rb") as inp:
                while True:
                    chunk = inp.read(CHUNK)
                    if not chunk:
                        break
                    clen = len(chunk)
                    start = pos % klen
                    mask = rep_unit[start:start + clen]
                    out.write((int.from_bytes(chunk, "big") ^ int.from_bytes(mask, "big")).to_bytes(clen, "big"))
                    pos += clen
            assert pos == sz

    os.replace(tmp_path, out_path)
    print(f"Packed {cnt} files ({(data_start + total_data) / 1024**2:.1f} MB) -> {out_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: pack_pfs.py <src_dir> <out_pfs_path>")
        sys.exit(1)
    pack_pf8(sys.argv[1], sys.argv[2])
