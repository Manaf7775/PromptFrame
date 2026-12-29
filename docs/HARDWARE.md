# Hardware

| | Minimal | Standard | Full (experimental) |
| --- | --- | --- | --- |
| Memory | 8 GB, better 16 GB | 16 GB | 16 GB, better 32 GB |
| Free disk | 3 GB | 6 GB | 25 GB |
| Graphics card | not needed | helps; Blender also works without | about 8 GB of video memory or more |
| Download | about 1 GB | about 1.9 GB | about 11 GB |

These are planning values, not measured limits. Only one computer was used for testing; see [Compatibility](COMPATIBILITY.md).

## Graphics cards
- **None:** Minimal works fully. Blender renders with the processor in Cycles mode, which is slow. Image generation on the processor is possible in principle but too slow to be useful.
- **AMD:** Blender uses HIP. ComfyUI uses the AMD (ROCm) build, which supports recent Radeon cards only.
- **NVIDIA:** Blender uses OptiX or CUDA, ComfyUI the NVIDIA build.
- **Intel Arc:** Blender uses oneAPI, ComfyUI the Intel build.

`studio setup` picks the build and `studio doctor` shows what it found.

## Measured times
One computer (8-core AMD Ryzen 7 9800X3D, 32 GB, Radeon RX 9070 XT). Yours will differ.

| Task | Time |
| --- | --- |
| Minimal setup at 2 to 3 MB/s | 6 min |
| `demo stickman` (21 s film) | 1 min 45 s |
| `demo explainer` (27 s film) | 1 min 40 s |
| `demo motion-graphics` (17 s film) | 1 min 14 s |
| `demo podcast` (31 s film, 3D characters) | 6 min 20 s, of which Blender 4 min |
