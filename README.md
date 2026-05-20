# Social Content Generator (SCG)

Automated **scrape → screenshot → TTS → video** pipeline for social media platforms.
Each platform pipeline follows 5 steps: scrape post, capture screenshots, synthesize TTS, assemble vertical video, and save results.

| Platform | Module | Language | TTS |
|----------|--------|-----------|-----|
| Twitter/X | `platforms.twitter` | English | [Pocket-TTS](https://github.com/kyutai-labs/pocket-tts) |
| Tumblr | `platforms.tumblr` | English | [Pocket-TTS](https://github.com/kyutai-labs/pocket-tts) |
| Threads | `platforms.threads` | Vietnamese | Edge-TTS / VieNeu / [OmniVoice](https://github.com/k2-fsa/OmniVoice) |
| Noron.vn | `platforms.noron` | Vietnamese | Edge-TTS / VieNeu / [OmniVoice](https://github.com/k2-fsa/OmniVoice) |

---

## Installation

```bash
# Tạo virtual environment
uv venv

# Kích hoạt môi trường
source .venv/bin/activate

# Cài đặt dependencies
uv pip install -r requirements.txt

# Cài đặt Playwright Chromium
playwright install chromium

# Cài đặt FFmpeg (Linux)
sudo apt install ffmpeg -y
```

---

## Usage

### Twitter/X

```bash
# Login once (save cookies)
python -m platforms.twitter login

# Scrape + screenshot + TTS + video
python -m platforms.twitter scrape "https://x.com/user/status/ID" -v

# Custom settings
python -m platforms.twitter scrape "URL" -l 200 --voice marius --headless
```

**Main Flags:**

| Flag | Description | Default |
|------|-------------|---------|
| `-l / --min-likes` | Filter replies by like count | `settings.json` |
| `--min-sub-likes` | Filter sub-replies | `settings.json` |
| `-s / --screenshot` | Capture screenshots | `settings.json` |
| `-t / --tts` | Generate audio *(implies -s)* | `settings.json` |
| `-v / --video` | Create video *(implies -t -s)* | `settings.json` |
| `--voice` | Voice: `alba`, `marius`, `fantine` ... or `.wav` path | `alba` |
| `--headless` | Run browser in headless mode | off |

---

> **Note:** All platforms support the common flags `-l / --min-likes` (or platform-specific variant), `--min-sub-likes`, `-s / --screenshot`, `-t / --tts`, `-v / --video`, `--voice`, `--headless`, `--verbose`, and `--crop-debug`. Only platform-specific extras are listed below.

---

### Threads

```bash
python -m platforms.threads login
python -m platforms.threads scrape "https://www.threads.com/@user/post/ID" -v
```

**Additional Flags:**

| Flag | Description |
|------|-------------|
| `--provider` | TTS: `edge-tts`, `vieneu`, or `omnivoice` |
| `--voice` | Voice override (edge-tts / vieneu preset) |
| `--ref-audio` | OmniVoice reference audio for voice cloning |
| `--ref-text` | OmniVoice reference text (optional) |
| `--min-sub-likes` | Filter sub-replies by like count |

**OmniVoice example:**
```bash
python -m platforms.threads scrape "URL" -v --provider omnivoice
python -m platforms.threads scrape "URL" -v --provider omnivoice --ref-audio assets/voices/custom.mp3
```

---

### Tumblr

```bash
python -m platforms.tumblr login
python -m platforms.tumblr scrape "https://user.tumblr.com/post/ID" -v
```

**Additional Flags:**

| Flag | Description |
|------|-------------|
| `-l / --min-likes` | Filter notes by interaction count |
| `--min-sub-likes` | Filter sub-replies by note count |
| `--voice` | Voice override |

---

### Noron.vn

```bash
python -m platforms.noron login    # optional
python -m platforms.noron scrape "https://noron.vn/posts/SLUG" -v

# Custom settings
python -m platforms.noron scrape "URL" -l 5 --provider edge-tts --headless

# OmniVoice voice cloning
python -m platforms.noron scrape "URL" -v --provider omnivoice
python -m platforms.noron scrape "URL" -v --provider omnivoice --ref-audio assets/voices/custom.mp3
```

**Additional Flags:**

| Flag | Description |
|------|-------------|
| `-l / --min-upvotes` | Filter answers by upvotes |
| `--min-sub-likes` | Filter sub-replies by like count |
| `--provider` | TTS: `edge-tts`, `vieneu`, or `omnivoice` |
| `--voice` | Voice override (edge-tts / vieneu preset) |
| `--ref-audio` | OmniVoice reference audio for voice cloning |
| `--ref-text` | OmniVoice reference text (optional) |

---

## Directory Structure

```
social-content-generator/
├── platforms/
│   ├── noron/           __main__.py · scraper.py · pipeline.py · config/
│   ├── threads/         __main__.py · scraper.py · pipeline.py · config/
│   ├── tumblr/          __main__.py · scraper.py · pipeline.py · config/
│   └── twitter/         __main__.py · scraper.py · pipeline.py · config/
│
├── utils/
│   ├── video.py               # FFmpeg engine (lineage-stack layout, shared)
│   ├── manifest.py            # image ↔ text ↔ audio map
│   ├── storage.py             # artifact dir & JSON I/O
│   ├── pipeline_runner.py     # shared 5-step pipeline orchestrator
│   ├── config_loader.py       # settings.json loader (shared)
│   ├── screenshot_base.py     # shared Playwright helpers
│   ├── vi/  tts.py · text_processor.py   # Vietnamese TTS & text normalization
│   ├── en/  tts.py · text_processor.py   # English TTS & text normalization
│   ├── noron/    screenshot.py            # DOM element-level capture
│   ├── threads/  screenshot.py · image.py
│   ├── tumblr/   screenshot.py · image.py
│   └── twitter/  screenshot.py · image.py
│
├── credentials/
│   ├── twitter_cookies.json
│   ├── threads_cookies.json
│   ├── tumblr_cookies.json
│   └── noron_cookies.json
│
├── scripts/                   # utility scripts
├── assets/backgrounds/        # background videos (categorized by name)
└── artifacts/                 # scrape results, local only
```

---

## Output per Post

```
artifacts/<platform>/<account>_<post_id>/
  data.json        ← raw scrape data
  manifest.json    ← image ↔ text ↔ audio mapping
  00_main.png / .wav
  01_<reply>.png / .wav
  final_video.mp4
```

---

## Configuration

Each platform has a `platforms/<name>/config/settings.json` file. Common parameters:

```json
{
  "output": { "artifacts_dir": "artifacts/twitter" },
  "filter": { "min_likes": 100, "min_sub_likes": 0 },
  "screenshot": { "enabled": true, "crop_images": true },
  "tts": {
    "enabled": true,
    "active_provider": "vieneu",
    "vieneu": {
      "voice": "Tuyen",
      "backbone_repo": "pnnbao-ump/VieNeu-TTS-v2",
      "gguf_filename": "VieNeu-TTS-v2-Q4-K-M.gguf",
      "codec_repo": "neuphonic/neucodec-onnx-decoder-int8",
      "temperature": 0.7,
      "top_k": 50,
      "speed": 1.2
    },
    "omnivoice": {
      "model": "k2-fsa/OmniVoice",
      "device": "cuda",
      "dtype": "float16",
      "ref_audio": "assets/voices/ngoc-huyen.mp3",
      "ref_text": null,
      "num_step": 32,
      "speed": 1.0
    }
  },
  "video": { "enabled": true, "background_video": "assets/backgrounds/minecraft" }
}
```

---

## Utilities

```bash
# Download & split background videos from YouTube
python -m scripts.download_bg "https://youtube.com/shorts/..." \
       --name minecraft --splits 3 --quality 720p
```
