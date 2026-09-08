# worldcup-video-bot

授权足球视频监控、比分 OCR、片段剪辑和 Telegram 审核。

Authorized football video monitoring, scoreboard OCR, highlight clipping and Telegram review.

## Category / 分类

AI & Automation

## Technology / 技术栈

Python, FFmpeg, Tesseract, yt-dlp

## Install & run / 安装运行

```sh
python3 -m pip install -r requirements.txt
# 先安装 FFmpeg 与 Tesseract，配置授权来源。
python3 worldcup_video_bot/run_worldcup_video_bot.py --once --dry-run
```

原项目的完整说明保存在 [README.original.md](README.original.md)，以其中的详细依赖、功能和操作说明为准。

## Structure / 目录

```text
README.original.md
requirements.txt
worldcup_video_bot/
```

## Status / 当前状态

本仓库是本地项目的整理快照。仅完成上传相关的静态检查和敏感信息扫描；除验证报告明确列出的项目外，未重新运行完整应用、交易、发布或外部服务流程。功能与已知限制见原项目文档。

## Roadmap

建立 OCR 回归素材；改进源故障恢复；加强人工审核体验。

## Configuration / 配置与数据

凭据、Cookie、本机状态、依赖目录、构建产物、模型权重与大型数据没有纳入发布。复制后需自行安装依赖，并通过本地环境变量或未跟踪的配置文件提供访问凭据。已排除全部 `.env*` 文件；需要的变量名见代码及原文档。

## Topics

python, ffmpeg, tesseract, yt-dlp, automation
