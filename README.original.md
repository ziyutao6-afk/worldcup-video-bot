# World Cup Video Bot

Local, free video-review tooling for authorized football video and live-stream sources.

It can monitor configured public video sources, download authorized videos, detect likely highlights, monitor a user-provided live stream for scoreboard changes, keep a rolling local live buffer, cut review clips with FFmpeg, and send clips to Telegram review.

It does not publish to X automatically. Telegram review is the only notification path.

## Copyright Notice

Only use this project with public, authorized videos or live streams that you have the right to download, record, clip, review, and publish. Do not download, move, edit, or publish unauthorized World Cup official broadcast footage, paid-platform streams, pirated streams, or any content you do not have rights to use.

## Install

```bash
brew install ffmpeg tesseract
python3 -m pip install -r requirements.txt
```

Copy the environment template:

```bash
cp .env.example .env
```

Set Telegram credentials in `.env`:

```bash
TELEGRAM_BOT_TOKEN=xxx
TELEGRAM_CHAT_ID=xxx
```

## Public Video Mode

Edit `worldcup_video_bot/sources.yaml`, then run:

```bash
python3 worldcup_video_bot/run_worldcup_video_bot.py --once --dry-run
```

Use cookies when a platform requires browser authentication:

```bash
python3 worldcup_video_bot/run_worldcup_video_bot.py --once --cookies cookies.txt
```

## Live Score Mode

This mode uses a user-provided live URL. It does not auto-search streams.

Debug stream access:

```bash
python3 worldcup_video_bot/run_live_score_bot.py \
  --url "https://example.com/live" \
  --cookies cookies.txt \
  --debug
```

Start live score monitoring:

```bash
python3 worldcup_video_bot/run_live_score_bot.py \
  --url "https://example.com/live"
```

Adjust scoreboard crop:

```bash
python3 worldcup_video_bot/run_live_score_bot.py \
  --url "https://example.com/live" \
  --crop "0,0,500,120"
```

When a score change is detected twice in a row, the bot waits for the post-event buffer, cuts the configured before/after window, and sends it to Telegram review.

## Browser Cookies

For Cloudflare or login-gated pages:

1. Install the Chrome extension `Get cookies.txt LOCALLY`
2. Open the live page in the browser and pass any verification
3. Export `cookies.txt`
4. Put it in the project root
5. Run with `--cookies cookies.txt`

If `--cookies` is not provided, the live recorder tries browser cookies in this order: Chrome, Edge, Firefox, then no cookies.

Debug output includes `Cookie loaded`, `yt-dlp started`, `Cloudflare bypass success`, `Recording started`, `Cookie invalid`, and `Cloudflare still blocked`.

## Key Files

- `worldcup_video_bot/config.yaml`: default settings, `dry_run: true`
- `worldcup_video_bot/sources.yaml`: public video sources and keywords
- `worldcup_video_bot/run_worldcup_video_bot.py`: public-video pipeline
- `worldcup_video_bot/run_live_score_bot.py`: live-score pipeline
- `worldcup_video_bot/live_stream_recorder.py`: live stream resolution and rolling buffer
- `worldcup_video_bot/score_ocr_detector.py`: scoreboard OCR
- `worldcup_video_bot/live_clip_maker.py`: live goal clip creation
- `worldcup_video_bot/telegram_notify.py`: Telegram review messages

## OCR Troubleshooting

- Confirm `worldcup_video_bot/live_buffer/` is receiving `segment_*.ts`
- Open a recent segment and confirm the stream is readable
- Adjust `--crop` to include only the scoreboard
- Ensure `tesseract` is installed
- Tune `highlight.min_score_confidence` in `config.yaml`

## Safety Defaults

- `dry_run: true`
- no X publishing
- Telegram review only
- local processing only
- no paid APIs
