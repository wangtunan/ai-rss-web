import { computed, ref } from 'vue'

import { CATEGORY_META, FALLBACK_ICON, SORT_CATEGORY_KEYS } from '@/constants/news'
import type { NavType } from '@/types/nav'

export type CategoryCardConfig = {
  key: string
  label: string
  subtitle: string
  icon: string
  belongTo: NavType[]
}

// 全局共享：顶栏与各页面读的是同一个更新时间，避免各自持有独立 ref
const lastUpdated = ref('--')

export const useNewsBoard = () => {
  const categories = computed<CategoryCardConfig[]>(() =>
    SORT_CATEGORY_KEYS.map((key) => {
      const meta = CATEGORY_META[key] ?? {
        label: key.replaceAll('_', ' '),
        subtitle: 'News Feed',
        icon: FALLBACK_ICON,
      }
      return {
        key,
        label: meta.label,
        subtitle: meta.subtitle,
        icon: meta.icon,
        belongTo: meta.belong_to ?? [],
      }
    }),
  )

  const lastUpdatedLabel = computed(() => lastUpdated.value)

  /** 用已加载数据里最新一条的发布时间作为「更新时间」 */
  const markUpdatedFromItems = (items: { published_time?: string }[]) => {
    for (const item of items) {
      const published = (item.published_time ?? '').trim()
      if (published && published > lastUpdated.value) {
        lastUpdated.value = published
      }
    }
  }

  return {
    categories,
    lastUpdatedLabel,
    markUpdatedFromItems,
  }
}
