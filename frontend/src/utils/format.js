/** 全站数字/金额格式化工具（统一口径，消灭各页重复定义）。 */

/** 千分位数字，null/undefined → '—' */
export function fmtN(v) {
  return v == null ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

/** 亿级金额（成交额等）：>=1亿 显示 X.X亿，否则千分位 */
export function fmtYi(v) {
  if (v == null) return '—'
  const n = Number(v)
  if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

/** 费率显示：0.00025 → 万2.5 */
export function fmtRate(r) {
  if (r == null) return '—'
  return '万' + Math.round(r * 10000 * 10) / 10
}

/** 成交量缩写：亿/万手 */
export function fmtVol(v) {
  if (v == null) return '—'
  const n = Number(v)
  if (n >= 1e8) return (n / 1e8).toFixed(2) + '亿'
  if (n >= 1e4) return (n / 1e4).toFixed(1) + '万'
  return String(n)
}
