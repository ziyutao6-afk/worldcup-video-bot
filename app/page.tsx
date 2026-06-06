"use client";

import { FormEvent, useMemo, useState } from "react";

type SongInput = {
  theme: string;
  mood: string;
  style: string;
};

type SongOutput = {
  fullSong: string;
  beatPrompt: string;
  accompaniment: string;
  hook: string;
  verse: string;
};

type BeatResult = {
  videoId: string;
  title: string;
  channelTitle: string;
  embedUrl: string;
  watchUrl: string;
};

const defaultInput: SongInput = {
  theme: "凌晨三点还在追梦",
  mood: "孤独但坚定",
  style: "Trap / Boom Bap"
};

const rhymeBanks = [
  ["灯", "风", "梦", "声"],
  ["光", "霜", "窗", "方向"],
  ["街", "夜", "写", "不退"],
  ["心", "金", "听", "黎明"]
];

function cleanValue(value: string, fallback: string) {
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : fallback;
}

function pickRhymeBank(seed: string) {
  const score = Array.from(seed).reduce((total, char) => total + char.charCodeAt(0), 0);
  return rhymeBanks[score % rhymeBanks.length];
}

function generateSong(input: SongInput): SongOutput {
  const theme = cleanValue(input.theme, defaultInput.theme);
  const mood = cleanValue(input.mood, defaultInput.mood);
  const style = cleanValue(input.style, defaultInput.style);
  const [r1, r2, r3, r4] = pickRhymeBank(`${theme}${mood}${style}`);
  const bpm = 88 + ((theme.length + mood.length + style.length) % 12);

  const accompaniment = [
    `风格：${style}`,
    `速度：${bpm} BPM`,
    `氛围：${mood}`,
    "编曲：低频 808 打底，鼓组清晰靠前，主旋律留出人声空间，Hook 段加入更宽的和声与叠唱。",
    "结构：Intro 4 小节 / Verse 16 小节 / Hook 8 小节 / Verse 8 小节 / Hook 8 小节 / Outro 4 小节。"
  ].join("\n");

  const hook = [
    `我把${theme}唱进这座城的${r1}`,
    `${mood}也挡不住我心里的${r2}`,
    `一路走到天亮还握紧我的${r3}`,
    `让所有沉默都变成新的${r4}`
  ].join("\n");

  const verse = [
    `凌晨的路灯把影子拉长，我还在把${theme}写成方向`,
    `耳机里鼓点一下下撞，${mood}像雾却盖不住光`,
    `他们说现实太重别妄想，我偏把每个低谷踩成音响`,
    `押着韵往前闯，心跳跟着鼓组滚烫`,
    `我从人群缝隙里找出口，把旧伤揉进新的 flow`,
    `不靠运气施舍的温柔，靠每句歌词把命运扭头`,
    `当副歌升起，全场跟我同频呼吸`,
    `把昨天的沉默清零，下一拍就是黎明`
  ].join("\n");

  const beatPrompt = [
    `${style} Chinese rap song about ${theme}, ${mood} mood, ${bpm} BPM.`,
    "Full arrangement with intro, rap verse, catchy Chinese hook, second verse, repeated hook and outro.",
    "Tight drums, deep 808 bass, memorable melodic motif, polished vocal space, radio-ready mix.",
    "Make the beat support the lyrics and let the hook feel bigger than the verse."
  ].join(" ");

  const fullSong = [
    "[Suno Style Prompt]",
    beatPrompt,
    "",
    "[Accompaniment]",
    accompaniment,
    "",
    "[Intro]",
    `低声铺垫：${theme}，${mood}，鼓点慢慢进来。`,
    "",
    "[Verse 1]",
    verse,
    "",
    "[Hook]",
    hook,
    "",
    "[Verse 2]",
    `我把脚步踩进节拍，让${theme}继续发烫`,
    `哪怕${mood}压在肩上，也挡不住眼里的光`,
    "人声贴着鼓点往前推，尾音拉开一点回响",
    "最后一拍停住呼吸，再让副歌冲上云上",
    "",
    "[Hook Repeat]",
    hook,
    "",
    "[Outro]",
    `伴奏收掉鼓，只留旋律和一句：${theme}还在路上。`
  ].join("\n");

  return {
    fullSong,
    beatPrompt,
    accompaniment,
    hook,
    verse
  };
}

export default function Home() {
  const [input, setInput] = useState<SongInput>(defaultInput);
  const [output, setOutput] = useState<SongOutput>(() => generateSong(defaultInput));
  const [beats, setBeats] = useState<BeatResult[]>([]);
  const [beatStatus, setBeatStatus] = useState("");
  const [beatSearchUrl, setBeatSearchUrl] = useState("");
  const [isSearchingBeats, setIsSearchingBeats] = useState(false);

  const isReady = useMemo(
    () => input.theme.trim() || input.mood.trim() || input.style.trim(),
    [input]
  );

  function updateField(field: keyof SongInput, value: string) {
    setInput((current) => ({ ...current, [field]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOutput(generateSong(input));
    setBeats([]);
    setBeatStatus("");
    setBeatSearchUrl("");
  }

  async function searchYouTubeBeats() {
    const theme = cleanValue(input.theme, defaultInput.theme);
    const mood = cleanValue(input.mood, defaultInput.mood);
    const style = cleanValue(input.style, defaultInput.style);
    const query = `${style} ${mood} ${theme} type beat instrumental`;

    setIsSearchingBeats(true);
    setBeatStatus("正在搜索可播放的 YouTube 伴奏...");
    setBeatSearchUrl("");

    try {
      const response = await fetch(`/api/youtube-beats?q=${encodeURIComponent(query)}`);
      const data = (await response.json()) as {
        beats?: BeatResult[];
        error?: string;
        searchUrl?: string;
      };

      setBeatSearchUrl(data.searchUrl ?? "");

      if (!response.ok) {
        setBeats([]);
        setBeatStatus(data.error ?? "搜索失败，请稍后再试。");
        return;
      }

      setBeats(data.beats ?? []);
      setBeatStatus(
        data.beats?.length
          ? "已找到可嵌入播放的伴奏。"
          : "没有找到可嵌入播放的结果，可以打开 YouTube 搜索页继续找。"
      );
    } catch {
      setBeats([]);
      setBeatStatus("搜索失败，请检查网络或稍后再试。");
    } finally {
      setIsSearchingBeats(false);
    }
  }

  return (
    <main className="page">
      <section className="intro" aria-labelledby="page-title">
        <p className="eyebrow">Beat AI</p>
        <h1 id="page-title">AI 音乐生成工作台</h1>
        <p className="subtitle">
          输入主题、情绪和风格，一键生成互相连贯的伴奏设定、中文说唱 Hook 和押韵 Verse。
        </p>
      </section>

      <section className="workspace" aria-label="音乐生成器">
        <form className="panel form-panel" onSubmit={handleSubmit}>
          <label>
            <span>主题</span>
            <input
              value={input.theme}
              onChange={(event) => updateField("theme", event.target.value)}
              placeholder="例如：失眠、逆袭、城市夜晚"
            />
          </label>

          <label>
            <span>情绪</span>
            <input
              value={input.mood}
              onChange={(event) => updateField("mood", event.target.value)}
              placeholder="例如：热血、冷酷、浪漫、孤独"
            />
          </label>

          <label>
            <span>风格</span>
            <input
              value={input.style}
              onChange={(event) => updateField("style", event.target.value)}
              placeholder="例如：Trap、Boom Bap、Drill"
            />
          </label>

          <button type="submit" disabled={!isReady}>
            一起生成完整歌曲
          </button>
        </form>

        <section className="results" aria-label="生成结果">
          <section className="panel beat-search" aria-label="YouTube 伴奏搜索">
            <div className="output-heading">
              <h2>YouTube Beat 伴奏</h2>
              <span>可直接播放</span>
            </div>
            <p>
              根据当前主题、情绪和风格搜索 type beat / instrumental，找到结果后会直接嵌入播放器。
            </p>
            <button type="button" onClick={searchYouTubeBeats} disabled={isSearchingBeats}>
              {isSearchingBeats ? "正在搜索..." : "搜索 YouTube 伴奏"}
            </button>
            {beatStatus ? <p className="status-text">{beatStatus}</p> : null}
            {beatSearchUrl ? (
              <a className="search-link" href={beatSearchUrl} target="_blank" rel="noreferrer">
                打开 YouTube 搜索结果
              </a>
            ) : null}
            {beats.length > 0 ? (
              <div className="beat-grid">
                {beats.map((beat) => (
                  <article className="beat-card" key={beat.videoId}>
                    <iframe
                      src={beat.embedUrl}
                      title={beat.title}
                      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                      allowFullScreen
                    />
                    <div>
                      <h3>{beat.title}</h3>
                      <p>{beat.channelTitle}</p>
                      <a href={beat.watchUrl} target="_blank" rel="noreferrer">
                        在 YouTube 打开
                      </a>
                    </div>
                  </article>
                ))}
              </div>
            ) : null}
          </section>

          <OutputBlock
            title="完整连贯版本"
            caption="可直接复制"
            content={output.fullSong}
            featured
          />
          <OutputBlock title="Beat Prompt" caption="Suno 可用" content={output.beatPrompt} />
          <OutputBlock title="伴奏设定" caption="编曲结构" content={output.accompaniment} />
          <OutputBlock title="Hook" caption="中文说唱副歌" content={output.hook} />
          <OutputBlock title="Verse" caption="押韵说唱段落" content={output.verse} />
        </section>
      </section>
    </main>
  );
}

function OutputBlock({
  title,
  caption,
  content,
  featured = false
}: {
  title: string;
  caption: string;
  content: string;
  featured?: boolean;
}) {
  return (
    <article className={`panel output-block${featured ? " featured-output" : ""}`}>
      <div className="output-heading">
        <h2>{title}</h2>
        <span>{caption}</span>
      </div>
      <pre>{content}</pre>
    </article>
  );
}
