# Models

Models are downloaded by setup, checked against a recorded SHA-256 value and stored in `workspace\models`. They are not part of this repository.

| Component | For | Size | Profile | Licence |
| --- | --- | --- | --- | --- |
| Kokoro 82M and voices | narration | 354 MB | Minimal | Apache-2.0 |
| Whisper base.en | word timing, English | 148 MB | Minimal | MIT |
| Whisper base | word timing, other languages | 148 MB | Standard | MIT |
| Piper voice Thorsten | German narration | 63 MB | Standard | CC0 |
| Stable Diffusion XL base 1.0 | images | 6.9 GB | Full | CreativeML Open RAIL++-M, with use restrictions |
| BiRefNet | background removal | 444 MB | Full | MIT |
| Real-ESRGAN x4plus | upscaling | 67 MB | Full | BSD-3-Clause |

```
studio models                        list
studio models install <id>
studio models verify                 compare every file with its checksum
studio models remove <id>
```

**Voices.** Kokoro speaks English (US and UK), Spanish, French, Hindi, Italian, Japanese, Portuguese and Chinese; German uses Piper. English is the best tested. For other languages use the Standard profile, because captions then need the multilingual Whisper model.

**Your own voices.** Put a Piper voice (`.onnx` and `.onnx.json`) into `workspace\models\piper` and name it: `studio voice <project> --lang ar --engine piper --voice <file name without .onnx>`. No Arabic voice is included, because the licence of the usual one is not stated. Captions from right to left are built in. Check the licence of a voice before you publish with it.

**Your own image models.** Put a `.safetensors` file into `workspace\models\image\checkpoints` and name it in your request. Only use models from sources you trust, and read the licence first.

**Checksums.** Kokoro and Rhubarb publish no SHA-256 values, so for those the values were recorded from the official download. They detect a damaged or changed file, but are not a publisher's signature.
