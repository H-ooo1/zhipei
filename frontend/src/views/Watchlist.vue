<template>
  <div>
    <div class="card">
      <h2>我的自选（{{ watchlist.length }}）</h2>
      <p class="tip">
        自选标的的风险画像自动加载（单次最多 30 只）；点「K线」查看蜡烛图、盘口与资金流向。
        在「<RouterLink to="/quant">风险画像</RouterLink>」页搜索标的并加自选。
      </p>
      <p v-if="!watchlist.length" class="empty">自选为空。去「风险画像」页搜索标的并「☆ 加自选」。</p>
      <p v-else-if="loading" class="empty">画像加载中…</p>
      <p v-else-if="error" class="error">{{ error }}</p>
      <div v-else class="profiles">
        <ProfileCard v-for="q in profiles" :key="q.product_id" :q="q"
                     :watching="true" :show-kline="true"
                     @toggle="removeWatch(q.product_id)" @kline="viewKline(q)" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import api from '../api'
import ProfileCard from '../components/ProfileCard.vue'

const router = useRouter()
const watchlist = ref([])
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

onMounted(load)
</script>

<style scoped>
.card { background: var(--bg-card); border-radius: 12px; padding: 22px; box-shadow: var(--shadow-card); }
.tip { color: var(--text-2); font-size: 13px; line-height: 1.8; margin: 8px 0 14px; }
.tip a { color: var(--c-blue); }
.empty { color: var(--text-3); font-size: 14px; padding: 8px 0; }
.error { color: #d33; font-size: 13px; }
.profiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
</style>
