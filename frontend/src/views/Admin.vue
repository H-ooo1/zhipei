<template>
  <div class="grid">
    <div class="card">
      <h2>待人工复核队列 <span class="count">（{{ queue.length }} 条）</span></h2>
      <p class="tip">超风险两级被拦截的订单在此人工处置：放行或维持拦截，全程留痕。<b>放行 ≠ 自动成交</b>——放行仅恢复该用户的下单资格，用户需重新提交订单（走完整适配流程）才会成交。</p>
      <p v-if="!queue.length" class="empty">队列为空，暂无待复核订单。</p>
      <div class="queue-scroll">
      <div v-for="item in queue" :key="item.task_id" class="queue-item">
        <p class="head">
          <b>{{ item.username }}</b> 买入 <b>{{ item.product }}</b>
          <span class="tag">{{ item.user_risk }} vs {{ item.product_risk }}</span>
        </p>
        <p class="reason">{{ item.reason }}</p>
        <p v-if="item.ai_explanation" class="ai">🤖 {{ item.ai_explanation }}</p>
        <div class="actions">
          <input v-model="notes[item.task_id]" placeholder="复核意见（可空）" />
          <button class="ok" @click="decide(item, 'approved')">放行</button>
          <button class="no" @click="decide(item, 'rejected')">维持拦截</button>
        </div>
      </div>
      </div>
    </div>

    <div class="card">
      <h2>适配检查审计（最近 50 条）</h2>
      <p class="tip">每一笔交易的判定快照：等级、规则、AI 解释原文、处置结果，可回放。</p>
      <table>
        <thead>
          <tr>
            <th>时间</th><th>用户</th><th>产品</th><th>匹配</th>
            <th>判定</th><th>规则</th><th>订单</th><th>复核</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in checks" :key="c.check_id">
            <td>{{ (c.created_at || '').slice(5, 16).replace('T', ' ') }}</td>
            <td>{{ c.username }}</td>
            <td>{{ c.product }}</td>
            <td>{{ c.user_risk }} / {{ c.product_risk }}</td>
            <td><span class="decision" :class="c.decision">{{ decisionText[c.decision] }}</span></td>
            <td>{{ c.rule_id }}</td>
            <td>{{ statusText[c.order_status] || c.order_status }}</td>
            <td>{{ c.review_status ? statusText[c.review_status] : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h2>班级总览（匿名化）</h2>
      <p class="tip">全班学员的总资产/收益/风险匹配率统计——教学视角的群体画像。</p>
      <div v-if="cls.summary" class="cls-sum">
        学员 {{ cls.summary.count }} 人 ｜ 平均收益 {{ cls.summary.avg_pnl_pct }}% ｜ 适配检查 {{ cls.summary.total_checks }} 次 ｜ 拦截 {{ cls.summary.total_blocks }} 次
      </div>
      <table v-if="cls.students.length">
        <thead>
          <tr><th>学员</th><th>总资产</th><th>盈亏</th><th>收益率</th><th>持仓</th><th>交易</th><th>适配检查</th><th>被拦截</th><th>匹配率</th></tr>
        </thead>
        <tbody>
          <tr v-for="st in cls.students" :key="st.user">
            <td>{{ st.user }}</td>
            <td>¥{{ fmtN2(st.total_assets) }}</td>
            <td :class="st.pnl >= 0 ? 'up' : 'down'">{{ st.pnl >= 0 ? '+' : '' }}¥{{ fmtN2(st.pnl) }}</td>
            <td :class="st.pnl >= 0 ? 'up' : 'down'">{{ st.pnl_pct }}%</td>
            <td>{{ st.holdings }}</td>
            <td>{{ st.trades }}</td>
            <td>{{ st.checks }}</td>
            <td>{{ st.blocks }}</td>
            <td>{{ st.match_rate != null ? st.match_rate + '%' : '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="empty">暂无学员数据。</p>
    </div>

    <div class="card">
      <h2>数据运维</h2>
      <p class="tip">K线历史全池落库：所有标的的日K存入本地 MySQL，之后 K 线读取走本地库（0 外部请求）。每天收盘后系统自动增量同步当日数据，无需重复手动操作。</p>
      <div class="ops-row">
        <div class="ops-row2">
          <button class="ops" :disabled="sync.running" @click="startSync">
            {{ sync.running ? '落库进行中…' : '🚀 启动全池K线落库' }}
          </button>
          <button v-if="sync.running" class="ops stop" @click="stopSync">⏹ 中止落库</button>
        </div>
        <div v-if="sync.total" class="progress">
          <div class="bar"><div class="bar-in" :style="{ width: (sync.done / sync.total * 100) + '%' }"></div></div>
          <span class="ptext">{{ sync.done }} / {{ sync.total }} 标的（失败 {{ sync.failed.length }}）</span>
        </div>
        <span v-else class="muted">备用按钮：日常无需操作（每天收盘自动增量同步）。仅手动重跑时使用，全池约 1.5~2 小时（断点续传，可随时关闭页面）。</span>
      </div>
    </div>

    <div class="card">
      <h2>审计日志（最近 100 条）</h2>
      <p class="tip">全部用户的关键动作流水：注册、登录、测评、下单、卖出、复核。</p>
      <table>
        <thead>
          <tr><th>时间</th><th>用户</th><th>动作</th><th>明细</th></tr>
        </thead>
        <tbody>
          <tr v-for="l in logs" :key="l.log_id">
            <td>{{ (l.created_at || '').slice(5, 16).replace('T', ' ') }}</td>
            <td>{{ l.username }}</td>
            <td><span class="action" :class="'a-' + l.action">{{ actionText[l.action] || l.action }}</span></td>
            <td class="detail">{{ JSON.stringify(l.detail) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { fmtN as fmtN2 } from '../utils/format.js'
import { onMounted, reactive, ref } from 'vue'
import api from '../api'

const decisionText = { allow: '放行', warn: '警示', block: '拦截' }
const statusText = {
  accepted: '已接受', pending_review: '待复核', filled: '已成交',
  blocked: '已拦截', rejected: '已拒绝', pending: '待处理', approved: '已放行',
}

const queue = ref([])
const checks = ref([])
const logs = ref([])
const notes = reactive({})
const cls = reactive({ students: [], summary: null })



async function loadClass() {
  try {
    const { data } = await api.get('/admin/class-overview')
    if (data.available) {
      cls.students = data.students
      cls.summary = data.summary
    }
  } catch { /* 静默 */ }
}
const sync = reactive({ running: false, done: 0, total: 0, failed: [] })

let pollTimer = null

async function refreshSync() {
  try {
    const { data } = await api.get('/admin/sync-kline-progress')
    if (data && data.total) {
      Object.assign(sync, { running: data.running, done: data.done, total: data.total, failed: data.failed || [] })
      if (data.running && !pollTimer) pollTimer = setInterval(refreshSync, 5000)
      if (!data.running && pollTimer) { clearInterval(pollTimer); pollTimer = null }
    }
  } catch { /* 静默 */ }
}

async function stopSync() {
  try {
    await api.post('/admin/sync-kline-stop')
    refreshSync()
  } catch { /* 静默 */ }
}

async function startSync() {
  if (sync.running) return
  try {
    await api.post('/admin/sync-kline-history')
    sync.running = true
    pollTimer = setInterval(refreshSync, 5000)
    refreshSync()
  } catch { /* 静默 */ }
}

const actionText = {
  register: '注册', login: '登录', submit_assessment: '风险测评',
  place_order: '买入', sell: '卖出', review: '人工复核',
}

async function load() {
  const [q, c, l] = await Promise.all([
    api.get('/admin/review-queue'),
    api.get('/admin/checks'),
    api.get('/admin/audit-logs'),
  ])
  queue.value = q.data
  checks.value = c.data
  logs.value = l.data
}

async function decide(item, decision) {
  await api.post(`/admin/review-tasks/${item.task_id}/decision`, {
    decision,
    note: notes[item.task_id] || '',
  })
  await load()
}

onMounted(() => { load(); refreshSync(); loadClass() })
</script>

<style scoped>
.grid { display: grid; gap: 20px; }
.card { background: var(--bg-card); border-radius: 12px; padding: 20px; box-shadow: var(--shadow-card); }
h2 { margin-bottom: 6px; }
.tip { color: var(--text-2); font-size: 13px; margin-bottom: 16px; }
.empty { color: var(--text-3); font-size: 14px; padding: 12px 0; }
.queue-item { border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }
.head { font-size: 14px; margin-bottom: 6px; }
.tag { margin-left: 8px; font-size: 12px; background: var(--tint-amber); color: var(--c-amber); border-radius: 8px; padding: 2px 8px; }
.reason { font-size: 13px; color: var(--text-2); }
.ai { font-size: 13px; color: var(--c-blue); margin-top: 4px; }
.actions { display: flex; gap: 10px; margin-top: 10px; }
.actions input { flex: 1; padding: 7px 10px; border: 1px solid var(--border-strong); border-radius: 8px; }
.actions button { border: 0; color: #fff; padding: 7px 18px; border-radius: 8px; cursor: pointer; }
.ok { background: var(--c-green); }
.no { background: var(--c-red); }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
th { color: var(--text-2); font-weight: 600; }
.decision.allow { color: var(--c-green); }
.decision.warn { color: var(--c-amber); }
.decision.block { color: var(--c-red); font-weight: 600; }
.action { font-size: 12px; padding: 2px 8px; border-radius: 8px; background: #eef2fb; color: var(--c-blue); }
.a-review { background: var(--tint-amber); color: var(--c-amber); }
.a-sell { background: var(--tint-red); color: var(--c-red); }
.detail { color: var(--text-3); font-size: 12px; max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>

<style scoped>
.ops-row { display: flex; flex-direction: column; gap: 10px; }
.ops { background: var(--btn-blue); color: #fff; border: 0; border-radius: 8px;
  padding: 10px 22px; font-size: 14px; font-weight: 600; cursor: pointer; width: fit-content; }
.ops:disabled { opacity: .6; cursor: not-allowed; }
.ops-row2 { display: flex; gap: 10px; }
.ops.stop { background: var(--c-red); }
.progress { display: flex; align-items: center; gap: 14px; }
.bar { flex: 1; max-width: 420px; height: 10px; background: var(--bg-subtle); border-radius: 5px; overflow: hidden; }
.bar-in { height: 100%; background: var(--c-blue); transition: width .4s; }
.ptext { font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.muted { font-size: 12px; color: var(--text-3); }
</style>

<style scoped>
.queue-scroll { max-height: 430px; overflow-y: auto; padding-right: 6px; }
.count { font-size: 13px; color: var(--text-3); font-weight: 400; }
</style>

<style scoped>
.cls-sum { font-size: 13px; color: var(--text-2); margin-bottom: 10px; }
.up { color: var(--c-red); }
.down { color: var(--c-green); }
</style>
