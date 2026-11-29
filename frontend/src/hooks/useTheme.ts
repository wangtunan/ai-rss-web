import { nextTick, ref } from 'vue'

import { THEME_STORAGE_KEY, DEFAULT_THEME } from '@/constants/theme'

import type { ThemeMode } from '@/types/theme'

export const useTheme = () => {
  const theme = ref<ThemeMode>(DEFAULT_THEME)

  const applyTheme = (mode: ThemeMode) => {
    theme.value = mode
    document.documentElement.setAttribute('data-theme', mode)
    localStorage.setItem(THEME_STORAGE_KEY, mode)
  }

  const prefersReducedMotion = () =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  /**
   * 切换主题。支持 View Transitions 的浏览器用「从点击位置扩散的圆形揭示」过渡，
   * 其余情况（或用户开启了减少动效）直接切换。
   */
  const toggleTheme = (event?: MouseEvent) => {
    const next: ThemeMode = theme.value === 'dark' ? 'light' : 'dark'

    if (typeof document.startViewTransition !== 'function' || prefersReducedMotion()) {
      applyTheme(next)
      return
    }

    // 以切换按钮的点击位置为圆心，半径取到视口最远角
    const x = event?.clientX ?? window.innerWidth - 48
    const y = event?.clientY ?? 48
    const radius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y),
    )

    const transition = document.startViewTransition(async () => {
      applyTheme(next)
      await nextTick()
    })

    transition.ready
      .then(() => {
        document.documentElement.animate(
          {
            clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`],
          },
          {
            duration: 460,
            easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
            pseudoElement: '::view-transition-new(root)',
          },
        )
      })
      .catch(() => {
        // 过渡被跳过时不影响主题本身
      })
  }

  const initializeTheme = () => {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    if (saved === 'dark' || saved === 'light') {
      applyTheme(saved)
      return
    }

    applyTheme(DEFAULT_THEME)
  }

  return {
    theme,
    toggleTheme,
    initializeTheme,
  }
}
