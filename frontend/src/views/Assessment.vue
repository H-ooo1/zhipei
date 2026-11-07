<template>
  <div class="card">
    <h2>风险测评问卷</h2>
    <p class="tip">共 5 题，每题 20 分。仅用于课程演示，结果只影响模拟盘。</p>

    <div v-for="(q, i) in questions" :key="i" class="q">
      <p class="q-title">{{ i + 1 }}. {{ q.title }}</p>
      <label v-for="(opt, j) in q.options" :key="j">
        <input type="radio" :name="'q' + i" :value="j + 1" v-model="answers[i]" />
        {{ opt }}
      </label>
    </div>

    <button class="btn" :disabled="!complete" @click="submit">提交测评</button>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="result" class="result">
      测评结果：<b>{{ result.risk_label }}</b>（等级 {{ result.risk_level }}，得分 {{ score }}）
    </p>
    <p v-if="modelResult" class="model-line">
      🤖 AI 模型预测等级：<b>{{ modelResult.risk_label }}</b>
      <span v-if="modelResult.model_level !== result.risk_level" class="model-diff">
        （与问卷结果存在偏差，交易时将以模型修正后等级为准）
      </span>
      <span v-else>（与问卷结果一致）</span>
    </p>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import api from '../api'


const questions = [
  { title: '您的投资经验是？', options: ['没有经验', '买过货基/存款', '买过债券基金', '买过股票/混合基金', '有多年股票投资经验'] },
  { title: '一笔资金可承受的最大亏损是？', options: ['不能亏', '5%以内', '10%左右', '20%左右', '30%以上也能接受'] },
  { title: '投资资金预计使用期限？', options: ['1年内要用', '1-2年', '2-3年', '3-5年', '5年以上'] },
  { title: '您偏好哪类收益预期？', options: ['略高于存款', '年化3-5%', '年化5-10%', '年化10-20%', '越高越好，能承受波动'] },
  { title: '市场短期下跌20%，您会？', options: ['全部卖出', '卖出一半', '按兵不动', '小幅加仓', '大举加仓'] },
]

const answers = reactive({})
const result = ref(null)
const modelResult = ref(null)
const error = ref('')

// 每题 4-20 分（选项1-5 × 4），总分 20-100，与后端 score_to_level 映射对齐
const score = computed(() =>
  Object.values(answers).reduce((s, v) => s + v * 4, 0),
)
const complete = computed(() => Object.keys(answers).length === questions.length)

async function submit() {
  error.value = ''
  modelResult.value = null
  try {
    const { data } = await api.post('/assessment', {
      answers: { ...answers },
      score: score.value,
    })
    result.value = data
  } catch (e) {
    error.value = e.response?.data?.detail
      ? (typeof e.response.data.detail === 'string' ? e.response.data.detail : '提交参数有误，请检查作答')
      : '网络异常，请重试'
    return
  }
  // AI 模型预测（增强项）：失败静默，不影响问卷结果
  try {
    const { data: pred } = await api.post('/model/predict', { answers: { ...answers } })
    modelResult.value = pred.available ? pred : null
  } catch {
    modelResult.value = null
  }
}
</script>

<style scoped>
.card { background: #fff; border-radius: 12px; padding: 32px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; margin: 8px 0 16px; }
.q { margin-bottom: 16px; }
.q-title { font-weight: 600; margin-bottom: 6px; }
.q label { display: block; padding: 4px 0; font-size: 14px; cursor: pointer; }
.btn { background: #1a56db; color: #fff; border: 0; padding: 10px 28px; border-radius: 8px; cursor: pointer; }
.btn:disabled { background: #b6c6e8; cursor: not-allowed; }
.result { margin-top: 16px; color: #0a7d43; }
.error { margin-top: 12px; color: #d33; font-size: 13px; }
.model-line { margin-top: 10px; font-size: 14px; color: #1a56db; }
.model-diff { color: #b8860b; font-size: 13px; }
</style>
