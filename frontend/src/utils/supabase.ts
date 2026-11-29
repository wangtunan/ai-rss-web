import { createClient } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL ?? ''
const supabaseKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? ''

let client: ReturnType<typeof createClient> | null = null

// Supabase 项目域名，用于错误提示
export const supabaseHost = (() => {
  try {
    return new URL(supabaseUrl).host
  } catch {
    return supabaseUrl || '(未配置 VITE_SUPABASE_URL)'
  }
})()

/**
 * 延迟创建客户端。
 * 静态部署（VITE_DATA_MODE=static）不会提供 Supabase 变量，
 * 这里不能在模块加载阶段就创建客户端，否则整个应用会启动失败。
 */
export const getSupabaseClient = () => {
  if (!supabaseUrl || !supabaseKey) {
    throw new Error(
      'Supabase 配置缺失：请在 frontend/.env.local 中设置 VITE_SUPABASE_URL 与 VITE_SUPABASE_PUBLISHABLE_KEY',
    )
  }

  client ??= createClient(supabaseUrl, supabaseKey)
  return client
}
