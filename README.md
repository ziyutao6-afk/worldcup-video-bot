# Beat AI

一个简洁的 AI 音乐生成网站原型，可以输入主题、情绪和风格，生成：

- 完整连贯歌曲方案
- Suno 可用的 Beat Prompt
- 伴奏设定与编曲结构
- YouTube Beat 伴奏搜索与嵌入播放
- 中文说唱 Hook
- 押韵说唱 Verse

## 本地运行

```bash
npm install
npm run dev
```

打开 `http://localhost:3000`。

## 部署到 Vercel

把这个项目推送到 GitHub 后，在 Vercel 导入仓库即可。默认构建命令为：

```bash
npm run build
```

当前版本不依赖后端接口或环境变量，可以直接部署。

## YouTube 伴奏搜索

如果要在页面里直接搜索并播放 YouTube beat，需要配置 YouTube Data API Key：

```bash
YOUTUBE_API_KEY=你的 YouTube Data API Key
```

本地开发时把它放进 `.env.local`，部署到 Vercel 时添加到 Project Settings 的 Environment Variables。

如果没有配置 Key，页面会显示提示，并提供一个 YouTube 搜索结果链接。

## World Cup Video Bot

新增的 `worldcup_video_bot/` 是一个本地免费的公开视频审核模块：监控频道、播放列表和 RSS，发现世界杯相关公开视频后，用 `yt-dlp` 下载、用 OCR/镜头切换/音量峰值识别精彩时刻，用 FFmpeg 剪辑短视频，并发送到 Telegram 审核群。默认 `dry_run: true`，不会自动发布到 X。

### 版权提醒

只能处理公开、授权、你有权使用的视频。不要下载、搬运、剪辑或发布未经授权的世界杯官方转播画面、付费平台视频、盗录视频或任何你没有使用权的内容。发布前请再次确认来源授权和平台规则。

### Mac 安装

```bash
brew install ffmpeg tesseract
```

### Python 安装

```bash
pip install -r requirements.txt
```

如果本机没有 `python` 命令，可以把下面所有 `python ...` 命令替换为 `python3 ...`。

### 配置 sources.yaml

编辑 `worldcup_video_bot/sources.yaml`：

```yaml
youtube_channels:
  - name: FIFA
    url: "https://www.youtube.com/@fifa/videos"

playlists:
  - name: worldcup_highlights
    url: "可填YouTube播放列表"

instagram_accounts:
  - name: FIFA World Cup Instagram
    url: "https://www.instagram.com/fifaworldcup/"
  - name: ESPN FC Instagram
    url: "https://www.instagram.com/espnfc/"

rss_feeds:
  - name: football_news
    url: "可填RSS地址"

keywords:
  - World Cup
  - FIFA World Cup
  - football
  - soccer
  - goal
  - highlights
```

### 配置 Telegram

复制模板：

```bash
cp .env.example .env
```

然后编辑 `.env`：

```bash
TELEGRAM_BOT_TOKEN=xxx
TELEGRAM_CHAT_ID=xxx
```

如果没有配置 Telegram 环境变量，脚本不会报错，会在终端打印审核内容。

### 运行一次

```bash
python worldcup_video_bot/run_worldcup_video_bot.py --once
```

### 每 30 分钟自动检查

```bash
python worldcup_video_bot/run_worldcup_video_bot.py --interval 1800
```

### Cookie 使用

```bash
python worldcup_video_bot/run_worldcup_video_bot.py --once --cookies cookies.txt
```

Instagram 公开账号经常需要浏览器 cookies 才能稳定读取公开视频；如果账号页扫描失败，请导出 `cookies.txt` 后加 `--cookies cookies.txt` 重试，或把具体 Reel/Post 链接放入可监控源中。YouTube 有时也会只返回低清格式。脚本会尽量下载最高质量源，但如果平台只暴露 360p，最终剪辑也会受源清晰度限制。只使用公开、授权、你有权使用的视频。

### 单独下载视频

```bash
python worldcup_video_bot/download_video.py "视频链接"
```

### 直播比分检测

这个模式只使用用户提供的直播链接，不自动搜索视频源。请只用于你有权录制、剪辑和审核的直播源；不要录制或搬运未经授权的官方转播、付费平台或盗链画面。

系统依赖：

```bash
brew install ffmpeg tesseract
```

Python 依赖：

```bash
python3 -m pip install -r requirements.txt
```

测试直播源是否能解析：

```bash
yt-dlp -g "https://live.yes2049.com/channels/cctv5/?ref=BY42772"
```

如果本机找不到 `yt-dlp` 命令，可以用：

```bash
python3 -m yt_dlp -g "https://live.yes2049.com/channels/cctv5/?ref=BY42772"
```

如果直播页面有 Cloudflare/网页登录验证，可以导出浏览器 Cookie：

1. Chrome 安装扩展：`Get cookies.txt LOCALLY`
2. 在直播页面登录或通过验证
3. 用扩展导出 `cookies.txt`
4. 放到：

```text
/Users/Admin/Documents/beat ai/cookies.txt
```

带 Cookie 启动：

```bash
python3 worldcup_video_bot/run_live_score_bot.py \
  --url "https://live.yes2049.com/channels/cctv5/?ref=BY42772" \
  --cookies cookies.txt
```

调试 Cookie/Cloudflare 是否通过：

```bash
python3 worldcup_video_bot/run_live_score_bot.py \
  --url "https://live.yes2049.com/channels/cctv5/?ref=BY42772" \
  --cookies cookies.txt \
  --debug
```

调试日志会显示 `Cookie loaded`、`yt-dlp started`、`Cloudflare bypass success`、`Recording started`；如果失败，会显示 `Cookie invalid` 或 `Cloudflare still blocked`。

启动直播比分检测：

```bash
python worldcup_video_bot/run_live_score_bot.py --url "https://live.yes2049.com/channels/cctv5/?ref=BY42772"
```

如果比分牌区域识别不准，可以调整裁剪区域：

```bash
python worldcup_video_bot/run_live_score_bot.py --url "直播链接" --crop "0,0,500,120"
```

参数说明：

- `--url`：用户提供的直播链接
- `--crop "x,y,w,h"`：比分牌裁剪区域，左上角坐标加宽高
- `--buffer-minutes 10`：保留最近 10 分钟直播切片
- `--before 30 --after 30`：比分变化前后各截取 30 秒
- `--dry-run`：强制只打印审核内容，不发送 Telegram

如果 OCR 识别失败：

- 先确认直播缓存目录 `worldcup_video_bot/live_buffer/` 是否持续生成 `segment_*.ts`
- 用播放器打开最新切片，确认直播源能正常读取
- 调整 `--crop`，让裁剪区域只包含比分牌，减少台标和字幕干扰
- 确认系统已安装 `tesseract`，并且比分牌数字清晰
- 降低或提高 `highlight.min_score_confidence` 做排查
- 如果直播源无法解析，脚本会让 FFmpeg 直接尝试原始 URL，并在 `worldcup_video_bot/logs/live_score_bot.log` 写清楚错误

### 目录说明

- `worldcup_video_bot/config.yaml`：运行参数，默认 `dry_run: true`
- `worldcup_video_bot/sources.yaml`：频道、播放列表、RSS 和关键词
- `worldcup_video_bot/state/seen_urls.json`：去重状态
- `worldcup_video_bot/videos/`：下载视频
- `worldcup_video_bot/live_buffer/`：直播滚动缓存切片
- `worldcup_video_bot/outputs/clips/`：单个短片段
- `worldcup_video_bot/outputs/highlights/`：合并后的审核视频
- `worldcup_video_bot/logs/run.log`：运行日志
