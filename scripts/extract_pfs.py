"""
Extract and merge Artemis Engine .pfs / .pfs.XXX archives by ascending priority order.
Supports pf8 (SHA-1 XOR) and pf6 (unencrypted).
"""
import argparse
import hashlib
import os
import struct


def parse_pfs(path: str):
    with open(path, "rb") as f:
        magic = f.read(3)
        if magic not in (b"pf8", b"pf6"):
            return magic, [], None
        index_size = struct.unpack("<I", f.read(4))[0]
        index_data = f.read(index_size)
        count = struct.unpack("<I", index_data[:4])[0]
        pos = 4
        entries = []
        for _ in range(count):
            name_len = struct.unpack("<I", index_data[pos:pos + 4])[0]
            pos += 4
            name = index_data[pos:pos + name_len].decode("utf-8", errors="replace")
            pos += name_len
            _, offset, size = struct.unpack("<III", index_data[pos:pos + 12])
            pos += 12
            entries.append((name, offset, size))
        key = hashlib.sha1(index_data).digest() if magic == b"pf8" else None
        return magic, entries, key


def want_file(norm: str, lang: str, include_ui: bool = True) -> bool:
    if norm == "system.ini" or norm.startswith("system\\"):
        return True
    if include_ui and norm.startswith(f"pc\\{lang}\\"):
        return True
    if norm.startswith("image\\"):
        if norm.startswith("image\\staff\\"):
            return norm.startswith(f"image\\staff\\{lang}\\")
        if norm.startswith("image\\cga\\"):
            for other in ("_en.png", "_tw.png", "_cn.png"):
                if norm.endswith(other) and other != f"_{lang}.png":
                    return False
        return True
    return False


def main():
    ap = argparse.ArgumentParser(description="Extract merged Artemis PFS assets for 2K patching")
    ap.add_argument("--game-dir", required=True, help="Path to The Shell Part I game directory")
    ap.add_argument("--out-dir", required=True, help="Output directory for merged raw assets")
    ap.add_argument("--lang", default="cn", choices=("cn", "tw", "en"), help="Target UI language (default: cn)")
    ap.add_argument("--prefix", default="TheShell.pfs", help="Archive filename prefix")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    # Exclude our own patch archives (.098 / .099) if already installed
    pfs_files = sorted(
        f for f in os.listdir(args.game_dir)
        if f.startswith(args.prefix) and not f.endswith((".098", ".099"))
    )
    print("PFS priority order:", pfs_files)

    merged = {}
    for fn in pfs_files:
        p = os.path.join(args.game_dir, fn)
        _, entries, key = parse_pfs(p)
        for name, off, sz in entries:
            norm = name.lower().replace("/", "\\")
            merged[norm] = (fn, name, off, sz, key)

    selected = {k: v for k, v in merged.items() if want_file(k, args.lang)}
    print(f"Total unique files: {len(merged)}, selected for '{args.lang}': {len(selected)}")

    by_pfs = {}
    for _, (fn, name, off, sz, key) in selected.items():
        by_pfs.setdefault(fn, []).append((name, off, sz, key))

    extracted = 0
    for fn, items in by_pfs.items():
        p = os.path.join(args.game_dir, fn)
        with open(p, "rb") as f:
            for name, off, sz, key in items:
                out_path = os.path.join(args.out_dir, name.replace("/", "\\"))
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                f.seek(off)
                data = f.read(sz)
                if key:
                    klen = len(key)
                    rep = (key * (sz // klen + 1))[:sz]
                    data = (int.from_bytes(data, "big") ^ int.from_bytes(rep, "big")).to_bytes(sz, "big")
                with open(out_path, "wb") as out:
                    out.write(data)
                extracted += 1
        print(f"  Extracted {len(items)} files from {fn}")

    print(f"Done! {extracted} files -> {args.out_dir}")


if __name__ == "__main__":
    main()
