<template>
  <div class="toast-wrap"><transition name="fade"><div v-if="toast" class="toast">{{ toast }}</div></transition></div>
  <div class="trade-layout">
    <!-- 左：标的池 -->
    <div class="card list-card">
      <div class="list-head">
        <h2>标的池</h2>
        <span class="count">{{ searching ? '搜索结果' : `${filtered.length} 只精选` }}</span>
      </div>
      <div class="search-wrap">
        <input class="search" v-model.trim="searchQ" maxlength="12"
               placeholder="🔍 输入代码或名称即搜（如 6 / 茅 / 600519 / 茅台）" />
        <button v-if="searchQ" class="search-clear" @click="searchQ = ''" title="清空">×</button>
      </div>
      <p v-if="loadError" class="submit-error">{{ loadError }} <button class="mini" @click="location.reload()">刷新</button></p>
      <div v-if="aiPop" class="ai-pop-mask" @click.self="aiPop = null">
        <div class="ai-pop-card">
          <div class="ai-pop-head">
            <b>🤖 AI 分析 · {{ aiPop.name }}</b>
            <button class="ai-pop-close" @click="aiPop = null">×</button>
          </div>
          <p v-if="aiPop.loading" class="ai-pop-body">AI 分析中，约 5~15 秒…</p>
          <template v-else>
            <p class="ai-pop-body">{{ aiPop.text }}</p>
            <p class="ai-pop-src">{{ aiPop.source === 'ai' ? 'AI 生成 · 仅供参考，不构成投资建议' : '离线模板' }}</p>
          </template>
        </div>
      </div>
      <div class="chips" v-if="!searching">
        <button v-for="c in categories" :key="c.key" :class="{ active: cat === c.key }" @click="cat = c.key">
          {{ c.label }}
        </button>
      </div>
      <p v-if="searching && searchError" class="submit-error">{{ searchError }}</p>
      <div class="plist">
        <div v-for="p in displayList" :key="p.id" class="prow" :class="{ selected: p.id === selectedId }" @click="select(p)">
          <div class="prow-main" :title="'点击查看 ' + p.name + ' K线详情'" @click.stop="viewKline(p)">
            <b>{{ p.code }}</b> {{ p.name }}
            <span class="badge" :class="'r' + p.risk_level">{{ p.risk_label }}</span>
          </div>
          <div class="prow-meta">
            <span>¥{{ p.latest_price }}</span>
            <span>佣金 {{ fmtRate(p.commission_rate) }}</span>
            <span v-if="userLevel" class="hint" :class="hintOf(p).cls">{{ hintOf(p).text }}</span>
            <span class="ops">
              <button class="mini star" :class="{ on: inWatchlist(p.id) }" @click.stop="toggleWatchById(p.id)">
                {{ inWatchlist(p.id) ? '★ 已自选' : '☆ 加自选' }}
              </button>
              <button class="mini ai-pop" @click.stop="openAiPop(p)" title="AI 分析该标的">🤖 AI</button>
              <button class="mini kline" @click.stop="viewKline(p)">K线</button>
              <button v-if="searching" class="mini" @click.stop="selectFromSearch(p)">选中</button>
            </span>
          </div>
        </div>
      </div>
    </div>

    <!-- 右：下单区 -->
    <div class="right-col">
      <div class="card order-card">
        <div class="tabs">
          <button :class="{ active: side === 'buy' }" @click="side = 'buy'">买入</button>
          <button :class="{ active: side === 'sell' }" @click="side = 'sell'">卖出</button>
        </div>

        <template v-if="side === 'buy'">
          <div v-if="selected" class="selected-info">
            <b>{{ selected.code }} {{ selected.name }}</b>
            <span class="badge" :class="'r' + selected.risk_level">{{ selected.risk_label }}</span>
            <p class="price">最新价 ¥{{ selected.latest_price }} ｜ 佣金 {{ fmtRate(selected.commission_rate) }}</p>
            <p v-if="preJudge" class="prejudge" :class="preJudge.cls">
              {{ preJudge.icon }} 适配预判：{{ preJudge.text }}
            </p>
            <p v-else-if="!userLevel" class="prejudge unknown">
              ℹ 您尚未完成风险测评——完成测评后系统将按 C1–C10 等级判定本笔交易能否执行
            </p>
          </div>
          <label>买入手数（1 手 = 100 股，A股整手交易）</label>
          <input v-model.number="lots" type="number" min="1" step="1" :disabled="busy" />
          <div class="quick">
            <button v-for="q in [1, 5, 10, 20]" :key="q" @click="lots = q">{{ q }} 手</button>
          </div>
          <p class="estimate" v-if="selected && lots > 0">
            买入 {{ lots * 100 }} 股 ｜ 预估金额 ¥{{ buyAmount.toFixed(2) }} ｜ 预估费用 ¥{{ estFee(buyAmount) }}（佣金≥5元+过户费）
          </p>
          <p class="estimate" v-if="preview">
            将扣款 <b>¥{{ preview.total.toFixed(2) }}</b>（含佣金）
            <span :class="preview.ok ? 'left-ok' : 'left-bad'">剩余 ¥{{ preview.left.toFixed(2) }}</span>
            <span v-if="!preview.ok" class="bad">余额不足</span>
          </p>
          <label class="ack">
            <span>📝 交易备注（为什么买？写下来，复盘时对照）</span>
            <input v-model="tradeNote" maxlength="200" placeholder="如：新能源趋势+回调到支撑位，目标价XX" style="width: 100%" />
          </label>
          <label v-if="preJudge && preJudge.cls === 'warn'" class="ack">
            <input type="checkbox" v-model="riskAcked" :disabled="busy" />
            我已理解该产品超出我的风险承受等级一级的后果，自愿承担相应风险
          </label>
          <button class="btn" :disabled="busy || !selected || (preJudge && preJudge.cls === 'warn' && !riskAcked) || (preview && !preview.ok)" @click="placeOrder">
            {{ busy ? 'AI 分析中…(约20秒)' : '提交适配检查并买入' }}
          </button>
          <p v-if="error" class="submit-error">{{ error }}</p>

          <div v-if="result" class="verdict" :class="result.decision">
            <p class="decision-line">
              判定：{{ { allow: '✅ 适配放行', warn: '⚠️ 超一级警示', block: '⛔ 拦截（转人工复核）' }[result.decision] }}
              <span class="rule">规则 {{ result.rule_id }} ｜ 您 {{ result.user_risk }} vs 产品 {{ result.product_risk }}</span>
            </p>
            <p class="reason">{{ result.reason }}</p>
            <p v-if="result.commission > 0 || result.quantity > 0" class="fee">
              💰 已成交：{{ result.quantity }} 股 ｜ 交易费用 <b>¥{{ result.commission }}</b>
              <span v-if="result.fee_detail" class="fee-detail">
                （佣金 ¥{{ result.fee_detail.broker_fee }} ｜ 过户费 ¥{{ result.fee_detail.transfer_fee }}）
              </span>
            </p>
            <div v-if="result.ai_explanation" class="ai-box">
              <p class="ai-title">
                🤖 AI 个性化说明
                <span class="badge" :class="result.ai_source">
                  {{ result.ai_source === 'llm' ? '大模型生成' : '离线模板（AI 不可用自动降级）' }}
                </span>
              </p>
              <p class="ai-text">{{ result.ai_explanation }}</p>
              <div v-if="result.ai_source === 'llm'" class="ai-fb">
                <span>这条 AI 说明有帮助吗？</span>
                <button class="fb" :class="{ on: fb === 1 }" :disabled="fb !== null" @click="sendFb(1)">👍</button>
                <button class="fb" :class="{ on: fb === -1 }" :disabled="fb !== null" @click="sendFb(-1)">👎</button>
                <span v-if="fb !== null" class="fb-ok">已记录（{{ fb === 1 ? '有帮助' : '待改进' }}）</span>
              </div>
            </div>
          </div>
        </template>

        <template v-else>
          <h2>卖出平仓</h2>
          <p class="tip">卖出降低风险敞口，不做适配检查；佣金照收——买卖双边都有成本。</p>
          <label>选择持仓</label>
          <select v-model.number="sellPosId" :disabled="busy">
            <option v-for="p in myPositions" :key="p.position_id" :value="p.position_id">
              {{ p.code }} <span v-html="hl(p.name)"></span> ｜ 持有 {{ Math.floor(p.quantity) }} 股 ｜ 市值 ¥{{ p.market_value }}
            </option>
          </select>
          <label>卖出股数</label>
          <input v-model.number="sellQty" type="number" min="1" step="100" :disabled="busy" />
          <button class="mini" v-if="sellPos" @click="sellQty = Math.floor(sellPos.quantity)">全部清仓（{{ Math.floor(sellPos.quantity) }} 股）</button>
          <button class="btn sell" :disabled="busy || !myPositions.length" @click="doSell">
            {{ busy ? '处理中…' : '卖出' }}
          </button>
          <p v-if="sellError" class="submit-error">{{ sellError }}</p>
          <p v-if="!myPositions.length && !sellLoading" class="submit-error">暂无持仓，请先买入。</p>
          <div v-if="sellResult" class="verdict allow">
            <p class="decision-line">✅ {{ sellResult.message }}</p>
            <p class="fee">
              卖出市值 ¥{{ sellResult.sell_amount }} ｜ 费用 ¥{{ sellResult.commission }}
              <span v-if="sellResult.fee_detail">
                （佣金 ¥{{ sellResult.fee_detail.broker_fee }} ｜ 印花税 ¥{{ sellResult.fee_detail.stamp_tax }} ｜ 过户费 ¥{{ sellResult.fee_detail.transfer_fee }}）
              </span>
              → <b>实际到账 ¥{{ sellResult.net_amount }}</b>
            </p>
            <p class="fee">实现盈亏 <b :class="sellResult.realized_pnl >= 0 ? 'up' : 'down'">¥{{ sellResult.realized_pnl }}</b>，总览见「我的持仓」</p>
          </div>
        </template>
      </div>

      <div v-if="userLevel" class="card level-card">
        <p>我的风险等级：<b>{{ userLevel.risk_label }}</b>（得分 {{ userLevel.score }}）</p>
        <p class="sub">标的列表中的彩色提示为按规则引擎的适配预判，实际以提交检查为准。</p>
      </div>
      <div v-else class="card level-card">
        <p>您还未完成风险测评，<RouterLink to="/assessment">去做测评</RouterLink> 后可查看每只标的的适配预判。</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

const router = useRouter()

function viewKline(p) {
  router.push({ path: '/quant', query: { pid: p.id } })
}

function selectFromSearch(p) {
  select(p)
  searchQ.value = ''
  searchResults.value = []
  searching.value = false
}
import api from '../api'

const TYPE_LABELS = {
  money_fund: '货币', bond_fund: '债券', fund: 'ETF基金',
  commodity: '商品', stock: '股票',
}

const products = ref([])
const wlIds = ref(new Set())

function inWatchlist(pid) {
  return wlIds.value.has(pid)
}

async function toggleWatchById(pid) {
  try {
    if (inWatchlist(pid)) {
      const item = watchlistItems.value.find((x) => x.product_id === pid)
      if (item) await api.delete(`/watchlist/${item.id}`)
      wlIds.value.delete(pid)
      wlIds.value = new Set(wlIds.value)
    } else {
      await api.post(`/watchlist/${pid}`)
      wlIds.value.add(pid)
      wlIds.value = new Set(wlIds.value)
      await loadWatchlistIds()
    }
  } catch { /* 静默 */ }
}

const watchlistItems = ref([])
const aiPop = ref(null)

async function openAiPop(p) {
  aiPop.value = { name: `${p.code} ${p.name}`, loading: true, text: '', source: '' }
  try {
    const { data } = await api.get(`/ai/kline-reading/${p.id}`)
    aiPop.value.text = data.reading || data.analysis || '暂无分析内容'
    aiPop.value.source = data.source || 'ai'
  } catch {
    aiPop.value.text = '分析生成失败，稍后再试。'
    aiPop.value.source = 'error'
  }
}

async function loadWatchlistIds() {
  try {
    const { data } = await api.get('/watchlist')
    watchlistItems.value = data
    wlIds.value = new Set(data.map((x) => x.product_id))
  } catch { /* 静默 */ }
}
const cat = ref('all')
const selectedId = ref(null)
const loadError = ref('')
const searchQ = ref('')
const searchResults = ref([])
const searching = ref(false)
const searchError = ref('')
let searchTimer = null
const side = ref('buy')
const lots = ref(1)

const toast = ref('')

const showToast = (msg) => {
  toast.value = msg
  setTimeout(() => { toast.value = '' }, 2600)
}

const fb = ref(null)
const riskAcked = ref(false)
const tradeNote = ref('')
const balance = ref(1000000)
const preview = computed(() => {
  if (!selectedId.value || !lots.value) return null
  const p = products.value.find((x) => x.id === selectedId.value)
  if (!p) return null
  const amount = p.latest_price * lots.value * 100
  const fee = amount * (p.commission_rate || 0.0003)
  const total = amount + fee
  return { total, left: balance.value - total, ok: total <= balance.value }
})

async function sendFb(v) {
  if (fb.value !== null || !result.value?.check_id) return
  fb.value = v
  try {
    await api.post('/adaptation/feedback', { check_id: result.value.check_id, vote: v })
  } catch { /* 反馈失败静默 */ }
}

const preJudge = computed(() => {
  const lv = userLevel.value?.risk_level
  if (!selected.value || !lv) return null
  const diff = selected.value.risk_level - lv
  if (diff >= 2) return { cls: 'block', icon: '⛔',
    text: `您的等级 C${lv}，产品 R${selected.value.risk_level}——超出承受能力两级，提交后将被拦截` }
  if (diff === 1) return { cls: 'warn', icon: '⚠️',
    text: `您的等级 C${lv}，产品 R${selected.value.risk_level}——超出一级，提交后需谨慎确认并留痕` }
  return { cls: 'ok', icon: '✅',
    text: `您的等级 C${lv}，产品 R${selected.value.risk_level}——适配，可正常提交` }
})

const buyAmount = computed(() => {
  const p = selected.value?.latest_price || 0
  return Math.round(lots.value * 100 * p * 100) / 100
})
const result = ref(null)
const busy = ref(false)
const error = ref('')

const userLevel = ref(null)          // {risk_level, risk_label, score} 或 null
const myPositions = ref([])
const sellPosId = ref(null)
const sellQty = ref(null)

const sellPos = computed(() => myPositions.value.find((p) => p.position_id === sellPosId.value) || null)
const sellResult = ref(null)
const sellError = ref('')
const sellLoading = ref(false)

const categories = computed(() => {
  const present = [...new Set(products.value.map((p) => p.product_type))]
  const list = [{ key: 'all', label: '全部' }]
  for (const t of present) list.push({ key: t, label: TYPE_LABELS[t] || t })
  return list
})

const filtered = computed(() =>
  (cat.value === 'all' ? products.value : products.value.filter((p) => p.product_type === cat.value))
)

const displayList = computed(() => {
  if (searching.value) return searchResults.value.length ? searchResults.value : localFiltered.value
  return filtered.value
})

// 实时搜索：1 个字即搜（先本地过滤精选池立即出结果，250ms 后搜全 A 股合并）
function estFee(amount) {
  const broker = Math.max(Math.round(amount * (selected.value?.commission_rate || 0) * 100) / 100, 5)
  const transfer = Math.round(amount * 0.00001 * 100) / 100
  return (broker + transfer).toFixed(2)
}

function hl(name) {
  const v = searchQ.value.trim()
  if (!v || !name) return name
  const idx = name.toLowerCase().indexOf(v.toLowerCase())
  if (idx < 0) return name
  return name.slice(0, idx) + '<mark>' + name.slice(idx, idx + v.length) + '</mark>' + name.slice(idx + v.length)
}

const localFiltered = computed(() => {
  const v = searchQ.value.toLowerCase()
  if (!v) return []
  return products.value.filter((p) => p.code.includes(v) || p.name.toLowerCase().includes(v))
})

watch(searchQ, (v) => {
  clearTimeout(searchTimer)
  if (!v) {
    searching.value = false
    searchResults.value = []
    searchError.value = ''
    return
  }
  searchTimer = setTimeout(async () => {
    try {
      const { data } = await api.get('/products', { params: { search: v, limit: 50 } })
      // 本地精选池命中结果排在前面
      const localHits = localFiltered.value
      const merged = [...localHits, ...data.filter((d) => !localHits.some((l) => l.id === d.id))]
      searchResults.value = merged
      searching.value = true
      searchError.value = merged.length ? '' : `没有找到「${v}」相关的标的，换个关键词试试`
    } catch {
      searchError.value = '搜索失败，请重试'
    }
  }, 250)
})

const selected = computed(() => {
  const pool = [...products.value, ...searchResults.value]
  return pool.find((p) => p.id === selectedId.value) || null
})

function hintOf(p) {
  if (!userLevel.value) return { text: '', cls: '' }
  const gap = p.risk_level - userLevel.value.risk_level
  if (gap <= 0) return { text: '可买', cls: 'ok' }
  if (gap === 1) return { text: '警示', cls: 'warn' }
  return { text: '将拦截', cls: 'block' }
}

function fmtRate(r) {
  return (r * 10000).toFixed(1).replace(/\.0$/, '') + '‱'
}

function select(p) {
  selectedId.value = p.id
  result.value = null
  error.value = ''
  // 非精选标的（全池股票）默认归入"全部"视图可见
  if (!products.value.some((x) => x.id === p.id)) products.value.push(p)
}

async function loadLevel() {
  try {
    const { data } = await api.get('/assessment/latest')
    userLevel.value = data.assessed ? data : null
  } catch {
    userLevel.value = null
  }
}

async function loadPositions() {
  sellLoading.value = true
  try {
    const { data } = await api.get('/positions')
    myPositions.value = data.filter((p) => p.quantity > 0)
    sellPosId.value = myPositions.value.length ? myPositions.value[0].position_id : null
  } finally {
    sellLoading.value = false
  }
}

async function placeOrder() {
  if (busy.value || !selectedId.value) return
  busy.value = true
  error.value = ''
  result.value = null
  try {
    const { data } = await api.post('/adaptation-check', {
      product_id: selectedId.value,
      lots: lots.value,
      risk_acked: riskAcked.value,
      note: tradeNote.value || null,
    })
    riskAcked.value = false
    tradeNote.value = ''
    result.value = data
    showToast(data.decision === 'block' ? '⛔ 已拦截：超出风险承受能力' :
      data.decision === 'warn' ? '⚠️ 警示放行：已留痕' : '✅ 适配放行：成交成功')
    loadLevel()
  } catch (e) {
    error.value = e.response?.data?.detail || '网络异常，请重试'
  } finally {
    busy.value = false
  }
}

async function doSell() {
  if (busy.value || !sellPosId.value || !sellQty.value) return
  busy.value = true
  sellError.value = ''
  sellResult.value = null
  try {
    const pos = myPositions.value.find((p) => p.position_id === sellPosId.value)
    const { data } = await api.post('/orders/sell', {
      product_id: pos?.product_id,
      shares: sellQty.value,
    })
    sellResult.value = data
    sellQty.value = null
    await loadPositions()
  } catch (e) {
    sellError.value = e.response?.data?.detail || '网络异常，请重试'
  } finally {
    busy.value = false
  }
}

watch(side, (v) => {
  if (v === 'sell' && !myPositions.value.length) loadPositions()
})

onMounted(async () => {
  loadWatchlistIds()
  try {
    const { data: st } = await api.get('/adaptation/stats')
    balance.value = st.balance ?? 1000000
  } catch { /* 静默 */ }
  // 精选池加载：后端短暂不可用时自动重试（最多3次）
  for (let i = 0; i < 3; i++) {
    try {
      const { data } = await api.get('/products')
      products.value = data
      selectedId.value = data.length ? data[0].id : null
      break
    } catch {
      if (i === 2) loadError.value = '标的池加载失败，请刷新重试'
      else await new Promise((r) => setTimeout(r, 800))
    }
  }
  loadLevel()
})
</script>

<style scoped>
.toast-wrap { position: fixed; right: 24px; bottom: 32px; z-index: 99; }
.toast { background: var(--bg-card); color: var(--text-1); border: 1px solid var(--border);
  border-left: 4px solid var(--c-blue); border-radius: 10px; padding: 12px 20px;
  font-size: 14px; box-shadow: var(--shadow-card); }
.fade-enter-active, .fade-leave-active { transition: opacity .3s, transform .3s; }
.fade-enter-from, .fade-leave-to { opacity: 0; transform: translateY(8px); }
.trade-layout { display: grid; grid-template-columns: 1.2fr 1fr; gap: 18px; align-items: start; }
@media (max-width: 900px) { .trade-layout { grid-template-columns: 1fr; } }
.card { background: var(--bg-card); border-radius: 12px; padding: 20px; box-shadow: var(--shadow-card); }
.list-head { display: flex; align-items: baseline; gap: 10px; }
.count { color: var(--text-3); font-size: 12px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 12px; }
.search { width: 100%; padding: 9px 12px; border: 1px solid var(--border-strong); border-radius: 8px; box-sizing: border-box; margin-top: 8px; font-size: 13px; }
.chips button { border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text-2); padding: 4px 14px; border-radius: 14px; cursor: pointer; font-size: 12px; }
.chips button.active { background: var(--c-blue); border-color: var(--c-blue); color: #fff; }
.plist { max-height: 520px; overflow-y: auto; display: grid; gap: 8px; }
.prow { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; cursor: pointer; transition: border-color .15s; }
.prow:hover { border-color: var(--c-blue); }
.prow.selected { border-color: var(--c-blue); background: var(--tint-blue); }
.prow-main { font-size: 14px; }
.badge { font-size: 11px; padding: 1px 8px; border-radius: 8px; margin-left: 6px; font-weight: 600; }
.badge.r1 { background: var(--tint-green); color: var(--c-green); }
.badge.r2 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r3 { background: var(--tint-blue); color: var(--c-blue); }
.badge.r4 { background: var(--tint-amber); color: var(--c-amber); }
.badge.r5 { background: var(--tint-red); color: var(--c-red); }
.prow-main { cursor: pointer; }
.prow-main:hover b { text-decoration: underline; }
.prow-meta { display: flex; gap: 12px; margin-top: 4px; font-size: 12px; color: var(--text-2); align-items: center; }
.ops { display: flex; gap: 6px; margin-left: auto; }
.mini { border: 1px solid var(--border-strong); background: var(--bg-card); border-radius: 6px; padding: 2px 10px; cursor: pointer; font-size: 11px; color: var(--text-2); }
.mini.kline { border-color: var(--c-blue); color: var(--c-blue); }
.hint { font-weight: 600; }
.hint.ok { color: var(--c-green); }
.hint.warn { color: var(--c-amber); }
.hint.block { color: var(--c-red); }
.selected-info b { font-size: 15px; }
.selected-info .price { color: var(--text-2); font-size: 12px; margin: 4px 0 0; }
label { display: block; font-size: 13px; color: var(--text-2); margin: 12px 0 4px; }
input, select { width: 100%; padding: 9px 12px; border: 1px solid var(--border-strong); border-radius: 8px; box-sizing: border-box; }
.quick { display: flex; gap: 8px; margin-top: 8px; }
.quick button { flex: 1; border: 1px solid var(--border-strong); background: var(--bg-card); border-radius: 8px; padding: 5px 0; cursor: pointer; font-size: 12px; color: var(--text-2); }
.prejudge { font-size: 12px; font-weight: 600; border-radius: 8px; padding: 8px 10px; line-height: 1.6; }
.prejudge.block { background: var(--tint-red); color: var(--c-red); }
.prejudge.warn { background: var(--tint-amber); color: var(--c-amber); }
.prejudge.ok { background: var(--tint-green); color: var(--c-green); }
.prejudge.unknown { background: var(--bg-subtle); color: var(--text-2); font-weight: 400; }
.ack { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--c-amber);
  background: var(--tint-amber); border-radius: 8px; padding: 8px 12px; cursor: pointer; line-height: 1.6; }
.estimate { font-size: 12px; color: var(--text-2); margin-top: 10px; }
.btn { margin-top: 14px; width: 100%; background: var(--btn-blue); color: #fff; border: 0; padding: 11px; border-radius: 8px; cursor: pointer; font-size: 15px; }
.btn:disabled { background: var(--btn-blue); cursor: wait; }
.btn.sell { background: var(--c-red); }
.submit-error { margin-top: 12px; color: #d33; font-size: 13px; }
.verdict { margin-top: 16px; padding: 14px; border-radius: 10px; font-size: 14px; }
.verdict.allow { background: var(--tint-green); border: 1px solid var(--tint-green); }
.verdict.warn { background: var(--tint-amber); border: 1px solid var(--tint-amber); }
.verdict.block { background: var(--tint-red); border: 1px solid var(--tint-red); }
.decision-line { font-weight: 700; }
.rule { font-weight: 400; font-size: 12px; color: var(--text-2); margin-left: 8px; }
.reason { font-size: 13px; line-height: 1.7; margin-top: 6px; }
.fee { margin-top: 8px; font-size: 13px; color: var(--text-2); }
.ai-box { margin-top: 12px; padding: 12px 14px; background: rgba(255,255,255,.75); border-left: 3px solid var(--c-blue); border-radius: 6px; }
.ai-title { font-weight: 700; font-size: 14px; margin-bottom: 6px; }
.badge.llm { background: var(--tint-blue); color: var(--c-blue); }
.badge.offline_template { background: var(--tint-amber); color: var(--c-amber); }
.ai-fb { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-size: 12px; color: var(--text-3); }
.ai-fb .fb { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 3px 10px; cursor: pointer; font-size: 13px; }
.ai-fb .fb.on { border-color: var(--c-blue); background: var(--tint-blue); }
.ai-fb .fb-ok { color: var(--c-green); }
.ai-text { font-size: 13px; line-height: 1.8; }
.tip { color: var(--text-2); font-size: 13px; margin: 8px 0 4px; line-height: 1.7; }
.level-card { margin-top: 14px; font-size: 14px; }
.level-card .sub { font-size: 12px; color: var(--text-3); margin-top: 6px; }
.level-card a { color: var(--c-blue); }
.right-col { display: grid; gap: 0; }
.tabs { display: flex; gap: 8px; margin-bottom: 14px; }
.tabs button { border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text-2); padding: 7px 28px; border-radius: 8px; cursor: pointer; font-size: 14px; }
.tabs button.active { background: var(--c-blue); border-color: var(--c-blue); color: #fff; font-weight: 600; }
h2 { font-size: 16px; }
.up { color: var(--c-red); font-weight: 600; }
.down { color: var(--c-green); font-weight: 600; }
.mini.star { color: var(--c-gold); }
.mini.star.on { background: var(--tint-amber); color: var(--c-gold); }

.search-wrap { position: relative; }
.search-clear { position: absolute; right: 10px; top: 50%; transform: translateY(-50%);
  background: var(--bg-subtle); color: var(--text-2); border: 0; border-radius: 50%;
  width: 22px; height: 22px; font-size: 14px; cursor: pointer; line-height: 1; }
.search-clear:hover { color: var(--c-red); background: var(--tint-red); }
.search:focus { border-color: var(--c-blue); box-shadow: 0 0 0 3px var(--tint-blue); outline: none; }
mark { background: var(--tint-amber); color: var(--c-gold); padding: 0 2px; border-radius: 3px; }
.prow { transition: background .15s, transform .1s; }
.prow:hover { background: var(--bg-subtle); }
.prow:hover .mini { opacity: 1; }
.prow .mini { opacity: .75; }
.mini.ai-pop { color: var(--c-blue); }
.mini.ai-pop:hover { background: var(--tint-blue); }
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(560px, 90vw); max-height: 70vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>

<style scoped>
.left-ok { color: var(--c-green); margin-left: 8px; }
.left-bad { color: var(--c-red); margin-left: 8px; font-weight: 600; }
.bad { color: var(--c-red); margin-left: 8px; font-weight: 600; }
.mini.star { color: var(--c-gold); }
.mini.star.on { background: var(--tint-amber); color: var(--c-gold); }
.mini.ai-pop { color: var(--c-blue); }
.mini.ai-pop:hover { background: var(--tint-blue); }
.ai-pop-mask { position: fixed; inset: 0; background: rgba(0,0,0,.5); z-index: 100;
  display: flex; align-items: center; justify-content: center; }
.ai-pop-card { width: min(560px, 90vw); max-height: 70vh; overflow: auto;
  background: var(--bg-card); border-radius: 14px; padding: 22px 24px; box-shadow: 0 12px 40px rgba(0,0,0,.3); }
.ai-pop-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
.ai-pop-close { background: var(--bg-subtle); border: 0; border-radius: 50%; width: 28px; height: 28px;
  font-size: 16px; cursor: pointer; color: var(--text-2); }
.ai-pop-close:hover { color: var(--c-red); }
.ai-pop-body { font-size: 13px; line-height: 1.9; white-space: pre-wrap; color: var(--text-1); }
.ai-pop-src { font-size: 11px; color: var(--text-3); margin-top: 10px; }
</style>
