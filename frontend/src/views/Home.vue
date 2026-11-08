<template>
  <div class="home">
    <!-- Hero -->
    <section class="hero">
      <div class="hero-inner">
        <p class="eyebrow">课程设计 · 财富管理服务 · 投资者教育</p>
        <h1>智配 · 投资者风险适配与模拟交易系统</h1>
        <p class="tagline">
          先测评，后交易。每一笔模拟买入都经过适当性检查：
          <b class="ok">适配放行</b> · <b class="warn">超配警示</b> · <b class="block">超配拦截</b>，
          全程留痕、审计可回放。
        </p>
        <div class="cta">
          <RouterLink class="btn primary" to="/assessment">开始风险测评</RouterLink>
          <RouterLink class="btn ghost" to="/trade">进入模拟交易</RouterLink>
        </div>
      </div>
      <div class="hero-stats">
        <div class="hstat"><b>{{ curatedCount }}</b><span>精选标的</span></div>
        <div class="hstat"><b>5500+</b><span>全 A 股可搜可交易</span></div>
        <div class="hstat"><b>C1–C10</b><span>风险等级细分</span></div>
        <div class="hstat"><b>48 条</b><span>自动化测试全通过</span></div>
      </div>
    </section>

    <!-- 市场概览 -->
    <MarketOverview />

    <!-- 三步流程 -->
    <section class="steps">
      <div class="step">
        <span class="no">1</span>
        <div>
          <h3>风险测评</h3>
          <p>10 道题覆盖偏好、认知与行为，得分映射 C1–C10 十档细分等级，随机森林模型同步给出大类印证。</p>
        </div>
      </div>
      <div class="arrow">→</div>
      <div class="step">
        <span class="no">2</span>
        <div>
          <h3>适配交易</h3>
          <p>全市场标的按等级门槛判定：放行直接成交，超一级警示留痕，超两级拦截并转入人工复核队列。</p>
        </div>
      </div>
      <div class="arrow">→</div>
      <div class="step">
        <span class="no">3</span>
        <div>
          <h3>留痕与教育</h3>
          <p>判定快照、AI 解释原文、复核处置全部可回放；费用揭示与真实行情画像帮你看清风险与成本。</p>
        </div>
      </div>
    </section>

    <!-- 功能卡 -->
    <h2 class="section-title">系统能力</h2>
    <section class="features">
      <div class="feature" v-for="f in features" :key="f.title">
        <span class="icon">{{ f.icon }}</span>
        <h3>{{ f.title }}</h3>
        <p>{{ f.desc }}</p>
        <RouterLink v-if="f.to" :to="f.to" class="more">进入 →</RouterLink>
      </div>
    </section>

    <p class="disclaimer">
      本系统为课程演示项目，全部交易为模拟盘数据，不涉及真实资金；内容不构成任何投资建议。
    </p>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api from '../api'
import MarketOverview from '../components/MarketOverview.vue'

const curatedCount = ref(21)

const features = [
  { icon: '📋', title: '风险测评 C1–C10', desc: '10 题三维问卷（偏好/认知/行为），等级细分为十档，结果与模型预测互相印证。', to: '/assessment' },
  { icon: '🛡️', title: '适配性检查', desc: '确定性规则引擎三态判定：放行 / 超一级警示 / 超两级拦截，每条判定引用规则编号与依据。', to: '/trade' },
  { icon: '🤖', title: 'AI 个性化解释', desc: '大模型基于你的测评数据与交易行为生成专属说明；不可用时自动降级离线模板并标注来源。' },
  { icon: '🧠', title: '风险分类模型', desc: '随机森林（500 样本）预测风险大类，错分方向分析偏向"宁可拦错、不可放错"。' },
  { icon: '💰', title: '费用揭示', desc: '买卖双边佣金真实计入，持仓页并排对比"不含费盈亏"与"含费盈亏"，看清费用侵蚀。', to: '/positions' },
  { icon: '📈', title: '量化风险画像', desc: 'AKShare 真实行情计算年化收益、波动率、最大回撤、夏普比率，附走势迷你图。', to: '/positions' },
]

onMounted(async () => {
  try {
    const { data } = await api.get('/products')
    curatedCount.value = data.length
  } catch { /* 未登录时保持默认值 */ }
})
</script>

<style scoped>
.home { display: grid; gap: 22px; }

.hero {
  border-radius: 16px; padding: 44px 44px 0;
  background: linear-gradient(135deg, #1a56db 0%, #3b82f6 55%, #60a5fa 100%);
  color: #fff; overflow: hidden;
}
.eyebrow { font-size: 13px; opacity: .85; letter-spacing: 2px; margin-bottom: 10px; }
.hero h1 { font-size: 30px; margin-bottom: 14px; }
.tagline { font-size: 15px; line-height: 1.9; opacity: .95; max-width: 720px; }
.tagline .ok { color: #86efac; }
.tagline .warn { color: #fde68a; }
.tagline .block { color: #fca5a5; }
.cta { display: flex; gap: 12px; margin: 22px 0 34px; }
.btn { padding: 11px 28px; border-radius: 10px; text-decoration: none; font-size: 15px; font-weight: 600; }
.btn.primary { background: #fff; color: #1a56db; }
.btn.ghost { border: 1.5px solid rgba(255,255,255,.7); color: #fff; }
.hero-stats {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 1px; background: rgba(255,255,255,.25);
  margin: 0 -44px; padding: 0 44px;
}
.hstat { background: rgba(255,255,255,.08); padding: 16px 8px; text-align: center; backdrop-filter: blur(2px); }
.hstat b { display: block; font-size: 20px; }
.hstat span { font-size: 12px; opacity: .85; }

.steps { display: grid; grid-template-columns: 1fr auto 1fr auto 1fr; gap: 14px; align-items: center; }
@media (max-width: 860px) { .steps { grid-template-columns: 1fr; } .arrow { display: none; } }
.step { background: #fff; border-radius: 12px; padding: 20px; display: flex; gap: 14px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.step .no { flex: none; width: 34px; height: 34px; border-radius: 50%; background: #1a56db; color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 700; }
.step h3 { font-size: 15px; margin-bottom: 6px; }
.step p { font-size: 13px; color: #5e6d82; line-height: 1.7; }
.arrow { font-size: 22px; color: #b6c6e8; }

.section-title { font-size: 18px; }
.features { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 14px; }
.feature { background: #fff; border-radius: 12px; padding: 20px; box-shadow: 0 1px 4px rgba(0,0,0,.06); display: flex; flex-direction: column; }
.feature .icon { font-size: 24px; }
.feature h3 { font-size: 15px; margin: 8px 0 6px; }
.feature p { font-size: 13px; color: #5e6d82; line-height: 1.7; flex: 1; }
.feature .more { font-size: 13px; color: #1a56db; text-decoration: none; margin-top: 10px; }

.disclaimer { text-align: center; font-size: 12px; color: #8492a6; padding: 8px 0 16px; }
</style>
