<template>
  <div>
    <div class="card">
      <h2>我的自选（{{ watchlist.length }}）<button class="wl-ai-btn" :disabled="aiLoading" @click="runAnalysis">
      {{ aiLoading ? 'AI 分析中…' : '🤖 AI 分析我的自选' }}
    </button></h2>
      <!-- AI 组合分析结果 -->
      <div v-if="aiText" class="ai-result" :class="{ error: aiSource === 'error' }">
        <p class="ai-result-text">{{ aiText }}</p>
        <p class="ai-result-src">
          {{ aiSource === 'ai' ? '🤖 AI 生成 · 仅供参考，不构成投资建议' : aiSource === 'error' ? '⚠️ 生成失败 · 可点击按钮重试' : '📄 离线速览 · 数据真实' }}
        </p>
      </div>
      <p class="tip">
        自选标的的风险画像自动加载（单次最多 30 只）；点「K线」查看蜡烛图、盘口与资金流向。
        在「<RouterLink to="/quant">风险画像</RouterLink>」页搜索标的并加自选。可按「稳健 / 激进 / 观察」分组管理。
      </p>
      <!-- 分组筛选 -->
      <div class="gtabs">
        <button v-for="g in ['全部', '默认', '稳健', '激进', '观察']" :key="g"
                :class="{ on: groupTab === g }" @click="groupTab = g">{{ g }}</button>
      </div>
      <p v-if="!watchlist.length" class="empty">自选为空。去「风险画像」页搜索标的并「☆ 加自选」。</p>
      <p v-else-if="loading" class="empty">画像加载中…</p>
      <p v-else-if="error" class="error">{{ error }}</p>
      <p v-else-if="!filtered.length" class="empty">该分组下暂无自选。</p>
      <div v-else class="profiles">
        <div v-for="q in filtered" :key="q.product_id" class="w-item">
          <div class="g-bar">
            <span class="g-tag" :class="'g-' + q.group">{{ q.group }}</span>
            <select class="g-sel" :value="q.group" @change="setGroup(q, $event.target.value)">
              <option>默认</option><option>稳健</option><option>激进</option><option>观察</option>
            </select>
          </div>
          <ProfileCard :q="q" :watching="true" :show-kline="true"
                       @toggle="removeWatch(q.product_id)" @kline="viewKline(q)" @trade="goTrade" />
        </div>
      </div>
    </div>

    <!-- 价格预警管理 -->
    <div class="card" style="margin-top: 16px">
      <h2>🔔 价格预警</h2>
      <p class="tip">为自选标的设置目标价提醒（涨破 / 跌破），系统在行情刷新时自动检查触发。</p>
      <div class="alert-form">
        <select v-model.number="newAlert.pid" class="sel">
          <option v-for="w in watchlist" :key="w.product_id" :value="w.product_id">{{ w.code }} {{ w.name }}</option>
        </select>
        <select v-model="newAlert.dir" class="sel">
          <option value="above">涨破</option>
          <option value="below">跌破</option>
        </select>
        <input v-model.number="newAlert.price" type="number" step="0.01" min="0.01" class="sel price" placeholder="目标价" />
        <button class="mini" :disabled="!newAlert.pid || !newAlert.price" @click="addAlert">添加预警</button>
      </div>
      <p v-if="!alerts.length" class="empty">暂无预警。</p>
      <table v-else class="atable">
        <thead><tr><th>标的</th><th>条件</th><th>目标价</th><th>现价</th><th>状态</th><th></th></tr></thead>
        <tbody>
          <tr v-for="a in alerts" :key="a.id">
            <td><b>{{ a.code }}</b> {{ a.name }}</td>
            <td>{{ a.direction === 'above' ? '涨破' : '跌破' }}</td>
            <td>{{ a.target_price }}</td>
            <td>{{ a.current_price }}</td>
            <td>
              <span v-if="a.hit" class="hit">🔔 已触发{{ a.triggered_at ? ' (' + a.triggered_at + ')' : '' }}</span>
              <span v-else class="watch">监控中</span>
            </td>
            <td><button class="mini del" @click="delAlert(a.id)">删除</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { watch,  computed, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import api from '../api'
import ProfileCard from '../components/ProfileCard.vue'

const router = useRouter()
const watchlist = ref([])
function goTrade(q) {
  router.push({ path: '/trade', query: { pid: q.product_id } })
}

const aiLoading = ref(false)
const aiText = ref('')
const aiSource = ref('')

async function runAnalysis() {
  aiLoading.value = true
  aiText.value = ''
  try {
    const { data } = await api.post('/ai/watchlist-analysis')
    aiText.value = data.analysis
    aiSource.value = data.source
  } catch { aiText.value = '分析生成失败，稍后再试。' }
  aiLoading.value = false
}
const groupTab = ref('全部')
const alerts = ref([])
const newAlert = reactive({ pid: null, dir: 'above', price: null })

const filtered = computed(() => {
  const base = profiles.value.map((q) => ({
    ...q,
    group: watchlist.value.find((w) => w.product_id === q.product_id)?.group || '默认',
    item_id: watchlist.value.find((w) => w.product_id === q.product_id)?.item_id,
  }))
  return groupTab.value === '全部' ? base : base.filter((q) => q.group === groupTab.value)
})

async function setGroup(q, g) {
  try {
    await api.put(`/watchlist/${q.item_id}/group`, { group: g })
    const w = watchlist.value.find((x) => x.product_id === q.product_id)
    if (w) w.group = g
  } catch { /* 静默 */ }
}

async function loadAlerts() {
  try {
    const { data } = await api.get('/alerts')
    alerts.value = data
  } catch { /* 静默 */ }
}

async function addAlert() {
  if (!newAlert.pid || !newAlert.price) return
  try {
    await api.post('/alerts', { product_id: newAlert.pid, direction: newAlert.dir, target_price: newAlert.price })
    newAlert.price = null
    await loadAlerts()
  } catch { /* 静默 */ }
}

async function delAlert(id) {
  try {
    await api.delete(`/alerts/${id}`)
    await loadAlerts()
  } catch { /* 静默 */ }
}
const profiles = ref([])
const loading = ref(false)
const error = ref('')

function viewKline(q) {
  router.push({ path: '/quant', query: { pid: q.product_id } })
}

async function removeWatch(pid) {
  try {
    await api.delete(`/watchlist/${pid}`)
    await load()
  } catch { /* 下次操作同步 */ }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await api.get('/watchlist')
    watchlist.value = data
    if (data.length) {
      const { data: list } = await api.post('/quant/profiles', { ids: data.map((p) => p.product_id) })
      profiles.value = list
    } else {
      profiles.value = []
    }
  } catch {
    error.value = '画像加载失败，请刷新重试'
  } finally {
    loading.value = false
  }
}

onMounted(() => { load(); loadAlerts() })
</script>

<style scoped>
.mini.trade { background: var(--tint-blue, rgba(46,224,200,.12)); color: var(--c-teal, #2ee0c8); }
.ai-result { margin: 10px 0 4px; padding: 12px 14px; background: var(--bg-subtle, #161b22); border: 1px solid var(--c-teal, #2ee0c8); border-radius: 10px; }
.ai-result.error { border-color: var(--c-red, #e05a5a); }
.ai-result-text { font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.ai-result-src { font-size: 11px; color: var(--text-3, #8b949e); margin-top: 8px; }
.card { background: var(--bg-card); border-radius: 12px; padding: 22px; box-shadow: var(--shadow-card); }
.tip { color: var(--text-2); font-size: 13px; line-height: 1.8; margin: 8px 0 14px; }
.tip a { color: var(--c-blue); }
.empty { color: var(--text-3); font-size: 14px; padding: 8px 0; }
.error { color: var(--c-red); font-size: 13px; }
.profiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
</style>

<style scoped>
.ai-result { margin: 10px 0 4px; padding: 12px 14px; background: var(--bg-subtle, #161b22); border: 1px solid var(--c-teal, #2ee0c8); border-radius: 10px; }
.ai-result.error { border-color: var(--c-red, #e05a5a); }
.ai-result-text { font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.ai-result-src { font-size: 11px; color: var(--text-3, #8b949e); margin-top: 8px; }
.gtabs { display: flex; gap: 8px; margin-bottom: 14px; }
.gtabs button { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px;
  padding: 6px 16px; cursor: pointer; font-size: 13px; color: var(--text-2); }
.gtabs button.on { background: var(--btn-blue); border-color: var(--btn-blue); color: #fff; }
.w-item { display: flex; flex-direction: column; gap: 4px; }
.g-bar { display: flex; justify-content: space-between; align-items: center; padding: 0 4px; }
.g-tag { font-size: 11px; border-radius: 6px; padding: 2px 8px; background: var(--bg-subtle); color: var(--text-2); }
.g-tag.g-稳健 { background: var(--tint-green); color: var(--c-green); }
.g-tag.g-激进 { background: var(--tint-red); color: var(--c-red); }
.g-tag.g-观察 { background: var(--tint-blue); color: var(--c-blue); }
.g-sel { font-size: 12px; background: var(--bg-card); color: var(--text-2); border: 1px solid var(--border); border-radius: 6px; padding: 2px 6px; }
.alert-form { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; }
.sel { background: var(--bg-subtle); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; font-size: 13px; color: var(--text-1); }
.sel.price { width: 120px; }
.mini { background: var(--btn-blue); color: #fff; border: 0; border-radius: 8px; padding: 8px 16px; cursor: pointer; font-size: 13px; }
.mini.del { background: var(--bg-subtle); color: var(--text-2); padding: 4px 10px; }
.atable { width: 100%; border-collapse: collapse; font-size: 13px; }
.atable th { text-align: left; padding: 8px 10px; color: var(--text-3); border-bottom: 1px solid var(--border); font-weight: 500; }
.atable td { padding: 8px 10px; border-bottom: 1px dashed var(--border); }
.hit { color: var(--c-amber); font-weight: 600; }
.watch { color: var(--text-3); }
</style>

<style scoped>
.ai-result { margin: 10px 0 4px; padding: 12px 14px; background: var(--bg-subtle, #161b22); border: 1px solid var(--c-teal, #2ee0c8); border-radius: 10px; }
.ai-result.error { border-color: var(--c-red, #e05a5a); }
.ai-result-text { font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.ai-result-src { font-size: 11px; color: var(--text-3, #8b949e); margin-top: 8px; }
.wl-ai-btn { background: var(--btn-blue); color: #fff; border: 0; border-radius: 8px;
  padding: 5px 12px; font-size: 12px; cursor: pointer; margin-left: 12px; vertical-align: middle; }
.wl-ai-btn:hover { filter: brightness(1.12); transform: translateY(-1px); }
.wl-ai-btn:disabled { opacity: .6; }
.wl-ai-card { background: var(--bg-card); border-radius: 10px; padding: 14px 18px;
  box-shadow: var(--shadow-card); margin: 10px 0; }
.wl-ai-body { font-size: 13px; line-height: 1.8; white-space: pre-wrap; }
.wl-ai-src { font-size: 11px; color: var(--text-3); margin-top: 6px; }
</style>
