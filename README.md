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
