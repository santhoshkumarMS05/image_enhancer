"""
GFPGAN v1.4 face restoration (loaded via spandrel, no basicsr / facexlib).

Load once at app start:
    fr = FaceRestorer()
    img_bgr, info, face_mask = fr.restore(img_bgr)

Pipeline per face:
  1. YuNet (OpenCV FaceDetectorYN) -> box + 5 landmarks
  2. Similarity-align the face to the FFHQ 512x512 template (same as GFPGAN's facexlib)
  3. GFPGAN v1.4 restores the 512x512 crop
  4. Inverse-warp back, feathered paste, blended with the original face
     (FIDELITY < 1 keeps identity / eye colour closer to the input)

face_mask: float32 (H, W) 0..1 where faces were restored — the engine keeps its
own skin smoothing off these regions. Returns the input unchanged (and an empty
mask) when the models are missing or anything fails.
"""

import os
import time
import logging

import cv2
import numpy as np

log = logging.getLogger(__name__)

WEIGHTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "weights")
GFPGAN_WEIGHTS = os.path.join(WEIGHTS_DIR, "GFPGANv1.4.pth")
YUNET_WEIGHTS = os.path.join(WEIGHTS_DIR, "face_detection_yunet_2023mar.onnx")

MODEL_NAME = "GFPGAN v1.4"

# FFHQ 5-point template for 512x512 (right eye, left eye, nose, right mouth, left mouth)
FFHQ_TEMPLATE_512 = np.array([
    [192.98138, 239.94708],
    [318.90277, 240.19360],
    [256.63416, 314.01935],
    [201.26117, 371.41043],
    [313.08905, 371.15118],
], dtype=np.float32)


class FaceRestorer:
    FACE_SIZE = 512
    MAX_FACES = 5           # restore at most the 5 largest faces (CPU time)
    MIN_FACE = 40           # px (box width in the image being restored)
    DETECT_MAX_SIDE = 1280  # detection runs on a copy downscaled to this
    SCORE_THRESHOLD = 0.7
    FIDELITY = 0.7          # 1.0 = pure GFPGAN, lower = closer to the original face

    def __init__(self, gfpgan_path: str = GFPGAN_WEIGHTS, yunet_path: str = YUNET_WEIGHTS):
        self.model = None
        self.detector = None
        self.torch = None
        self.device = None
        self.load_error = None
        try:
            import torch
            from spandrel import ModelLoader

            for p in (gfpgan_path, yunet_path):
                if not os.path.isfile(p):
                    raise FileNotFoundError(f"weights not found: {p}")

            self.torch = torch
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            desc = ModelLoader().load_from_file(gfpgan_path)
            desc.model.to(self.device).eval()
            self.model = desc
            self.detector = cv2.FaceDetectorYN.create(yunet_path, "", (320, 320), self.SCORE_THRESHOLD)
            log.info("FaceRestorer: %s + YuNet loaded on %s", MODEL_NAME, self.device)
        except Exception as e:  # never crash the app
            self.model = None
            self.detector = None
            self.load_error = str(e)
            log.warning("FaceRestorer: unavailable, faces will not be restored (%s)", e)

    @property
    def available(self) -> bool:
        return self.model is not None and self.detector is not None

    # ── public ────────────────────────────────────────────
    def detect(self, img_bgr: np.ndarray) -> np.ndarray:
        """Returns (N, 15) YuNet rows in full-image coordinates, largest first."""
        h, w = img_bgr.shape[:2]
        f = min(1.0, self.DETECT_MAX_SIDE / max(h, w))
        small = img_bgr if f == 1.0 else cv2.resize(img_bgr, (round(w * f), round(h * f)),
                                                    interpolation=cv2.INTER_AREA)
        self.detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.detector.detect(small)
        if faces is None or len(faces) == 0:
            return np.zeros((0, 15), dtype=np.float32)
        faces = faces.copy()
        faces[:, :14] /= f
        faces = faces[faces[:, 2] >= self.MIN_FACE]
        order = np.argsort(-(faces[:, 2] * faces[:, 3]))
        return faces[order][: self.MAX_FACES]

    def restore(self, img_bgr: np.ndarray):
        t0 = time.perf_counter()
        h, w = img_bgr.shape[:2]
        face_mask = np.zeros((h, w), dtype=np.float32)
        info = {"model": "None", "faces": 0, "time_ms": 0}
        if not self.available:
            return img_bgr, info, face_mask
        try:
            faces = self.detect(img_bgr)
            out = img_bgr.astype(np.float32)
            for row in faces:
                lm = row[4:14].reshape(5, 2).astype(np.float32)
                M, _ = cv2.estimateAffinePartial2D(lm, FFHQ_TEMPLATE_512, method=cv2.LMEDS)
                if M is None:
                    continue
                crop = cv2.warpAffine(img_bgr, M, (self.FACE_SIZE, self.FACE_SIZE),
                                      flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                      borderValue=(135, 133, 132))
                restored = self._run_model(crop)

                Minv = cv2.invertAffineTransform(M)
                back = cv2.warpAffine(restored, Minv, (w, h), flags=cv2.INTER_LANCZOS4,
                                      borderMode=cv2.BORDER_CONSTANT).astype(np.float32)
                m = self._paste_mask(Minv, (h, w), face_w=float(row[2]))
                # Detail from GFPGAN (L channel), colour from the original (a, b):
                # keeps eye colour / skin tone / identity, gains structure.
                back = self._keep_original_colour(back, img_bgr)
                a = (m * self.FIDELITY)[:, :, None]
                out = out * (1.0 - a) + back * a
                face_mask = np.maximum(face_mask, m)
                info["faces"] += 1
            if info["faces"]:
                info["model"] = MODEL_NAME
            info["time_ms"] = int((time.perf_counter() - t0) * 1000)
            return np.clip(out, 0, 255).astype(np.uint8), info, face_mask
        except Exception as e:
            log.warning("FaceRestorer: restore failed (%s)", e)
            info["time_ms"] = int((time.perf_counter() - t0) * 1000)
            return img_bgr, info, np.zeros((h, w), dtype=np.float32)

    # ── internals ─────────────────────────────────────────
    def _run_model(self, crop_bgr: np.ndarray) -> np.ndarray:
        torch = self.torch
        x = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        x = torch.from_numpy(x).permute(2, 0, 1).unsqueeze(0).to(self.device)
        with torch.no_grad():
            y = self.model(x)
        y = y.squeeze(0).permute(1, 2, 0).clamp(0, 1).cpu().numpy()
        return cv2.cvtColor((y * 255.0 + 0.5).astype(np.uint8), cv2.COLOR_RGB2BGR)

    @staticmethod
    def _keep_original_colour(restored_bgr: np.ndarray, original_bgr: np.ndarray) -> np.ndarray:
        r = cv2.cvtColor(np.clip(restored_bgr, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB)
        o = cv2.cvtColor(original_bgr, cv2.COLOR_BGR2LAB)
        o_ab = cv2.GaussianBlur(o[:, :, 1:], (3, 3), 0)   # drop chroma noise
        lab = np.dstack([r[:, :, 0], o_ab])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR).astype(np.float32)

    def _paste_mask(self, Minv: np.ndarray, shape: tuple, face_w: float) -> np.ndarray:
        """Feathered mask of the aligned 512 crop, warped back into the image."""
        h, w = shape
        S = self.FACE_SIZE
        m = np.zeros((S, S), dtype=np.float32)
        # ellipse covering the face (not the hair / background corners of the crop)
        # stays >= 2*sigma inside the crop so the feather never hits the crop edge
        cv2.ellipse(m, (S // 2, int(S * 0.50)), (int(S * 0.38), int(S * 0.40)), 0, 0, 360, 1.0, -1)
        m = cv2.GaussianBlur(m, (0, 0), sigmaX=S * 0.04)
        return np.clip(cv2.warpAffine(m, Minv, (w, h), flags=cv2.INTER_LINEAR), 0.0, 1.0)
