"""
Patch Artemis Engine scripts, tables, system.ini, and .ipt files for native 2K (2560x1440 = 2.0x scale).
"""
import argparse
import os
import re
import shutil

SCALE = 2


def read_text(raw_dir: str, rel: str) -> str:
    data = open(os.path.join(raw_dir, rel), "rb").read()
    return data.decode("utf-8", errors="surrogateescape")


def write_text(out_dir: str, rel: str, text: str) -> None:
    p = os.path.join(out_dir, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(text.encode("utf-8", errors="surrogateescape"))


def scale_csv_nums(s: str) -> str:
    return ",".join(str(int(p.strip()) * SCALE) for p in s.split(","))


def patch_system_ini(raw_dir: str, out_dir: str) -> None:
    txt = read_text(raw_dir, "system.ini")
    m = re.search(r"(\[WINDOWS\].*?)(?=\r?\n\[|\Z)", txt, flags=re.S)
    assert m, "[WINDOWS] section not found"
    win = m.group(1)
    win = re.sub(r"(?m)^(WIDTH\s*=\s*)1280\b", r"\g<1>2560", win)
    win = re.sub(r"(?m)^(HEIGHT\s*=\s*)720\b", r"\g<1>1440", win)
    win = re.sub(r"(?m)^;?(SURFACE_CACHE_SIZE\s*=\s*)\d+", r"\g<1>268435456", win)
    win = re.sub(r"(?m)^;?(FONT_CACHE_SIZE\s*=\s*)\d+", r"\g<1>33554432", win)
    new_txt = txt[:m.start(1)] + win + txt[m.end(1):]
    assert "WIDTH = 2560" in new_txt and "HEIGHT = 1440" in new_txt
    write_text(out_dir, "system.ini", new_txt)
    print("Patched system.ini")


def patch_list_windows_tbl(raw_dir: str, out_dir: str) -> None:
    rel = r"system\table\list_windows.tbl"
    txt = read_text(raw_dir, rel)
    txt, n1 = re.subn(r"\bcachemax_x64=\d+", "cachemax_x64=3000", txt)
    assert n1 == 1, f"cachemax_x64 count={n1}"

    def repl_mw(m: re.Match) -> str:
        blk = m.group(0)
        blk = re.sub(r"\b(x|y|w|h)=(-?\d+)", lambda mm: f"{mm.group(1)}={int(mm.group(2)) * SCALE}", blk)
        blk = blk.replace("w=3840,h=2160", "w=2560,h=1440")
        blk = re.sub(
            r'\b(clip|clip_a|clip_c)="(-?\d+(?:,-?\d+)+)"',
            lambda mm: f'{mm.group(1)}="{scale_csv_nums(mm.group(2))}"',
            blk,
        )
        return blk

    txt, n2 = re.subn(r"(?s)\bmw=\{\r?\n.*?\r?\n\},", repl_mw, txt)
    assert n2 == 1, f"mw block count={n2}"
    txt = txt.replace(
        'text={"staff.r.pg","staff_tx02","up","height",720,1,1}',
        'text={"staff.r.pg","staff_tx02","up","height",1440,1,1}',
    )
    txt = txt.replace(
        'text2={"staff.r.pg2","staff_tx02logo","up","height",975,1,2}',
        'text2={"staff.r.pg2","staff_tx02logo","up","height",1950,1,2}',
    )
    write_text(out_dir, rel, txt)
    print(f"Patched {rel}")


def patch_lang_tbl(raw_dir: str, out_dir: str, lang: str) -> None:
    rel = rf"system\table\list_windows_{lang}.tbl"
    txt = read_text(raw_dir, rel)
    num_keys = (
        "x|y|w|h|left|top|width|height|size|rubysize|"
        "spacetop|spacemiddle|spacebottom|kerning|outline|rubyoutline"
    )
    num_pat = re.compile(rf"\b({num_keys})(\s*=\s*)(-?\d+)(?!\d)")
    coord_pat = re.compile(r'\b(area|clip|clip_a|clip_c|clip_d)(\s*=\s*)"(-?\d+(?:\s*,\s*-?\d+)+)"')
    quoted_num_pat = re.compile(r'\b(cx|cy|cw|ch)(\s*=\s*)"(-?\d+)"')

    out_lines = []
    num_cnt = coord_cnt = qnum_cnt = 0
    for line in txt.splitlines(keepends=True):
        cm = re.search(r"--", line)
        code, comment = line, ""
        if cm and line[:cm.start()].count('"') % 2 == 0:
            code, comment = line[:cm.start()], line[cm.start():]

        def repl_num(m):
            nonlocal num_cnt
            num_cnt += 1
            return f"{m.group(1)}{m.group(2)}{int(m.group(3)) * SCALE}"

        def repl_coord(m):
            nonlocal coord_cnt
            coord_cnt += 1
            return f'{m.group(1)}{m.group(2)}"{scale_csv_nums(m.group(3))}"'

        def repl_qnum(m):
            nonlocal qnum_cnt
            qnum_cnt += 1
            return f'{m.group(1)}{m.group(2)}"{int(m.group(3)) * SCALE}"'

        code = coord_pat.sub(repl_coord, code)
        code = quoted_num_pat.sub(repl_qnum, code)
        code = num_pat.sub(repl_num, code)
        # Save/Load SCENE date sprite atlas origin & stride
        if re.search(r"\bdate\d\d\s*=", code):
            code = code.replace('p1="320", p2="288", p3="12"', 'p1="640", p2="576", p3="24"')
        # Slider thumb pixel size (p2)
        if "xslider" in code or "yslider" in code:
            code = re.sub(r'\bp2="(-?\d+)"', lambda m: f'p2="{int(m.group(1)) * SCALE}"', code)
        out_lines.append(code + comment)

    write_text(out_dir, rel, "".join(out_lines))
    print(f"Patched {rel}: {num_cnt} numeric, {qnum_cnt} cx/cy/cw/ch, {coord_cnt} coord strings")


def patch_ipt_files(raw_dir: str, out_dir: str, lang: str) -> None:
    struct_ipts = [
        r"image\fg\uhat0117ani.ipt",
        rf"image\staff\{lang}\staff_tx01.ipt",
        rf"image\staff\{lang}\staff_tx02.ipt",
        rf"image\staff\{lang}\staff_tx02logo.ipt",
    ]
    num_pat = re.compile(r"\b(x|y|w|h|ax|ay|bx|by)(\s*=\s*)(-?\d+)")
    clip_pat = re.compile(r'\b(clip)(\s*=\s*)"(-?\d+(?:\s*,\s*-?\d+)+)"')
    for rel in struct_ipts:
        if not os.path.exists(os.path.join(raw_dir, rel)):
            continue
        txt = read_text(raw_dir, rel)
        idx = txt.find("--[[")
        head, tail = (txt[:idx], txt[idx:]) if idx != -1 else (txt, "")
        head = clip_pat.sub(lambda m: f'{m.group(1)}{m.group(2)}"{scale_csv_nums(m.group(3))}"', head)
        head = num_pat.sub(lambda m: f"{m.group(1)}{m.group(2)}{int(m.group(3)) * SCALE}", head)
        write_text(out_dir, rel, head + tail)
        print(f"Patched {rel}")

    str_pat = re.compile(r'"(\d+,\d+,\d+,\d+)"')
    for rel in (rf"pc\{lang}\game\note\notememo.ipt", rf"pc\{lang}\mw\place.ipt"):
        if not os.path.exists(os.path.join(raw_dir, rel)):
            continue
        txt = read_text(raw_dir, rel)
        new_txt, n = str_pat.subn(lambda m: f'"{scale_csv_nums(m.group(1))}"', txt)
        write_text(out_dir, rel, new_txt)
        print(f"Patched {rel}: {n} clip rects")


def patch_lua_hardcoded(raw_dir: str, out_dir: str) -> None:
    repls = {
        r"system\extend\user\kara.lua": [
            ('anchorx="400"', 'anchorx="800"'),
            ('x="0,-1280"', 'x="0,-2560"'),
            ('top="80"', 'top="160"'),
        ],
        r"system\ui\backlog.lua": [('dragarea="0,-720,0,720"', 'dragarea="0,-1440,0,1440"')],
        r"system\extra\etc.lua": [('left="533"', 'left="1066"'), ('left="846"', 'left="1692"'), ('left="1118"', 'left="2236"')],
        r"system\extra\exfg.lua": [('x="384,0"', 'x="768,0"'), ('y="72,0"', 'y="144,0"'), ('x="-200,0"', 'x="-400,0"')],
        r"system\adv\select.lua": [('x="-50,0"', 'x="-100,0"'), ('x="50,0"', 'x="100,0"'), ('y="50,0"', 'y="100,0"'), ('y="-50,0"', 'y="-100,0"')],
        r"system\extend\user\map.lua": [('y="30,0"', 'y="60,0"'), ('y="-30,0"', 'y="-60,0"')],
        r"system\extend\user\note.lua": [('y="30,0"', 'y="60,0"'), ('y="-30,0"', 'y="-60,0"')],
        r"system\image\boot.lua": [("fo.width  = 4000", "fo.width  = 8000"), ("fo.height = 2000", "fo.height = 4000")],
        r"system\image\cache.lua": [
            ('size="12", left="0", top="0", width="400", height="80"', 'size="24", left="0", top="0", width="800", height="160"'),
            ('top="-200"', 'top="-400"'),
        ],
        r"system\ui\save.lua": [
            ("func(a[1], true , 11, -24)", "func(a[1], true , 11, -48)"),
            ("func(a[2], false, 12, -13)", "func(a[2], false, 12, -26)"),
            ("func(a[1], true , 13, 15)", "func(a[1], true , 13, 30)"),
            ("func(a[2], false, 14, 26)", "func(a[2], false, 14, 52)"),
        ],
    }
    for rel, pairs in repls.items():
        txt = read_text(raw_dir, rel)
        for a, b in pairs:
            txt = txt.replace(a, b)
        if rel.endswith("kara.lua"):
            txt = re.sub(r'clip="(\d+,\d+,\d+,\d+)"', lambda m: f'clip="{scale_csv_nums(m.group(1))}"', txt)
        write_text(out_dir, rel, txt)
        print(f"Patched {rel}")


def main():
    ap = argparse.ArgumentParser(description="Patch Artemis Engine configs/tables/scripts for native 2K")
    ap.add_argument("--raw-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--lang", default="cn", choices=("cn", "tw", "en"))
    args = ap.parse_args()

    if os.path.exists(args.out_dir):
        shutil.rmtree(args.out_dir)
    os.makedirs(args.out_dir, exist_ok=True)
    patch_system_ini(args.raw_dir, args.out_dir)
    patch_list_windows_tbl(args.raw_dir, args.out_dir)
    patch_lang_tbl(args.raw_dir, args.out_dir, args.lang)
    patch_ipt_files(args.raw_dir, args.out_dir, args.lang)
    patch_lua_hardcoded(args.raw_dir, args.out_dir)
    print(f"All script patches written to {args.out_dir}")


if __name__ == "__main__":
    main()
