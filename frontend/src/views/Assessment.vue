<template>
  <div class="assess">
    <!-- 已测评：显示当前等级卡 -->
    <div v-if="hasResult && !result" class="card result-card">
      <p class="r-eyebrow">您已完成风险测评（{{ hasResult.assessed_at ? hasResult.assessed_at?.slice(0, 10) + ' 测评' : '历史测评' }}）</p>
      <div class="r-hero">
        <div class="r-badge" :class="'lv' + hasResult.risk_level">C{{ hasResult.risk_level }}</div>
        <div>
          <p class="r-label">{{ hasResult.risk_label }}</p>
          <p class="r-score">得分 {{ hasResult.score }} / 100 · {{ levelDescFor(hasResult.risk_level).title }}</p>
        </div>
      </div>
      <p class="r-desc">{{ levelDescFor(hasResult.risk_level).desc }}</p>
      <button class="mini ai-read-btn" :disabled="aiLoading" @click="aiRead">🤖 {{ aiLoading ? 'AI 解读中…' : 'AI 解读我的风险类型' }}</button>
      <p v-if="aiText" class="ai-read-text">{{ aiText }}</p>
      <div class="r-fit">
        <p class="r-fit-k">适配产品类型</p>
        <p class="r-fit-v">{{ levelDescFor(hasResult.risk_level).fit }}</p>
      </div>
      <p class="r-reminder">
        ⚠️ 风险等级是交易适配判定的依据——等级变化（如重新测评）将影响后续每笔交易的可执行范围。
      </p>
      <div class="r-actions">
        <button class="btn submit" @click="startNew">重新测评</button>
        <RouterLink class="primary" to="/trade">进入模拟交易</RouterLink>
      </div>
      <p class="r-note">如认为当前等级与实际风险承受能力不符，可重新作答；新结果将覆盖旧等级。</p>
    </div>

    <!-- 答题中 -->
    <div v-else-if="!result" class="card quiz">
      <div class="quiz-head">
        <span class="dim-tag">{{ q.dimension }}</span>
        <span class="progress-num">{{ idx + 1 }} / {{ questions.length }}</span>
      </div>
      <div class="bar"><div class="bar-in" :style="{ width: ((idx + 1) / questions.length) * 100 + '%' }"></div></div>

      <h2 class="q-title">{{ q.title }}</h2>

      <div class="opts">
        <button v-for="(opt, j) in q.options" :key="j" class="opt"
                :class="{ on: answers[idx] === j + 1 }" @click="pick(j + 1)">
          <span class="opt-key">{{ 'ABCDE'[j] }}</span>
          <span class="opt-text">{{ opt }}</span>
        </button>
      </div>

      <div class="nav">
        <button class="mini" :disabled="idx === 0" @click="idx--">← 上一题</button>
        <button class="mini" v-if="idx < questions.length - 1" :disabled="!answers[idx]" @click="next">
          下一题 →
        </button>
        <button v-else class="btn submit" :disabled="!complete || submitting" @click="submit">
          {{ submitting ? '生成结果中…' : '提交测评' }}
        </button>
      </div>
      <p class="hint">选择后自动进入下一题，可随时回退修改</p>
      <p v-if="error" class="error">{{ error }}</p>
    </div>

    <!-- 结果页 -->
    <div v-else class="card result-card">
      <p class="r-eyebrow">测评完成 · 风险等级判定</p>
      <div class="r-hero">
        <div class="r-badge" :class="'lv' + result.risk_level">C{{ result.risk_level }}</div>
        <div>
          <p class="r-label">{{ result.risk_label }}</p>
          <p class="r-score">得分 {{ score }} / 100 · {{ levelDesc.title }}</p>
        </div>
      </div>
      <p class="r-desc">{{ levelDesc.desc }}</p>
      <div class="r-fit">
        <p class="r-fit-k">适配产品类型</p>
        <p class="r-fit-v">{{ levelDesc.fit }}</p>
      </div>

      <div class="r-model" v-if="modelResult">
        <p class="r-model-k">🤖 AI 模型交叉验证</p>
        <p>
          结合您的历史交易行为，模型预测等级
          <b>{{ modelResult.risk_label }}</b>
          <span v-if="modelResult.model_level !== result.risk_level" class="model-diff">
            （与问卷存在偏差，模型结果仅作参考，交易判定以问卷等级为准）
          </span>
          <span v-else>（与问卷一致）</span>
        </p>
        <p v-if="metrics" class="r-metrics">
          模型效果可验证：测试集准确率 <b>{{ (metrics.accuracy * 100).toFixed(1) }}%</b>
          ｜ F1(macro) <b>{{ metrics?.f1_macro?.toFixed(2) }}</b>
          ｜ 交叉验证 {{ metrics.cv_accuracy_mean !== undefined ? (metrics.cv_accuracy_mean * 100).toFixed(1) + '%' : '—' }}
          ｜ 样本 {{ metrics.samples }} 条（{{ metrics.data_source || '模拟数据' }}）
        </p>
      </div>

      <div class="r-actions">
        <RouterLink class="btn primary" to="/trade">进入模拟交易</RouterLink>
        <button class="mini" @click="restart">重新测评</button>
      </div>
      <div v-if="historyPoints.length >= 2" class="his-card">
        <p class="his-t">📈 测评历史轨迹（等级成长记录）</p>
        <svg viewBox="0 0 1000 140" width="100%" height="140" preserveAspectRatio="none">
          <polyline :points="historyLine" fill="none" stroke="var(--c-blue)" stroke-width="2" />
          <g v-for="(hp, i) in historyPoints" :key="i">
            <circle :cx="hxOf(i)" :cy="hyOf(hp.level)" r="3.5" fill="var(--c-blue)" />
            <text :x="hxOf(i)" :y="hyOf(hp.level) - 8" font-size="11" text-anchor="middle" fill="var(--text-2)">C{{ hp.level }}</text>
          </g>
        </svg>
        <p class="his-legend">{{ historyPoints[0].date }} → {{ historyPoints.at(-1).date }}（共 {{ historyPoints.length }} 次测评）</p>
      </div>
      <p class="r-note">结果仅用于课程演示的模拟盘，不构成任何投资建议。</p>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import api from '../api'

const questions = [
  { dim: '投资经验', title: '您的投资经验是？',
    options: ['没有经验', '买过货基/存款', '买过债券基金', '买过股票/混合基金', '有多年股票投资经验'] },
  { dim: '风险承受', title: '一笔资金可承受的最大亏损是？',
    options: ['不能亏', '5%以内', '10%左右', '20%左右', '30%以上也能接受'] },
  { dim: '投资期限', title: '投资资金预计使用期限？',
    options: ['1年内要用', '1-2年', '2-3年', '3-5年', '5年以上'] },
  { dim: '收益预期', title: '您偏好哪类收益预期？',
    options: ['略高于存款', '年化3-5%', '年化5-10%', '年化10-20%', '越高越好，能承受波动'] },
  { dim: '市场心态', title: '市场短期下跌20%，您会？',
    options: ['全部卖出', '卖出一半', '按兵不动', '小幅加仓', '大举加仓'] },
  { dim: '金融知识', title: '您的投资知识主要来自？',
    options: ['完全不了解', '朋友/自媒体推荐', '经常看财经资讯', '系统学习过投资课程', '有从业或多年实战经验'] },
  { dim: '流动性需求', title: '这笔资金多久内没有动用需求？',
    options: ['随时要用', '半年内', '一年左右', '三年以上', '长期不用（5年+）'] },
  { dim: '专业能力', title: '您了解"最大回撤"并能看懂历史回撤图吗？',
    options: ['完全不了解', '听说过这个词', '知道大致意思', '能看懂回撤图', '能自己计算并据此决策'] },
  { dim: '历史表现', title: '您过去的自主投资结果如何？',
    options: ['没投过', '亏损较多', '小幅亏损或持平', '小幅盈利', '盈利较满意'] },
  { dim: '资金配置', title: '您计划拿年收入的多大比例做投资？',
    options: ['5%以内', '5-10%', '10-25%', '25-50%', '50%以上'] },
]

const LEVEL_DESC = {
  1: { title: '极低风险承受', desc: '本金安全是唯一目标，任何波动都难以接受。', fit: '货币基金、银行存款' },
  2: { title: '低风险承受', desc: '追求确定收益，可以接受极小的净值波动。', fit: '货币基金、国债、存款类' },
  3: { title: '稳健偏低', desc: '以稳健为主，愿意承担少量波动换取略高收益。', fit: '国债、债券基金、低波理财' },
  4: { title: '稳健型', desc: '能接受小幅波动，注重收益与安全的平衡。', fit: '债券基金、稳健理财、宽基债指' },
  5: { title: '中等偏稳', desc: '可以接受阶段性回撤，追求中长期稳健增值。', fit: '固收+、债券与少量股票基金' },
  6: { title: '平衡型', desc: '能承受一定市场波动，股债均衡配置为宜。', fit: '股债混合、指数基金组合' },
  7: { title: '中等偏积极', desc: '愿意承担市场波动，追求超越市场的收益。', fit: '混合基金、行业指数、蓝筹股票' },
  8: { title: '成长型', desc: '能承受较大波动，以长期成长为主要目标。', fit: '股票型基金、成长股组合' },
  9: { title: '进取偏低', desc: '高风险偏好，能接受深度回撤并保持理性。', fit: '股票、行业主题基金' },
  10: { title: '进取型', desc: '充分理解高风险高收益，能理性面对极端行情。', fit: '权益类资产、高波动品种' },
}

const aiLoading = ref(false)
const aiText = ref('')

async function aiRead() {
  const lv = hasResult.value
  if (!lv || aiLoading.value) return
  aiLoading.value = true
  try {
    const { data } = await api.post('/ai/ask', {
      question: `我的风险测评结果是 C${lv.risk_level}（${levelDescFor(lv.risk_level).title}，得分 ${lv.score}）。请用三句话向投资新手解释：这个等级的投资者适合什么类型的产品、投资时最需要注意什么、常见误区。不要预测市场，不要推荐具体股票。`,
    })
    aiText.value = data.answer || '暂无解读'
  } catch {
    aiText.value = '解读生成失败，稍后再试。'
  }
  aiLoading.value = false
}

const hasResult = ref(null)
const historyPoints = ref([])
loadHistory()

async function loadHistory() {
  try {
    const { data } = await api.get('/assessment/history')
    if (data.available) {
      const seen = new Set()
      historyPoints.value = data.points.filter((p) => {
        if (!p.date || seen.has(p.date)) return false
        seen.add(p.date)
        return true
      })
    }
  } catch { /* 静默 */ }
}

const historyLine = computed(() => {
  const n = historyPoints.value.length
  if (n < 2) return ''
  return historyPoints.value.map((p, i) => `${hxOf(i)},${hyOf(p.level)}`).join(' ')
})
function hxOf(i) { return 40 + (i / Math.max(historyPoints.value.length - 1, 1)) * 920 }
function hyOf(lv) { return 110 - ((lv - 1) / 9) * 80 }
const idx = ref(0)
const answers = reactive({})
const result = ref(null)
const modelResult = ref(null)
const metrics = ref(null)
const error = ref('')
const submitting = ref(false)

const q = computed(() => questions[idx.value])
const score = computed(() => Object.values(answers).reduce((s, v) => s + v * 2, 0))
const complete = computed(() => Object.keys(answers).length === questions.length)
const levelDesc = computed(() => LEVEL_DESC[result.value?.risk_level] || LEVEL_DESC[5])

function levelDescFor(level) {
  return LEVEL_DESC[level] || LEVEL_DESC[5]
}

function startNew() {
  hasResult.value = null
  for (const k of Object.keys(answers)) delete answers[k]
  idx.value = 0
}

onMounted(async () => {
  try {
    const { data } = await api.get('/assessment/latest')
    if (data.assessed) hasResult.value = data
  } catch { /* 未登录或无记录 */ }
})

function pick(v) {
  answers[idx.value] = v
  if (idx.value < questions.length - 1) setTimeout(() => { if (answers[idx.value]) idx.value++ }, 250)
}

function next() {
  if (answers[idx.value] && idx.value < questions.length - 1) idx.value++
}

function restart() {
  for (const k of Object.keys(answers)) delete answers[k]
  idx.value = 0
  result.value = null
  modelResult.value = null
}

async function submit() {
  error.value = ''
  modelResult.value = null
  submitting.value = true
  try {
    const { data } = await api.post('/assessment', { answers: { ...answers }, score: score.value })
    result.value = data
  } catch (e) {
    error.value = e.response?.data?.detail
      ? (typeof e.response.data.detail === 'string' ? e.response.data.detail : '提交参数有误，请检查作答')
      : '网络异常，请重试'
    submitting.value = false
    return
  }
  try {
    const { data: pred } = await api.post('/model/predict', { answers: { ...answers } })
    modelResult.value = pred.available ? pred : null
    if (pred.available) {
      const { data: m } = await api.get('/model/metrics')
      if (m.available) metrics.value = m
    }
  } catch { /* AI 预测为增强项 */ }
  submitting.value = false
}
</script>

<style scoped>
.assess { max-width: 680px; margin: 0 auto; }
.card { background: var(--bg-card); border-radius: 14px; padding: 34px 38px; box-shadow: var(--shadow-card); }

/* 答题 */
.quiz-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.dim-tag { font-size: 12px; color: var(--c-blue); background: var(--tint-blue); border-radius: 6px; padding: 3px 10px; font-weight: 600; }
.progress-num { font-size: 13px; color: var(--text-3); font-variant-numeric: tabular-nums; }
.bar { height: 6px; background: var(--bg-subtle); border-radius: 3px; overflow: hidden; margin-bottom: 26px; }
.bar-in { height: 100%; background: var(--c-blue); border-radius: 3px; transition: width .25s; }
.q-title { font-size: 21px; font-weight: 700; margin-bottom: 24px; line-height: 1.5; }

.opts { display: grid; gap: 10px; }
.opt { display: flex; align-items: center; gap: 14px; text-align: left;
  background: var(--bg-subtle); border: 1.5px solid transparent; border-radius: 12px;
  padding: 14px 18px; cursor: pointer; font-size: 15px; color: var(--text-1); transition: all .15s; }
.opt:hover { border-color: var(--c-blue); }
.opt.on { background: var(--tint-blue); border-color: var(--c-blue); }
.opt-key { flex: none; width: 28px; height: 28px; border-radius: 8px; background: var(--bg-card);
  display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700; color: var(--text-2); }
.opt.on .opt-key { background: var(--c-blue); color: #fff; }

.nav { display: flex; gap: 10px; margin-top: 26px; align-items: center; }
.mini { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 9px 18px;
  cursor: pointer; font-size: 14px; color: var(--text-1); }
.mini:disabled { opacity: .45; cursor: not-allowed; }
.btn.submit { padding: 9px 26px; border-radius: 8px; border: 0; background: var(--btn-blue); color: #fff;
  font-size: 14px; font-weight: 600; cursor: pointer; }
.btn.submit:disabled { background: var(--border-strong); cursor: not-allowed; }
.hint { font-size: 11px; color: var(--text-3); margin-top: 12px; }
.error { margin-top: 12px; color: var(--c-red); font-size: 13px; }

/* 结果页 */
.r-eyebrow { font-size: 12px; letter-spacing: 2px; color: var(--text-3); margin-bottom: 18px; }
.r-hero { display: flex; align-items: center; gap: 22px; margin-bottom: 18px; }
.r-badge { width: 84px; height: 84px; border-radius: 20px; display: flex; align-items: center; justify-content: center;
  font-size: 30px; font-weight: 800; color: #fff; background: var(--btn-blue); }
.r-badge.lv9, .r-badge.lv10 { background: var(--c-red); }
.r-badge.lv1, .r-badge.lv2 { background: var(--c-green); }
.r-label { font-size: 22px; font-weight: 700; }
.r-score { font-size: 13px; color: var(--text-3); margin-top: 4px; }
.r-desc { font-size: 14px; color: var(--text-2); line-height: 1.8; margin-bottom: 16px; }
.r-fit { background: var(--tint-blue); border-radius: 10px; padding: 12px 16px; margin-bottom: 16px; }
.r-fit-k { font-size: 11px; color: var(--text-3); }
.r-fit-v { font-size: 15px; font-weight: 600; margin-top: 2px; }
.r-model { background: var(--bg-subtle); border-radius: 10px; padding: 12px 16px; font-size: 13px;
  color: var(--text-2); line-height: 1.7; margin-bottom: 20px; }
.r-model-k { font-size: 12px; color: var(--text-3); margin-bottom: 2px; }
.r-model b { color: var(--c-blue); }
.r-metrics { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); font-size: 12px; color: var(--text-3); }
.r-metrics b { color: var(--text-1); font-variant-numeric: tabular-nums; }
.model-diff { color: var(--c-amber); }
.r-actions { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.r-actions .primary { background: var(--btn-blue); color: #fff; border-radius: 8px; padding: 10px 22px;
  text-decoration: none; font-size: 14px; font-weight: 600; }
.r-note { font-size: 11px; color: var(--text-3); }
.ai-read-btn { margin-top: 12px; color: var(--c-blue); }
.ai-read-btn:hover { background: var(--tint-blue); }
.ai-read-text { font-size: 13px; line-height: 1.9; background: var(--tint-blue);
  border-radius: 10px; padding: 12px 14px; margin-top: 10px; color: var(--text-1); }
</style>

<style scoped>
.his-card { background: var(--bg-card); border-radius: 12px; padding: 20px; box-shadow: var(--shadow-card); margin-top: 14px; }
.his-t { font-weight: 700; margin-bottom: 8px; }
.his-legend { font-size: 12px; color: var(--text-3); }
.ai-read-btn { margin-top: 12px; color: var(--c-blue); }
.ai-read-btn:hover { background: var(--tint-blue); }
.ai-read-text { font-size: 13px; line-height: 1.9; background: var(--tint-blue);
  border-radius: 10px; padding: 12px 14px; margin-top: 10px; color: var(--text-1); }
</style>
