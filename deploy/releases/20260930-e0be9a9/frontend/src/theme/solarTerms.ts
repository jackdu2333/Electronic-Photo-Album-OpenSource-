/**
 * 东方岁时与二十四节气计算工具
 * 用于 Style-7 (日式禅意) 及其他东方传统美学主题
 */

const CHINESE_DIGITS = ['〇', '一', '二', '三', '四', '五', '六', '七', '八', '九']
const CHINESE_MONTHS = ['正', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二']
const WEEK_DAYS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']

// 传统二十四节气及其代表物候（各取经典候应）
const SOLAR_TERMS: Array<{ month: number; day: number; name: string; phenology: string }> = [
  { month: 1, day: 5, name: '小寒', phenology: '雁北向' },
  { month: 1, day: 20, name: '大寒', phenology: '征鸟厉疾' },
  { month: 2, day: 4, name: '立春', phenology: '东风解冻' },
  { month: 2, day: 19, name: '雨水', phenology: '獭祭鱼' },
  { month: 3, day: 5, name: '惊蛰', phenology: '桃始华' },
  { month: 3, day: 20, name: '春分', phenology: '玄鸟至' },
  { month: 4, day: 4, name: '清明', phenology: '桐始华' },
  { month: 4, day: 19, name: '谷雨', phenology: '萍始生' },
  { month: 5, day: 5, name: '立夏', phenology: '蝼蝈鸣' },
  { month: 5, day: 20, name: '小满', phenology: '苦菜秀' },
  { month: 6, day: 5, name: '芒种', phenology: '螳螂生' },
  { month: 6, day: 21, name: '夏至', phenology: '鹿角解' },
  { month: 7, day: 7, name: '小暑', phenology: '温风至' },
  { month: 7, day: 22, name: '大暑', phenology: '腐草为萤' },
  { month: 8, day: 7, name: '立秋', phenology: '凉风至' },
  { month: 8, day: 22, name: '处暑', phenology: '鹰乃祭鸟' },
  { month: 9, day: 7, name: '白露', phenology: '鸿雁来' },
  { month: 9, day: 22, name: '秋分', phenology: '候鸟南飞' },
  { month: 10, day: 8, name: '寒露', phenology: '菊有黄华' },
  { month: 10, day: 23, name: '霜降', phenology: '草木黄落' },
  { month: 11, day: 7, name: '立冬', phenology: '水始冰' },
  { month: 11, day: 22, name: '小雪', phenology: '地始冻' },
  { month: 12, day: 7, name: '大雪', phenology: '鹖鴠不鸣' },
  { month: 12, day: 21, name: '冬至', phenology: '蚯蚓结' },
]

export interface SolarDateInfo {
  solarTerm: string      // 如 "秋分"
  phenology: string      // 如 "候鸟南飞"
  termBadge: string      // 如 "秋分 · 候鸟南飞"
  traditionalDate: string // 如 "二〇二六年九月廿九 · 星期二"
  gregorianMeta: string  // 如 "2026.09.29"
}

function toChineseYear(year: number): string {
  return String(year)
    .split('')
    .map(c => CHINESE_DIGITS[Number(c)] ?? c)
    .join('') + '年'
}

function toChineseDay(day: number): string {
  if (day <= 10) return '初' + (day === 10 ? '十' : CHINESE_DIGITS[day])
  if (day < 20) return '十' + (day === 10 ? '' : CHINESE_DIGITS[day % 10])
  if (day === 20) return '二十'
  if (day < 30) return '廿' + CHINESE_DIGITS[day % 10]
  if (day === 30) return '三十'
  return '三十一'
}

export function getSolarDateInfo(now: Date): SolarDateInfo {
  const m = now.getMonth() + 1
  const d = now.getDate()
  const y = now.getFullYear()
  const w = WEEK_DAYS[now.getDay()]

  // 寻找当前最契合的节气（往前找最近生效的一个）
  let matched = SOLAR_TERMS[SOLAR_TERMS.length - 1] // 默认上一年冬至
  for (let i = 0; i < SOLAR_TERMS.length; i++) {
    const t = SOLAR_TERMS[i]
    if (m > t.month || (m === t.month && d >= t.day)) {
      matched = t
    }
  }

  const yearZh = toChineseYear(y)
  const monthZh = CHINESE_MONTHS[now.getMonth()] + '月'
  const dayZh = toChineseDay(d)

  const padM = String(m).padStart(2, '0')
  const padD = String(d).padStart(2, '0')

  return {
    solarTerm: matched.name,
    phenology: matched.phenology,
    termBadge: `${matched.name} · ${matched.phenology}`,
    traditionalDate: `${yearZh}${monthZh}${dayZh} · ${w}`,
    gregorianMeta: `${y}.${padM}.${padD}`,
  }
}
