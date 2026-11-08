<template>
  <div class="grid">
    <div class="card">
      <h2>待人工复核队列</h2>
      <p class="tip">超风险两级被拦截的订单在此人工处置：放行或维持拦截，全程留痕。</p>
      <p v-if="!queue.length" class="empty">队列为空，暂无待复核订单。</p>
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

onMounted(load)
</script>

<style scoped>
.grid { display: grid; gap: 20px; }
.card { background: #fff; border-radius: 12px; padding: 28px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
h2 { margin-bottom: 6px; }
.tip { color: #5e6d82; font-size: 13px; margin-bottom: 16px; }
.empty { color: #8492a6; font-size: 14px; padding: 12px 0; }
.queue-item { border: 1px solid #e4e8ef; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; }
.head { font-size: 14px; margin-bottom: 6px; }
.tag { margin-left: 8px; font-size: 12px; background: #fdf6ec; color: #b8860b; border-radius: 8px; padding: 2px 8px; }
.reason { font-size: 13px; color: #5e6d82; }
.ai { font-size: 13px; color: #1a56db; margin-top: 4px; }
.actions { display: flex; gap: 10px; margin-top: 10px; }
.actions input { flex: 1; padding: 7px 10px; border: 1px solid #dcdfe6; border-radius: 8px; }
.actions button { border: 0; color: #fff; padding: 7px 18px; border-radius: 8px; cursor: pointer; }
.ok { background: #21a05a; }
.no { background: #d9534f; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #eef1f5; }
th { color: #5e6d82; font-weight: 600; }
.decision.allow { color: #21a05a; }
.decision.warn { color: #b8860b; }
.decision.block { color: #d9534f; font-weight: 600; }
.action { font-size: 12px; padding: 2px 8px; border-radius: 8px; background: #eef2fb; color: #1a56db; }
.a-review { background: #fdf6ec; color: #b8860b; }
.a-sell { background: #fef0f0; color: #d9534f; }
.detail { color: #8492a6; font-size: 12px; max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
