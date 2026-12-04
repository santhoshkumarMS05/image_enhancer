"""
Visionexa — super-resolution / face-restoration evaluation
===========================================================

Standard x2 SR protocol:
  HR image  --(bicubic x0.5, antialiased)-->  LR  --(method x2)-->  SR
  SR is compared with HR:
    PSNR / SSIM  on the Y channel (BT.601), 2-px border cropped  (higher = better)
    LPIPS (AlexNet)  on RGB                                      (lower  = better)
    time per image (CPU)

Methods
  Bicubic                  — baseline
  Lanczos                  — the app's old upscaler
  Real-ESRGAN              — models.SuperResolver (compact x4v3, denoise 0.5), no input cap
  Real-ESRGAN + GFPGAN     — people set only: models.FaceRestorer on the SR output

Datasets
  Set14    — downloaded automatically into eval/data/Set14 (14 HR images)
  people   — optional folder of your own photos of people (--people DIR)

Usage (from backend/):
  python eval/evaluate.py                       # Set14 only
  python eval/evaluate.py --people eval/data/people
  python eval/evaluate.py --no-lpips            # skip LPIPS (no AlexNet download)

Writes eval/results/results.csv (per image) and eval/results/summary.md (mean table).
NOTE: GAN-based SR is tuned for perceptual quality, so its PSNR/SSIM is often
equal to or lower than bicubic while LPIPS is clearly better — expected behaviour.
"""

import argparse
import csv
import os
import sys
import time
import urllib.request

import cv2
import numpy as np
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
sys.path.insert(0, BACKEND)

SET14_URL = ("https://raw.githubusercontent.com/jbhuang0604/SelfExSR/master/"
             "data/Set14/image_SRF_2/img_{:03d}_SRF_2_HR.png")
SCALE = 2
MAX_HR_SIDE = 1024          # people photos are resized to this first (CPU time)
IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp")


# ── data ──────────────────────────────────────────────────
def download_set14(dest: str) -> list:
    os.makedirs(dest, exist_ok=True)
    paths = []
    for i in range(1, 15):
        p = os.path.join(dest, f"set14_{i:02d}.png")
        if not os.path.isfile(p):
            print(f"  downloading Set14 {i}/14")
            urllib.request.urlretrieve(SET14_URL.format(i), p)
        paths.append(p)
    return paths


def list_images(folder: str) -> list:
    return sorted(os.path.join(folder, f) for f in os.listdir(folder)
                  if f.lower().endswith(IMG_EXT))


def load_hr(path: str, max_side: int = None) -> np.ndarray:
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"cannot read {path}")
    h, w = img.shape[:2]
    if max_side and max(h, w) > max_side:
        f = max_side / max(h, w)
        img = cv2.resize(img, (round(w * f), round(h * f)), interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]
    return img[: h - h % SCALE, : w - w % SCALE]   # divisible by scale


def make_lr(hr_bgr: np.ndarray) -> np.ndarray:
    """Antialiased bicubic downscale (PIL), the usual way SR test pairs are made."""
    h, w = hr_bgr.shape[:2]
    rgb = Image.fromarray(cv2.cvtColor(hr_bgr, cv2.COLOR_BGR2RGB))
    lr = rgb.resize((w // SCALE, h // SCALE), Image.BICUBIC)
    return cv2.cvtColor(np.asarray(lr), cv2.COLOR_RGB2BGR)


# ── metrics ───────────────────────────────────────────────
def y_channel(bgr: np.ndarray) -> np.ndarray:
    """BT.601 luma, same as MATLAB rgb2ycbcr (range 16–235)."""
    b, g, r = [bgr[:, :, i].astype(np.float64) / 255.0 for i in range(3)]
    return 16.0 + 65.481 * r + 128.553 * g + 24.966 * b


def psnr_ssim(sr: np.ndarray, hr: np.ndarray, shave: int = SCALE):
    ys, yh = y_channel(sr), y_channel(hr)
    if shave:
        ys, yh = ys[shave:-shave, shave:-shave], yh[shave:-shave, shave:-shave]
    p = peak_signal_noise_ratio(yh, ys, data_range=255)
    s = structural_similarity(yh, ys, data_range=255, gaussian_weights=True,
                              sigma=1.5, use_sample_covariance=False)
    return float(p), float(s)


class LPIPSMetric:
    def __init__(self):
        import torch
        import lpips
        self.torch = torch
        self.net = lpips.LPIPS(net="alex", verbose=False).eval()

    def __call__(self, sr: np.ndarray, hr: np.ndarray) -> float:
        t = self.torch
        def to_t(x):
            x = cv2.cvtColor(x, cv2.COLOR_BGR2RGB).astype(np.float32) / 127.5 - 1.0
            return t.from_numpy(x).permute(2, 0, 1).unsqueeze(0)
        with t.no_grad():
            return float(self.net(to_t(sr), to_t(hr)).item())


# ── methods ───────────────────────────────────────────────
def build_methods(with_faces: bool):
    from models import SuperResolver, FaceRestorer

    sr = SuperResolver()
    if not sr.available:
        sys.exit(f"Real-ESRGAN not available: {sr.load_error}")

    def bicubic(lr):
        h, w = lr.shape[:2]
        return cv2.resize(lr, (w * SCALE, h * SCALE), interpolation=cv2.INTER_CUBIC)

    def lanczos(lr):
        h, w = lr.shape[:2]
        return cv2.resize(lr, (w * SCALE, h * SCALE), interpolation=cv2.INTER_LANCZOS4)

    def realesrgan(lr):
        out, _ = sr.upscale(lr, scale=SCALE, max_input=10 ** 6)   # no input cap
        return out

    methods = {"Bicubic": bicubic, "Lanczos": lanczos, "Real-ESRGAN": realesrgan}

    if with_faces:
        fr = FaceRestorer()
        if fr.available:
            def realesrgan_gfpgan(lr):
                out, _, _ = fr.restore(realesrgan(lr))
                return out
            methods["Real-ESRGAN + GFPGAN"] = realesrgan_gfpgan
        else:
            print(f"  GFPGAN not available ({fr.load_error}) — skipping that method")
    return methods


# ── main ──────────────────────────────────────────────────
def evaluate(name, paths, methods, lpips_metric, rows, max_side=None, save_dir=None):
    print(f"\n[{name}] {len(paths)} images")
    for path in paths:
        hr = load_hr(path, max_side)
        lr = make_lr(hr)
        line = [os.path.basename(path)]
        for m_name, fn in methods.items():
            t0 = time.perf_counter()
            out = fn(lr)
            ms = (time.perf_counter() - t0) * 1000
            out = out[: hr.shape[0], : hr.shape[1]]
            p, s = psnr_ssim(out, hr)
            l = lpips_metric(out, hr) if lpips_metric else None
            rows.append({"dataset": name, "image": os.path.basename(path), "method": m_name,
                         "psnr": p, "ssim": s, "lpips": l, "time_ms": ms,
                         "hr_size": f"{hr.shape[1]}x{hr.shape[0]}"})
            line.append(f"{m_name}: {p:.2f}/{s:.4f}" + (f"/{l:.4f}" if l is not None else ""))
            if save_dir:
                os.makedirs(save_dir, exist_ok=True)
                stem = os.path.splitext(os.path.basename(path))[0]
                cv2.imwrite(os.path.join(save_dir, f"{name}_{stem}_{m_name.replace(' ', '').replace('+', '_')}.png"), out)
        print("  " + " | ".join(line))


def summarise(rows, with_lpips):
    out = []
    for ds in dict.fromkeys(r["dataset"] for r in rows):
        out.append(f"\n**{ds}** ({len({r['image'] for r in rows if r['dataset'] == ds})} images, x{SCALE})\n")
        hdr = "| Method | PSNR (dB) ↑ | SSIM ↑ |" + (" LPIPS ↓ |" if with_lpips else "") + " Time / image (CPU) |"
        out.append(hdr)
        out.append("|---|---|---|" + ("---|" if with_lpips else "") + "---|")
        for m in dict.fromkeys(r["method"] for r in rows if r["dataset"] == ds):
            rs = [r for r in rows if r["dataset"] == ds and r["method"] == m]
            cell = f"| {m} | {np.mean([r['psnr'] for r in rs]):.2f} | {np.mean([r['ssim'] for r in rs]):.4f} |"
            if with_lpips:
                cell += f" {np.mean([r['lpips'] for r in rs]):.4f} |"
            ms = np.mean([r["time_ms"] for r in rs])
            cell += f" {ms / 1000:.2f} s |" if ms >= 100 else f" {ms:.0f} ms |"
            out.append(cell)
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--people", help="folder with your own photos of people (optional)")
    ap.add_argument("--no-set14", action="store_true", help="skip Set14")
    ap.add_argument("--no-lpips", action="store_true", help="skip LPIPS")
    ap.add_argument("--save-outputs", action="store_true", help="save every SR output image")
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    args = ap.parse_args()

    lpips_metric = None
    if not args.no_lpips:
        try:
            lpips_metric = LPIPSMetric()
        except Exception as e:
            print(f"LPIPS unavailable ({e}); continuing without it. Use --no-lpips to silence.")

    rows = []
    save_dir = os.path.join(args.out, "outputs") if args.save_outputs else None
    if not args.no_set14:
        paths = download_set14(os.path.join(HERE, "data", "Set14"))
        evaluate("Set14", paths, build_methods(with_faces=False), lpips_metric, rows, save_dir=save_dir)
    if args.people:
        paths = list_images(args.people)
        evaluate("People", paths, build_methods(with_faces=True), lpips_metric, rows,
                 max_side=MAX_HR_SIDE, save_dir=save_dir)

    if not rows:
        sys.exit("nothing evaluated")
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "results.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    table = summarise(rows, lpips_metric is not None)
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as f:
        f.write(table + "\n")
    print("\n" + table)
    print(f"\nSaved: {args.out}/results.csv, summary.md")


if __name__ == "__main__":
    main()
