"""
U²-Net human segmentation via rembg (u2net_human_seg).

Load once at app start:
    seg = Segmenter()
    mask = seg.subject_mask(img_bgr)   # float32 (H, W) in 0..1, or None

Returns None on any failure so the engine can fall back to the
Haar-face rectangle mask.
"""

import os
import time
import logging

import cv2
import numpy as np

log = logging.getLogger(__name__)

WEIGHTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "weights")
MODEL_NAME = "U²-Net"


class Segmenter:
    REMBG_MODEL = "u2net_human_seg"
    MIN_COVERAGE = 0.01   # mask covering <1% of the image = "no person found"

    def __init__(self, model_name: str = REMBG_MODEL):
        self.session = None
        self.load_error = None
        self.last_time_ms = 0
        try:
            # Keep the .onnx in backend/weights instead of ~/.u2net
            os.makedirs(WEIGHTS_DIR, exist_ok=True)
            os.environ.setdefault("U2NET_HOME", WEIGHTS_DIR)
            from rembg import new_session
            self.session = new_session(model_name)
            log.info("Segmenter: %s (%s) loaded", MODEL_NAME, model_name)
        except Exception as e:  # never crash the app
            self.session = None
            self.load_error = str(e)
            log.warning("Segmenter: unavailable, Haar fallback will be used (%s)", e)

    @property
    def available(self) -> bool:
        return self.session is not None

    def subject_mask(self, img_bgr: np.ndarray, out_shape: tuple = None):
        """
        img_bgr   : input image (any size).
        out_shape : (h, w) to resize the mask to; defaults to the image size.
        """
        if not self.available:
            return None
        t0 = time.perf_counter()
        try:
            from PIL import Image

            if img_bgr.ndim == 2:
                img_bgr = cv2.cvtColor(img_bgr, cv2.COLOR_GRAY2BGR)
            elif img_bgr.shape[2] == 4:
                img_bgr = cv2.cvtColor(img_bgr, cv2.COLOR_BGRA2BGR)

            pil = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
            masks = self.session.predict(pil)
            if not masks:
                return None
            mask = np.asarray(masks[0].convert("L"), dtype=np.float32) / 255.0

            h, w = out_shape if out_shape is not None else img_bgr.shape[:2]
            if mask.shape != (h, w):
                mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_LINEAR)

            if float((mask > 0.5).mean()) < self.MIN_COVERAGE:
                return None
            return np.clip(mask, 0.0, 1.0).astype(np.float32)
        except Exception as e:
            log.warning("Segmenter: inference failed (%s)", e)
            return None
        finally:
            self.last_time_ms = int((time.perf_counter() - t0) * 1000)
