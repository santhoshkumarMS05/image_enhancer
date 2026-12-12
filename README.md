# Visionexa — Intelligent Image Enhancer

Full-stack web app that analyses a photo and enhances it with a **hybrid pipeline**: deep-learning models (Real-ESRGAN, GFPGAN, U²-Net) do the hard parts, and classic region-aware OpenCV processing does controllable finishing. Built for **photos of people**. Everything runs **locally**, using CPU-only PyTorch in the provided setup, with no external inference API keys needed.

\<p align="center">   \<img src="docs/before_after_shelby.jpg" alt="Before / after" width="900" /> \</p>

\<p align="center">   \<img src="docs/face_closeup_shelby.jpg" alt="Face close-up: before / after" width="900" /> \</p>

## Highlights

- **AI super-resolution** using Real-ESRGAN (compact model with a denoise-strength blend). The upscale factor (1×–2×) is chosen from image size and a blur score, so clear photos retain their existing details instead of being unnecessarily processed by a GAN.
- **Face restoration** using GFPGAN v1.4, with YuNet face detection and FFHQ 5-point alignment. Detail (luminance) comes from GFPGAN and colour comes from the original, helping retain the original skin tone and eye colour while reducing unwanted colour shifts. Exact identity preservation is not guaranteed.
- **Person segmentation** using U²-Net (human-seg), which replaces a face-rectangle heuristic with a pixel-level subject mask for more accurate region-aware processing.
- **Structure-protected finishing.** Facial features, hair strands and edges are masked out of smoothing, so skin is cleaned without a plastic look. A light clarity pass then defines eyes, brows and jawline.
- **Fail-safe.** Every model has a fallback (Lanczos / Haar / skip), so missing weights or model failures do not crash the enhancement pipeline.
- Quality analysis (blur, noise, resolution, brightness, contrast, colour, exposure, faces), JWT auth, PostgreSQL history, and a React UI with a before/after slider.

## Pipeline

\<p align="center">
&#x20; \<img src="docs/pipeline.png" alt="Visionexa pipeline" width="900" />
\</p>

### Segmentation: old vs new

The old pipeline grew a rectangle out of Haar face detections, which gave false faces and blocky masks covering the background. U²-Net provides a more detailed, pixel-level person mask. Haar-based region detection remains available as a fallback if segmentation is unavailable.

\<p align="center">
&#x20; \<img src="docs/segmentation_comparison.jpg" alt="Haar rectangle vs U2-Net mask" width="900" />
\</p>

### Smart upscaling rules

| Input (longest side)                           | Scale                        | Method                                                       |
| ---------------------------------------------- | ---------------------------- | ------------------------------------------------------------ |
| ≤ 640 px                                       | 2×                           | Real-ESRGAN                                                  |
| 641–1200 px, blurry (Laplacian variance < 300) | 1.25×–2× (blurrier → larger) | Real-ESRGAN (model input ≤ 960 px)                           |
| 641–1200 px, clear                             | 1.25×                        | Lanczos. GAN SR may alter fine textures such as fabric weave |
| > 1200 px                                      | 1×                           | Enhancement only                                             |

## Models

| Model                                                               | Role                         | Why this one                                                                                                                                                                                                                       | Paper                                                                                         |
| ------------------------------------------------------------------- | ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| **Real-ESRGAN** `realesr-general-x4v3` (+ `wdn` blend, denoise 0.5) | Super-resolution             | Trained on realistic degradations (blur, noise, JPEG). The compact SRVGG variant has around 1.2M parameters and is designed to be faster than larger RRDB-based models on CPU. The denoise blend helps retain natural skin texture | [Wang et al., 2021](https://arxiv.org/abs/2107.10833)                                         |
| **GFPGAN v1.4**                                                     | Face restoration             | Uses a generative facial prior to restore eyes, brows, lips and skin details from degraded faces. Original colour channels are retained to reduce unwanted colour shifts                                                           | [Wang et al., CVPR 2021](https://arxiv.org/abs/2101.04061)                                    |
| **U²-Net** `u2net_human_seg` (via rembg)                            | Person segmentation          | Generates a detailed person mask for region-aware image processing                                                                                                                                                                 | [Qin et al., 2020](https://arxiv.org/abs/2005.09007)                                          |
| **YuNet** (OpenCV `FaceDetectorYN`)                                 | Face detection + 5 landmarks | Lightweight and fast on CPU. Its five facial landmarks are used to align faces before GFPGAN restoration                                                                                                                           | [Wu et al., 2023](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) |

Real-ESRGAN and GFPGAN PyTorch models are loaded using [spandrel](https://github.com/chaiNNer-org/spandrel), avoiding the need for `basicsr` and `facexlib` and their associated torchvision version conflicts. U²-Net is loaded separately through `rembg` using ONNX Runtime, while YuNet is loaded through OpenCV's `FaceDetectorYN`.

## Tech Stack

**Backend:** Python 3.10, Flask, PyTorch (CPU), spandrel, rembg / ONNX Runtime, OpenCV, NumPy, Pillow, PostgreSQL (psycopg2), PyJWT

**Frontend:** React, Vite, Tailwind CSS, Framer Motion, Lucide React

## Project Structure

```text
image_enhancer/
├── backend/
│   ├── app.py                    # Flask API, auth, DB, model loading
│   ├── enhancement_engine.py     # analysis + enhancement pipeline
│   ├── models/
│   │   ├── super_resolver.py     # Real-ESRGAN (spandrel)
│   │   ├── face_restorer.py      # GFPGAN v1.4 + YuNet alignment
│   │   └── segmenter.py          # U²-Net (rembg)
│   ├── weights/                  # model files (not in git, see setup)
│   ├── requirements.txt
│   ├── .env.example
│   └── eval/
│       └── evaluate.py           # PSNR / SSIM / LPIPS benchmark
├── frontend/
│   └── src/ (App.jsx, components/, assets/)
└── docs/                         # README images
```

## Setup

### 1. Backend

Requirements: **Python 3.10** and **PostgreSQL**.

```bash
cd backend
pip install torch==2.8.0 torchvision==0.23.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

The provided installation uses CPU-only PyTorch. The model wrappers can select CUDA automatically if a CUDA-enabled PyTorch installation and compatible GPU are available instead.

### 2. Download model weights (about 535 MB) into `backend/weights/`

```bash
cd backend/weights
curl -L -o realesr-general-x4v3.pth     https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
curl -L -o realesr-general-wdn-x4v3.pth https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-wdn-x4v3.pth
curl -L -o GFPGANv1.4.pth               https://github.com/TencentARC/GFPGAN/releases/download/v1.3.0/GFPGANv1.4.pth
curl -L -o u2net_human_seg.onnx         https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net_human_seg.onnx
curl -L -o face_detection_yunet_2023mar.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
```

On Windows PowerShell, use `curl.exe` instead of `curl`.

### 3. Database and environment

```sql
CREATE DATABASE image_enhancer;
```

Copy `backend/.env.example` to `backend/.env` and fill in your PostgreSQL password and a JWT secret. Tables and columns are created automatically on startup.

### 4. Run

```bash
# backend → http://127.0.0.1:5000
cd backend
python app.py

# frontend → http://localhost:5173
cd frontend
npm install
npm run dev
```

On startup the backend prints which models loaded:

```text
[MODELS] SR: Real-ESRGAN (compact) | Segmentation: U²-Net | Faces: GFPGAN v1.4
```

## API

| Method | Endpoint                              | Description                                                                        |
| ------ | ------------------------------------- | ---------------------------------------------------------------------------------- |
| POST   | `/register`, `/login`                 | JWT authentication                                                                 |
| POST   | `/upload`                             | form-data `file` (≤ 10 MB) and optional `mode` = `natural` / `balanced` / `strong` |
| GET    | `/images`, `/images/<id>`             | User history                                                                       |
| GET    | `/uploads/<file>`, `/enhanced/<file>` | Image files                                                                        |
| GET    | `/health`                             | Status and loaded models                                                           |

The `/upload` response includes the quality analysis, the list of applied enhancements, and model information:

```json
{
  "sr_model": "Real-ESRGAN (compact)",
  "segmentation": "U²-Net",
  "face_restoration": "GFPGAN v1.4",
  "faces_restored": 1,
  "timings_ms": {
    "analysis": 92,
    "sr": 2897,
    "face_restore": 3284,
    "segmentation": 1385,
    "total": 8098
  }
}
```

## Evaluation

Standard ×2 super-resolution protocol (`backend/eval/evaluate.py`): each high-resolution image is downscaled ×0.5 using antialiased bicubic interpolation, upscaled back ×2 by each method, and compared with the original reference.

- **PSNR / SSIM** are computed on the Y (luminance) channel using BT.601 conversion, with a 2-pixel border cropped. They measure pixel fidelity, and higher is better.
- **LPIPS** (AlexNet) is computed on RGB images and measures perceptual distance, with lower being better.

The evaluation script automatically downloads Set14 when needed. The People dataset is supplied separately using the `--people` argument. People images are resized to a maximum longest side of 1024 pixels before evaluation to keep CPU processing manageable.

Benchmark timings below were measured on a Ryzen laptop CPU.

**Set14** (standard benchmark, 14 images)

| Method                | PSNR (dB) ↑ | SSIM ↑     | LPIPS ↓    | Time / image |
| --------------------- | ----------- | ---------- | ---------- | ------------ |
| Bicubic               | 30.56       | 0.8750     | 0.1993     | 1 ms         |
| Lanczos (old app)     | **30.87**   | **0.8818** | 0.2055     | 4 ms         |
| Real-ESRGAN (compact) | 28.99       | 0.8585     | **0.1621** | 1.41 s       |

**People** (13 real-world photos of people)

| Method                | PSNR (dB) ↑ | SSIM ↑     | LPIPS ↓    | Time / image |
| --------------------- | ----------- | ---------- | ---------- | ------------ |
| Bicubic               | 36.90       | 0.9532     | 0.1173     | 4 ms         |
| Lanczos (old app)     | **37.32**   | **0.9559** | **0.1148** | 8 ms         |
| Real-ESRGAN (compact) | 33.12       | 0.9296     | 0.1286     | 2.91 s       |
| Real-ESRGAN + GFPGAN  | 32.64       | 0.9247     | 0.1284     | 7.77 s       |

### What the numbers show

- **On Set14, Real-ESRGAN improves perceptual quality (LPIPS) by about 19% over bicubic** (0.1993 → 0.1621), while PSNR/SSIM decrease slightly. This is a typical GAN trade-off: PSNR/SSIM reward pixel-level similarity, while LPIPS measures perceptual similarity using deep-learning features.
- **On the People set, the high-resolution references are themselves compressed, already-smooth web and phone images.** Real-ESRGAN achieves a lower LPIPS score than the other methods for softer sources (4 of 13), but performs less favourably on cleaner images because its reconstructed details and denoising do not necessarily match an already-smooth reference. This is why the app only uses Real-ESRGAN on small or blurry inputs and keeps Lanczos for clear images (see Smart upscaling rules).
- **GFPGAN's effect barely shows in full-image metrics** because faces occupy only a small part of each photograph. Its main benefit is localized facial restoration, as demonstrated in the face close-up comparison above, at an additional cost of about 4.9 seconds per image.

## Performance (CPU only)

Stage timings below were measured separately on a 2-vCPU machine. The benchmark timings above were measured on a Ryzen laptop CPU, so the two timing tables represent different test environments.

| Stage                            | Typical time                     |
| -------------------------------- | -------------------------------- |
| Real-ESRGAN (input ≤ 640 px)     | 3–10 s                           |
| Real-ESRGAN (input up to 960 px) | 10–18 s                          |
| GFPGAN                           | 2.5–3.5 s per face (max 5 faces) |
| U²-Net segmentation              | about 1.2 s                      |
| Total, typical portrait          | 5–25 s                           |

Models are loaded once at startup and warmed up using dummy inputs. This avoids repeatedly loading model weights and reduces initialization overhead during actual image requests.

## Limitations

- **CPU speed.** Large blurry images (around 1000 px) take about 20 s or more. GPU inference can be substantially faster, depending on the hardware.
- **Built for real people.** U²-Net human-seg and GFPGAN are trained for human subjects and faces. Anime, cartoons and pets won't benefit and may produce inaccurate masks or restoration results.
- **GAN behaviour.** Real-ESRGAN can over-sharpen eye and lip outlines, which is mitigated by a 60/40 AI/plain blend on faces. GFPGAN can shift identity slightly, which is mitigated by a fidelity of 0.7 and keeping the original colour.
- **Single-machine setup.** Images are stored on local disk, and Flask runs its development server.

## Credits & Licenses

Real-ESRGAN (BSD-3-Clause) · GFPGAN (Apache-2.0) · U²-Net (Apache-2.0) · rembg (MIT) · YuNet / OpenCV Zoo (MIT) · spandrel (MIT). Model weights belong to their respective authors.

This project is intended for educational and demonstration purposes.
