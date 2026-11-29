import type { CuratedNewsRequest, CuratedNewsResponse, NewsListRequest, NewsListResponse } from '@ai-rss/schema'

// 默认跟随 Vite 的 base 路径，部署在子路径（如 /ai-rss-web/）时无需额外配置
const STATIC_NEWS_LIST_BASE_URL =
  import.meta.env.VITE_STATIC_NEWS_LIST_BASE_URL ?? `${import.meta.env.BASE_URL}data/news`

// 静态文件缺失（某个分类暂时没有数据）时返回空列表，避免整页显示错误
const fetchStaticJson = async <T>(url: string, fallback: T): Promise<T> => {
  const response = await fetch(url, { cache: 'no-store' })
  if (response.status === 404) return fallback
  if (!response.ok) throw new Error(`数据加载失败: ${response.status}`)
  return response.json() as Promise<T>
}

export const fetchStaticNewsList = async (params: NewsListRequest): Promise<NewsListResponse> => {
  const category = params.category ?? 'all'
  const limit = params.limit ?? 200
  const offset = params.offset ?? 0

  return fetchStaticJson<NewsListResponse>(`${STATIC_NEWS_LIST_BASE_URL}/${category}.json`, {
    total: 0,
    limit,
    offset,
    items: [],
  })
}

export const fetchStaticCuratedNews = async (params: CuratedNewsRequest): Promise<CuratedNewsResponse> => {
  const limit = params.limit ?? 20
  const offset = params.offset ?? 0

  return fetchStaticJson<CuratedNewsResponse>(
    `${STATIC_NEWS_LIST_BASE_URL}/curated-${params.period}.json`,
    {
      period: params.period,
      total: 0,
      limit,
      offset,
      items: [],
    },
  )
}
