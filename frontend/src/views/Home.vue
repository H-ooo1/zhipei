<template>
  <div class="home">
    <!-- Hero：左文案 + 右产品示意 -->
    <section class="hero">
      <div class="hero-left">
        <p class="eyebrow"><i class="dot"></i>适投 · 投资者风险适配与模拟交易系统</p>
        <h1>先适配<span class="h1-sep">，</span><br/>再投资</h1>
        <p class="sub">
          风险测评定位你的承受能力，规则引擎逐笔判定，
          超配拦截、AI 解释、全程留痕——在模拟盘里学会敬畏风险。
        </p>
        <div class="cta">
          <RouterLink class="btn primary" to="/assessment">开始风险测评</RouterLink>
          <RouterLink class="btn ghost" to="/trade">进入模拟交易</RouterLink>
        </div>
        <div class="hero-stats">
          <div><b>{{ curatedCount }}</b><span>精选标的</span></div>
          <div><b>5590</b><span>全A股可交易</span></div>
          <div><b>C1–C10</b><span>等级细分</span></div>
          <div><b>52 条</b><span>自动化测试</span></div>
        </div>
      </div>

      <!-- 右侧：适配检查结果示意卡（产品核心可视化） -->
      <div class="hero-right">
        <div class="mock">
          <div class="mock-title">模拟 · 适配性检查</div>
          <div class="mock-row">
            <span>您的等级</span><b class="c-tag">{{ mockLevel }}</b>
          </div>
          <div class="mock-row">
            <span>目标产品</span><b>{{ mockProduct?.name || '示例产品' }} <em class="r5">R{{ mockProduct?.risk_level || 5 }}</em></b>
          </div>
          <div class="mock-verdict block">
            <p class="v-line">⛔ 拦截 <span class="rule">R-OVER-02</span></p>
            <p class="v-reason">超出承受能力两级，已转人工复核；AI 已生成本笔交易的个性化说明。</p>
          </div>
          <div class="mock-verdict warn">
            <p class="v-line">⚠️ 超一级 <span class="rule">R-OVER-01</span></p>
            <p class="v-reason">提示后可继续参与，该笔操作将记录留痕。</p>
          </div>
          <div class="mock-verdict allow">
            <p class="v-line">✅ 适配放行 <span class="rule">R-MATCH-01</span></p>
            <p class="v-reason">佣金实时计入成本，持仓页可见费用侵蚀。</p>
          </div>
          <p class="mock-foot">真实演示：进入「模拟交易」即可体验</p>
        </div>
      </div>
    </section>
    <!-- AI 市场速评（懒加载：主数据渲染后 1.2s 再拉，失败静默） -->
    <div v-if="aiComment" class="card ai-speed-card">
      <p class="ai-speed-title">🤖 AI 市场速评 <span class="ai-speed-src">{{ aiComment.date }}</span></p>
      <p class="ai-speed-body">{{ aiComment.comment }}</p>
      <p class="ai-speed-note">来源：{{ aiComment.source === 'ai' ? 'AI 生成 · 仅供参考' : '离线模板' }}</p>
    </div>


    <!-- 市场概览 -->
    <MarketOverview />

    <!-- 风险适配中心（登录后显示） -->
    <section v-if="token" class="adapt-center">
      <div class="ac-left">
        <p class="ac-title">🛡️ 我的适配中心</p>
        <p class="ac-sub">
          <template v-if="adapt.user_level">当前等级 <b>C{{ adapt.user_level }}</b>
            <span v-if="adapt.assessed_at" class="muted">（{{ adapt.assessed_at }} 测评）</span></template>
          <template v-else>尚未完成风险测评——完成测评后交易将按等级判定</template>
        </p>
      </div>
      <div class="ac-stats">
        <div><b>{{ adapt.today_checks }}</b><span>今日检查</span></div>
        <div class="allow"><b>{{ adapt.allow }}</b><span>适配放行</span></div>
        <div class="warn"><b>{{ adapt.warn }}</b><span>警示</span></div>
        <div class="block"><b>{{ adapt.block }}</b><span>拦截</span></div>
      </div>
      <RouterLink class="ac-btn" to="/assessment">重新测评</RouterLink>
    </section>

    <!-- 快捷入口 -->
    <section class="entries">
      <RouterLink v-for="e in entries" :key="e.title" :to="e.to" class="entry">
        <span class="icon" :style="{ background: e.bg }">{{ e.icon }}</span>
        <div>
          <h3>{{ e.title }}</h3>
          <p>{{ e.desc }}</p>
        </div>
        <span class="arrow">›</span>
      </RouterLink>
    </section>

    <p class="disclaimer">
      课程演示项目 · 全部交易为模拟盘，不涉及真实资金 · 内容不构成投资建议
    </p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api from '../api'
import MarketOverview from '../components/MarketOverview.vue'

const token = localStorage.getItem('token')
const adapt = ref({ user_level: null, today_checks: 0, allow: 0, warn: 0, block: 0, assessed_at: null })

onMounted(async () => {
  setTimeout(async () => {
    try {
      const { data } = await api.get('/ai/daily-report')
      if (data.available && data.comment) aiComment.value = data
    } catch { /* 静默：AI 卡不出现即降级 */ }
  }, 1200)
  // 示意卡的等级显示真实值（未测评保持默认示意）
  try {
    const { data } = await api.get('/assessment/latest')
    if (data.assessed && data.risk_label) mockLevel.value = data.risk_label
  } catch { /* 静默保持默认 */ }
  // 目标产品随机挑一只（不固定茅台）
  try {
    const { data } = await api.get('/products', { params: { limit: 60 } })
    if (Array.isArray(data) && data.length) mockProduct.value = data[Math.floor(Math.random() * data.length)]
  } catch { /* 静默保持默认 */ }
  if (!token) return
  try {
    const { data } = await api.get('/adaptation/stats')
    adapt.value = data
  } catch { /* 未登录或异常静默 */ }
})

const aiComment = ref(null)
const mockLevel = ref('C3 平衡型')  // 未测评时的示意默认；已测评则显示真实等级
const mockProduct = ref(null)  // 示意卡目标产品：每次进入随机挑一只
const curatedCount = ref(21)

const entries = [
  { icon: '🤖', bg: 'var(--tint-blue)', title: '问AI', desc: '投资教育问答，结合你的风险等级', to: '/ai' },
  { icon: '📈', bg: 'var(--tint-green)', title: '行情', desc: '指数分时 · 板块 · 资金流向', to: '/market' },
  { icon: '💼', bg: 'var(--tint-amber)', title: '我的持仓', desc: '费用揭示 · 资产总览', to: '/positions' },
  { icon: '⭐', bg: 'var(--tint-purple)', title: '自选', desc: '关注的标的实时盯', to: '/watchlist' },
]

onMounted(async () => {
  try {
    const { data } = await api.get('/products')
    curatedCount.value = data.length
  } catch { /* 未登录保持默认 */ }
})
</script>

<style scoped>
.home { display: grid; gap: 22px; }

/* Hero：左右两栏 */
.hero {
  position: relative; overflow: hidden;
  border-radius: 16px; padding: 48px 48px 38px;
  background: var(--hero-grad);
  border: 1px solid var(--border);
  color: var(--text-1); display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 44px; align-items: center;
}
.hero::before { content: ''; position: absolute; top: -120px; right: -80px; width: 380px; height: 380px;
  border-radius: 50%; background: radial-gradient(circle, var(--tint-blue), transparent 70%); pointer-events: none; }
@media (max-width: 900px) { .hero { grid-template-columns: 1fr; } }
.eyebrow { display: inline-flex; align-items: center; gap: 8px; font-size: 12px;
  color: var(--c-blue); letter-spacing: 2px; margin-bottom: 18px; font-weight: 600;
  border: 1px solid var(--c-blue); border-radius: 999px; padding: 5px 14px;
  background: var(--tint-blue); }
.eyebrow .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--c-blue);
  animation: pulse 2s infinite; }
@keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: .35; } }
.hero h1 { font-size: 52px; line-height: 1.3; margin-bottom: 18px; font-weight: 800;
  letter-spacing: 4px; animation: rise .7s ease both; }
.h1-sep { color: var(--c-blue); }
@keyframes rise { from { opacity: 0; transform: translateY(16px); } to { opacity: 1; transform: none; } }
.sub { font-size: 14px; line-height: 2; color: var(--text-2); max-width: 480px; margin-bottom: 26px; animation: rise .7s .1s ease both; }
.cta { display: flex; gap: 12px; margin-bottom: 30px; }
.btn { padding: 12px 28px; border-radius: 10px; text-decoration: none; font-size: 15px; font-weight: 600; }
.btn.primary { background: var(--btn-blue); color: #fff; box-shadow: 0 4px 14px var(--tint-blue);
  transition: transform .15s, box-shadow .15s; animation: rise .7s .2s ease both; }
.btn.primary:hover { transform: translateY(-2px); box-shadow: 0 8px 22px var(--tint-blue); }
.btn.ghost { border: 1.5px solid var(--c-blue); color: var(--c-blue); background: transparent;
  transition: background .15s, transform .15s; animation: rise .7s .3s ease both; }
.btn.ghost:hover { background: var(--tint-blue); transform: translateY(-2px); }
.hero-stats { display: flex; gap: 34px;  animation: rise .7s .4s ease both; }
.hero-stats div { display: flex; flex-direction: column; }
.hero-stats b { font-size: 20px; color: var(--c-blue); }
.hero-stats span { font-size: 11px; color: var(--text-3); margin-top: 2px; }

/* 右侧产品示意卡 */
.hero-right { display: flex; justify-content: center; }
.mock {
  width: 100%; max-width: 380px; background: var(--bg-card); border-radius: 14px;
  padding: 18px 20px; color: var(--text-1); box-shadow: var(--shadow-card);
}
.mock-title { font-size: 12px; color: var(--text-3); letter-spacing: 1px; margin-bottom: 12px; }
.mock-row { display: flex; justify-content: space-between; align-items: center; padding: 7px 0; border-bottom: 1px dashed var(--border); font-size: 13px; color: var(--text-2); }
.mock-row b { color: var(--text-1); font-size: 14px; }
.c-tag { background: var(--tint-blue); color: var(--c-blue); border-radius: 6px; padding: 2px 8px; font-size: 12px; }
.r5 { background: var(--tint-red); color: var(--c-red); border-radius: 6px; padding: 1px 7px; font-size: 12px; font-style: normal; font-weight: 700; }
.mock-verdict { margin-top: 10px; border-radius: 10px; padding: 10px 12px; font-size: 12px; }
.mock-verdict.block { background: var(--tint-red); border-left: 3px solid var(--c-red); }
.mock-verdict.warn { background: var(--tint-amber); border-left: 3px solid var(--c-amber); }
.mock-verdict.allow { background: var(--tint-green); border-left: 3px solid var(--c-green); }
.v-line { font-weight: 700; font-size: 13px; }
.v-line.block, .mock-verdict.block .v-line { color: var(--c-red); }
.mock-verdict.warn .v-line { color: var(--c-amber); }
.mock-verdict.allow .v-line { color: var(--c-green); }
.rule { font-weight: 400; font-size: 11px; color: var(--text-3); margin-left: 6px; }
.v-reason { color: var(--text-2); margin-top: 3px; line-height: 1.6; }
.mock-foot { margin-top: 12px; font-size: 11px; color: var(--c-blue); text-align: center; }

/* 快捷入口 */
.adapt-center { display: flex; align-items: center; gap: 26px; flex-wrap: wrap;
  background: var(--tint-blue); border: 1px solid var(--border); border-radius: 12px; padding: 14px 22px; }
.ac-title { font-size: 15px; font-weight: 700; color: var(--text-1); }
.ac-sub { font-size: 12px; color: var(--text-2); }
.ac-sub b { color: var(--c-blue); font-size: 14px; }
.ac-sub .muted { color: var(--text-3); }
.ac-stats { display: flex; gap: 24px; margin-left: auto; }
.ac-stats div { display: flex; flex-direction: column; align-items: center; }
.ac-stats b { font-size: 18px; font-variant-numeric: tabular-nums; }
.ac-stats span { font-size: 11px; color: var(--text-3); }
.ac-stats .allow b { color: var(--c-green); }
.ac-stats .warn b { color: var(--c-amber); }
.ac-stats .block b { color: var(--c-red); }
.ac-btn { background: var(--btn-blue); color: #fff; border-radius: 8px; padding: 8px 16px;
  text-decoration: none; font-size: 13px; font-weight: 600; }

.entries { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; }
.entry { background: var(--bg-card); border-radius: 12px; padding: 16px 20px; display: flex; align-items: center; gap: 14px;
  text-decoration: none; color: inherit; box-shadow: var(--shadow-card); transition: transform .15s; }
.entry:hover { transform: translateY(-2px); }
.entry .icon { flex: none; width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 22px; }
.entry h3 { font-size: 15px; margin-bottom: 3px; }
.entry p { font-size: 12px; color: var(--text-2); }
.entry .arrow { margin-left: auto; font-size: 20px; color: var(--text-3); }

.disclaimer { text-align: center; font-size: 12px; color: var(--text-3); padding: 4px 0 12px; }
.ai-speed-card { margin-top: 20px; border-left: 3px solid var(--c-blue); }
.ai-speed-title { font-weight: 700; margin-bottom: 8px; }
.ai-speed-src { font-size: 11px; color: var(--text-3); font-weight: 400; margin-left: 6px; }
.ai-speed-body { font-size: 13px; line-height: 1.9; color: var(--text-1); }
.ai-speed-note { font-size: 11px; color: var(--text-3); margin-top: 8px; }
</style>
