"""
Category-routed 2K (2x) upscaling pipeline for The Shell Part I.
Supports full resume (skips already-written files) and low-VRAM CPU tile accumulation.

Default routing:
  - image/bg, scene image/bg2        -> 4x-UltraSharp (4x -> Lanczos 2x)
  - image/fg, image/fa (RGB + Alpha) -> RGB dilation + RealESRGAN_x4plus_anime_6B (4x -> Lanczos 2x)
  - image/ev, large image/cg         -> 4x_foolhardy_Remacri (4x -> Lanczos 2x)
  - UI, cga, staff, thumb, text bg2  -> Lanczos 2x
"""
import argparse
import os
import time
import numpy as np
from PIL import Image
import torch
from spandrel import ModelLoader


def load_img(path: str):
    im = Image.open(path)
    has_a = im.mode in ("RGBA", "LA") or ("transparency" in im.info)
    if has_a:
        arr = np.array(im.convert("RGBA"))
        return arr[:, :, :3], arr[:, :, 3]
    if im.mode == "L":
        return np.array(im.convert("RGB")), None
    return np.array(im.convert("RGB")), None


def dilate_rgb_by_alpha(rgb_np: np.ndarray, alpha_np: np.ndarray, iters: int = 6) -> np.ndarray:
    rgb = rgb_np.astype(np.float32)
    mask = alpha_np > 8
    h, w = alpha_np.shape
    for _ in range(iters):
        if mask.all():
            break
        num = np.zeros_like(rgb)
        den = np.zeros((h, w, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sr = slice(max(0, dy), h + min(0, dy))
            sc = slice(max(0, dx), w + min(0, dx))
            dr = slice(max(0, -dy), h + min(0, -dy))
            dc = slice(max(0, -dx), w + min(0, -dx))
            m = mask[sr, sc, None].astype(np.float32)
            num[dr, dc] += rgb[sr, sc] * m
            den[dr, dc] += m
        fill = (~mask) & (den[:, :, 0] > 0)
        if not fill.any():
            break
        rgb[fill] = num[fill] / den[fill]
        mask[fill] = True
    return rgb.astype(np.uint8)


def tile_infer(model, rgb_np: np.ndarray, device, tile: int = 384, overlap: int = 24) -> np.ndarray:
    scale = model.scale
    h, w, c = rgb_np.shape
    if h <= tile and w <= tile:
        with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.float16):
            t = torch.from_numpy(rgb_np).to(device).permute(2, 0, 1).unsqueeze(0).float().div_(255.0)
            return model(t).clamp_(0, 1).squeeze(0).permute(1, 2, 0).mul_(255.0).add_(0.5).to(torch.uint8).cpu().numpy()

    out = np.zeros((h * scale, w * scale, c), dtype=np.float32)
    weight = np.zeros((h * scale, w * scale, 1), dtype=np.float32)
    step = tile - overlap * 2
    ys = sorted(set(list(range(0, max(1, h - tile + 1), step)) + [max(0, h - tile)]))
    xs = sorted(set(list(range(0, max(1, w - tile + 1), step)) + [max(0, w - tile)]))
    ov = overlap * scale

    with torch.inference_mode(), torch.amp.autocast("cuda", dtype=torch.float16):
        for y in ys:
            y2 = min(h, y + tile)
            for x in xs:
                x2 = min(w, x + tile)
                patch = np.ascontiguousarray(rgb_np[y:y2, x:x2, :])
                t = torch.from_numpy(patch).to(device).permute(2, 0, 1).unsqueeze(0).float().div_(255.0)
                pred = model(t).clamp_(0, 1).squeeze(0).permute(1, 2, 0).float().cpu().numpy()
                ph, pw = y2 - y, x2 - x
                wy = np.ones((ph * scale,), dtype=np.float32)
                wx = np.ones((pw * scale,), dtype=np.float32)
                if y > 0:
                    wy[:ov] = np.linspace(0, 1, ov, dtype=np.float32)
                if y2 < h:
                    wy[-ov:] = np.linspace(1, 0, ov, dtype=np.float32)
                if x > 0:
                    wx[:ov] = np.linspace(0, 1, ov, dtype=np.float32)
                if x2 < w:
                    wx[-ov:] = np.linspace(1, 0, ov, dtype=np.float32)
                mask = (wy[:, None] * wx[None, :])[:, :, None]
                out[y * scale:y2 * scale, x * scale:x2 * scale] += pred * mask
                weight[y * scale:y2 * scale, x * scale:x2 * scale] += mask

    out /= np.maximum(weight, 1e-6)
    return np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)


def classify(rel: str, w: int, h: int, fsize: int, ev_model: str) -> str:
    low = rel.lower().replace("/", "\\")
    fn = os.path.basename(low)
    if low.startswith(("pc\\", "image\\cga\\", "image\\staff\\", "image\\thumb\\")):
        return "lanczos"
    if low.startswith("image\\bg\\"):
        return "ultrasharp"
    if low.startswith("image\\bg2\\"):
        if fsize < 30 * 1024 or any(s in fn for s in ("_cn.", "_en.", "_tw.", "pro1", "pro2", "pro3")):
            return "lanczos"
        return "ultrasharp"
    if low.startswith("image\\ev\\"):
        return ev_model
    if low.startswith("image\\cg\\"):
        return ev_model if max(w, h) >= 500 else "lanczos"
    if low.startswith(("image\\fg\\", "image\\fa\\")):
        return "anime6B"
    return "lanczos"


def main():
    ap = argparse.ArgumentParser(description="Upscale extracted The Shell Part I PNG assets to native 2K")
    ap.add_argument("--raw-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--models-dir", required=True, help="Folder containing RealESRGAN_x4plus_anime_6B.pth, 4x-UltraSharp.pth, 4x_foolhardy_Remacri.pth")
    ap.add_argument("--ev-model", choices=("anime6B", "remacri", "ultrasharp"), default="remacri")
    ap.add_argument("--tile", type=int, default=384)
    ap.add_argument("--compress", type=int, default=6)
    args = ap.parse_args()

    model_files = {
        "anime6B": os.path.join(args.models_dir, "RealESRGAN_x4plus_anime_6B.pth"),
        "remacri": os.path.join(args.models_dir, "4x_foolhardy_Remacri.pth"),
        "ultrasharp": os.path.join(args.models_dir, "4x-UltraSharp.pth"),
    }

    os.makedirs(args.out_dir, exist_ok=True)
    buckets = {"lanczos": [], "anime6B": [], "remacri": [], "ultrasharp": []}
    for root, _, files in os.walk(args.raw_dir):
        for fn in sorted(files):
            if not fn.lower().endswith(".png"):
                continue
            src = os.path.join(root, fn)
            rel = os.path.relpath(src, args.raw_dir)
            dst = os.path.join(args.out_dir, rel)
            if os.path.exists(dst):
                continue
            with Image.open(src) as im:
                w, h = im.size
            buckets[classify(rel, w, h, os.path.getsize(src), args.ev_model)].append((rel, src, dst, w, h))

    print("Pending counts:", {k: len(v) for k, v in buckets.items()}, flush=True)

    if buckets["lanczos"]:
        t0 = time.time()
        jobs = buckets["lanczos"]
        for idx, (_, src, dst, w, h) in enumerate(jobs, 1):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with Image.open(src) as im:
                if im.mode in ("P", "LA") or "transparency" in im.info:
                    im = im.convert("RGBA")
                elif im.mode == "1":
                    im = im.convert("L")
                elif im.mode not in ("RGB", "RGBA", "L"):
                    im = im.convert("RGB")
                im.resize((w * 2, h * 2), Image.LANCZOS).save(dst, "PNG", compress_level=args.compress)
            if idx % 150 == 0 or idx == len(jobs):
                print(f"[lanczos] {idx}/{len(jobs)} ({time.time() - t0:.1f}s)", flush=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loader = ModelLoader()
    for mname in ("anime6B", "ultrasharp", "remacri"):
        jobs = buckets[mname]
        if not jobs:
            continue
        model = loader.load_from_file(model_files[mname]).to(device).eval()
        if device.type == "cuda":
            model = model.half()
        print(f"\n=== [{mname}] Loaded ({len(jobs)} images) ===", flush=True)
        t_win = time.time()
        for idx, (rel, src, dst, w, h) in enumerate(jobs, 1):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".tmp"
            rgb, alpha = load_img(src)
            if alpha is not None:
                up4 = tile_infer(model, dilate_rgb_by_alpha(rgb, alpha, 6), device, tile=args.tile)
                rgb2 = np.array(Image.fromarray(up4).resize((w * 2, h * 2), Image.LANCZOS))
                a_up4 = tile_infer(model, np.repeat(alpha[:, :, None], 3, axis=2), device, tile=args.tile)[:, :, 0]
                a2 = np.array(Image.fromarray(a_up4).resize((w * 2, h * 2), Image.LANCZOS))
                Image.fromarray(np.dstack([rgb2, a2]), "RGBA").save(tmp, "PNG", compress_level=args.compress)
            else:
                up4 = tile_infer(model, rgb, device, tile=args.tile)
                rgb2 = np.array(Image.fromarray(up4).resize((w * 2, h * 2), Image.LANCZOS))
                Image.fromarray(rgb2, "RGB").save(tmp, "PNG", compress_level=args.compress)
            os.replace(tmp, dst)
            if device.type == "cuda" and torch.cuda.memory_reserved() > 3 * 1024**3:
                torch.cuda.empty_cache()
            if idx % 20 == 0 or idx == len(jobs):
                now = time.time()
                win = 20 if idx % 20 == 0 else (idx % 20)
                rate = (now - t_win) / win
                t_win = now
                print(f"[{mname}] {idx}/{len(jobs)} | {rel} | {rate:.2f}s/img | ETA {rate * (len(jobs) - idx) / 60:.1f} min", flush=True)
        del model
        if device.type == "cuda":
            torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
