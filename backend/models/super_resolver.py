"""
Real-ESRGAN super-resolution (compact model, loaded via spandrel, no basicsr).

Load once at app start:
    sr = SuperResolver()
    out_bgr, info = sr.upscale(img_bgr)

Speed strategy (CPU-only laptops):
  - Model: realesr-general-x4v3 (Real-ESRGAN "compact", SRVGGNet, ~1.2M params),
    ~3x faster than RealESRGAN_x2plus (RRDB, ~16.7M params).
  - Inputs larger than MAX_SR_INPUT are area-downscaled to it before the model;
    the x4 model output is then resized to the 2x target, so no resolution is lost
    for any target up to 4 * MAX_SR_INPUT.
  - Inputs larger than UPSCALE_LIMIT are already high-resolution: they are
    returned unchanged (1x) and the rest of the pipeline runs at original size.

info = {"model": str, "ran": bool, "scale": float, "time_ms": int, ["reason": str]}
Falls back to Lanczos when the weights are missing, loading fails or inference fails.
"""

import os
import time
import logging

import cv2
import numpy as np

log = logging.getLogger(__name__)

WEIGHTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "weights")
DEFAULT_WEIGHTS = os.path.join(WEIGHTS_DIR, "realesr-general-x4v3.pth")
# "weak denoise" twin of the compact model; blended in for texture retention
WDN_WEIGHTS = os.path.join(WEIGHTS_DIR, "realesr-general-wdn-x4v3.pth")

MODEL_NAME = "Real-ESRGAN (compact)"
FALLBACK_NAME = "Lanczos (fallback)"
SKIPPED_NAME = "None (already high-res)"


class SuperResolver:
    SCALE = 2               # output scale the app asks for
    MAX_SR_INPUT = 640      # longest side fed to the model (CPU time cap)
    UPSCALE_LIMIT = 1200    # longest side above this -> no upscaling (already high-res)
    TILE = 640              # tile size (model-input px)
    TILE_PAD = 32           # overlap on each side of a tile (model-input px)
    DENOISE_STRENGTH = 0.5  # 1.0 = full denoise (plastic skin), 0.0 = keep noise.
                            # Official Real-ESRGAN "-dn" option: blends x4v3 with wdn-x4v3.

    def __init__(self, weights_path: str = DEFAULT_WEIGHTS, wdn_path: str = WDN_WEIGHTS):
        self.model = None
        self.model_scale = None
        self.device = None
        self.torch = None
        self.load_error = None
        try:
            import torch
            from spandrel import ModelLoader, ImageModelDescriptor

            if not os.path.isfile(weights_path):
                raise FileNotFoundError(f"weights not found: {weights_path}")

            self.torch = torch
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            self.denoise = 1.0
            if os.path.isfile(wdn_path) and self.DENOISE_STRENGTH < 1.0:
                a = self._state_dict(weights_path)
                b = self._state_dict(wdn_path)
                d = self.DENOISE_STRENGTH
                desc = ModelLoader().load_from_state_dict({k: d * a[k] + (1 - d) * b[k] for k in a})
                self.denoise = d
            else:
                desc = ModelLoader().load_from_file(weights_path)
            if not isinstance(desc, ImageModelDescriptor):
                raise TypeError("weights are not a single-image model")
            self.model_scale = int(desc.scale)
            self.model = desc.model.to(self.device).eval()
            log.info("SuperResolver: %s (x%d, denoise %.1f) loaded on %s", MODEL_NAME, self.model_scale, self.denoise, self.device)
        except Exception as e:  # never crash the app
            self.model = None
            self.load_error = str(e)
            log.warning("SuperResolver: falling back to Lanczos (%s)", e)

    @property
    def available(self) -> bool:
        return self.model is not None

    # ── public ────────────────────────────────────────────
    def upscale(self, img_bgr: np.ndarray, scale: float = None, max_input: int = None):
        """scale: output scale (default SCALE=2). max_input: longest side fed to the model
        (default MAX_SR_INPUT); larger inputs are area-downscaled first."""
        t0 = time.perf_counter()
        h, w = img_bgr.shape[:2]

        def done(out, model, ran, reason=None):
            info = {"model": model, "ran": ran,
                    "scale": round(out.shape[1] / w, 3),
                    "time_ms": int((time.perf_counter() - t0) * 1000)}
            if reason:
                info["reason"] = reason
            return out, info

        # Already high resolution -> keep size, skip SR entirely
        if max(h, w) > self.UPSCALE_LIMIT:
            return done(img_bgr.copy(), SKIPPED_NAME, False,
                        f"input larger than {self.UPSCALE_LIMIT}px")

        scale = float(scale or self.SCALE)
        max_input = int(max_input or self.MAX_SR_INPUT)
        target = (max(1, round(w * scale)), max(1, round(h * scale)))
        reason = None
        if self.available:
            try:
                src = img_bgr
                longest = max(h, w)
                if longest > max_input:
                    f = max_input / longest
                    src = cv2.resize(img_bgr, (max(1, round(w * f)), max(1, round(h * f))),
                                     interpolation=cv2.INTER_AREA)
                sr = self._run_model(src)
                interp = cv2.INTER_AREA if sr.shape[1] >= target[0] else cv2.INTER_CUBIC
                out = cv2.resize(sr, target, interpolation=interp) if sr.shape[1::-1] != target else sr
                return done(out, MODEL_NAME, True)
            except Exception as e:
                reason = f"inference failed: {e}"
                log.warning("SuperResolver: %s", reason)
        else:
            reason = "model not loaded"

        out = cv2.resize(img_bgr, target, interpolation=cv2.INTER_LANCZOS4)
        return done(out, FALLBACK_NAME, False, reason)

    # ── internals ─────────────────────────────────────────
    def _state_dict(self, path):
        sd = self.torch.load(path, map_location="cpu", weights_only=True)
        return sd.get("params_ema", sd.get("params", sd))

    def _run_model(self, img_bgr: np.ndarray) -> np.ndarray:
        torch = self.torch
        if img_bgr.ndim == 2:
            img_bgr = cv2.cvtColor(img_bgr, cv2.COLOR_GRAY2BGR)
        elif img_bgr.shape[2] == 4:
            img_bgr = cv2.cvtColor(img_bgr, cv2.COLOR_BGRA2BGR)

        rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        x = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0).to(self.device)

        with torch.no_grad():
            y = self._tiled(x)

        out = y.squeeze(0).permute(1, 2, 0).clamp_(0, 1).cpu().numpy()
        out = (out * 255.0 + 0.5).astype(np.uint8)
        return cv2.cvtColor(out, cv2.COLOR_RGB2BGR)

    def _tiled(self, x):
        """Run the model tile-by-tile with overlap; keeps CPU memory bounded."""
        torch = self.torch
        _, c, h, w = x.shape
        s, T, P = self.model_scale, self.TILE, self.TILE_PAD
        out = torch.zeros((1, c, h * s, w * s), dtype=x.dtype, device=x.device)

        for y0 in range(0, h, T):
            for x0 in range(0, w, T):
                y1, x1 = min(y0 + T, h), min(x0 + T, w)
                # padded input window
                py0, px0 = max(y0 - P, 0), max(x0 - P, 0)
                py1, px1 = min(y1 + P, h), min(x1 + P, w)
                tile_out = self.model(x[:, :, py0:py1, px0:px1])
                # crop away the padding in output space
                oy0, ox0 = (y0 - py0) * s, (x0 - px0) * s
                oy1, ox1 = oy0 + (y1 - y0) * s, ox0 + (x1 - x0) * s
                out[:, :, y0 * s:y1 * s, x0 * s:x1 * s] = tile_out[:, :, oy0:oy1, ox0:ox1]
        return out
