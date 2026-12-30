"""
True 2K vector redraw for pc/cn/mw/dialog.png (menu & confirmation dialog buttons).
Replaces the blurry baked-in pink glow from the original 720p sprite sheet with crisp vector rendering.
"""
import argparse
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def redraw_dialog(raw_png: str, out_png: str, font_path: str) -> None:
    raw_dlg = Image.open(raw_png).convert("RGBA")
    canvas = Image.new("RGBA", (832, 480), (0, 0, 0, 0))
    canvas.paste(raw_dlg.crop((225, 177, 290, 240)).resize((130, 126), Image.NEAREST), (450, 354))

    f_long = ImageFont.truetype(font_path, 34)
    f_big = ImageFont.truetype(font_path, 40)
    f_sm = ImageFont.truetype(font_path, 26)

    def draw_btn(box_1x, text, font, hover=False):
        x1, y1, x2, y2 = [v * 2 for v in box_1x]
        if hover:
            glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            gd.rectangle([x1 - 2, y1 - 2, x2 + 1, y2 + 1], outline=(255, 40, 40, 175), width=4)
            canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(radius=3)))
            d = ImageDraw.Draw(canvas)
            d.rectangle([x1, y1, x2 - 1, y2 - 1], fill=(235, 203, 203, 255), outline=(235, 30, 30, 255), width=2)
        else:
            d = ImageDraw.Draw(canvas)
            d.rectangle([x1, y1, x2 - 1, y2 - 1], fill=(176, 176, 175, 255), outline=(105, 110, 118, 255), width=2)
        d = ImageDraw.Draw(canvas)
        bb = d.textbbox((0, 0), text, font=font)
        tx = (x1 + x2) / 2 - (bb[2] - bb[0]) / 2 - bb[0]
        ty = (y1 + y2) / 2 - (bb[3] - bb[1]) / 2 - bb[1]
        d.text((tx, ty + 1), text, font=font, fill=(90, 80, 85, 110))
        d.text((tx, ty), text, font=font, fill=(255, 255, 255, 255))

    buttons = [
        ((10, 10, 197, 37), (217, 10, 406, 37), "回到标题画面", f_long),
        ((10, 58, 197, 85), (217, 58, 406, 85), "结束游戏", f_long),
        ((10, 106, 197, 133), (217, 106, 406, 133), "结束场景回放", f_long),
        ((10, 152, 101, 184), (121, 152, 214, 184), "OK", f_big),
        ((10, 200, 101, 232), (121, 200, 214, 232), "Cancel", f_big),
        ((235, 150, 292, 170), (314, 149, 373, 171), "Cancel", f_sm),
    ]
    for b_norm, b_hov, label, fnt in buttons:
        draw_btn(b_norm, label, fnt, hover=False)
        draw_btn(b_hov, label, fnt, hover=True)

    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    canvas.save(out_png, "PNG", compress_level=6)
    print(f"Saved vector 2K dialog.png -> {out_png}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-png", required=True)
    ap.add_argument("--out-png", required=True)
    ap.add_argument("--font", default=r"C:\Windows\Fonts\msyhbd.ttc")
    args = ap.parse_args()
    redraw_dialog(args.raw_png, args.out_png, args.font)
