import { NextRequest, NextResponse } from "next/server";

type YouTubeSearchItem = {
  id?: {
    videoId?: string;
  };
  snippet?: {
    title?: string;
    channelTitle?: string;
  };
};

const YOUTUBE_SEARCH_URL = "https://www.googleapis.com/youtube/v3/search";

export async function GET(request: NextRequest) {
  const apiKey = process.env.YOUTUBE_API_KEY;
  const query = request.nextUrl.searchParams.get("q")?.trim();

  if (!query) {
    return NextResponse.json({ error: "缺少搜索关键词。" }, { status: 400 });
  }

  const searchUrl = `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}`;

  if (!apiKey) {
    return NextResponse.json(
      {
        error: "缺少 YOUTUBE_API_KEY，暂时不能直接搜索并嵌入伴奏。",
        searchUrl
      },
      { status: 503 }
    );
  }

  const params = new URLSearchParams({
    part: "snippet",
    q: query,
    key: apiKey,
    maxResults: "4",
    type: "video",
    videoEmbeddable: "true",
    safeSearch: "moderate"
  });

  const response = await fetch(`${YOUTUBE_SEARCH_URL}?${params.toString()}`, {
    next: { revalidate: 300 }
  });

  if (!response.ok) {
    return NextResponse.json(
      {
        error: "YouTube 搜索失败，请检查 API Key 或配额。",
        searchUrl
      },
      { status: response.status }
    );
  }

  const data = (await response.json()) as { items?: YouTubeSearchItem[] };
  const beats = (data.items ?? [])
    .filter((item) => item.id?.videoId)
    .map((item) => ({
      videoId: item.id?.videoId,
      title: item.snippet?.title ?? "Untitled beat",
      channelTitle: item.snippet?.channelTitle ?? "YouTube",
      embedUrl: `https://www.youtube.com/embed/${item.id?.videoId}`,
      watchUrl: `https://www.youtube.com/watch?v=${item.id?.videoId}`
    }));

  return NextResponse.json({ beats, searchUrl });
}
