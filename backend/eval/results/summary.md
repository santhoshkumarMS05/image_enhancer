
**Set14** (14 images, x2)

| Method | PSNR (dB) ↑ | SSIM ↑ | LPIPS ↓ | Time / image (CPU) |
|---|---|---|---|---|
| Bicubic | 30.56 | 0.8750 | 0.1993 | 1 ms |
| Lanczos | 30.87 | 0.8818 | 0.2055 | 4 ms |
| Real-ESRGAN | 28.99 | 0.8585 | 0.1621 | 1.41 s |

**People** (13 images, x2)

| Method | PSNR (dB) ↑ | SSIM ↑ | LPIPS ↓ | Time / image (CPU) |
|---|---|---|---|---|
| Bicubic | 36.90 | 0.9532 | 0.1173 | 4 ms |
| Lanczos | 37.32 | 0.9559 | 0.1148 | 8 ms |
| Real-ESRGAN | 33.12 | 0.9296 | 0.1286 | 2.91 s |
| Real-ESRGAN + GFPGAN | 32.64 | 0.9247 | 0.1284 | 7.77 s |
