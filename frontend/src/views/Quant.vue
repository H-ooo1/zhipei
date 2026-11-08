<template>
  <div class="quant-page">
    <div class="card">
      <h2>风险画像 · 按需加载</h2>
      <p class="tip">
        全 A 股 5590 只的画像不预计算——<b>搜索到的</b>或<b>加入自选的</b>标的才拉取真实历史行情计算指标。
        指标口径：年化收益 / 年化波动 / 最大回撤 / 夏普比率（近一年日线，前复权）。
      </p>

      <div class="search-row">
        <input v-model.trim="searchQ" maxlength="12"
               placeholder="🔍 输入代码或名称，如 600519 / 茅台 / 宁德时代" @keyup.enter="doSearch" />
        <button class="btn" :disabled="searchBusy" @click="doSearch">{{ searchBusy ? '搜索中…' : '搜索' }}</button>
      </div>
      <p v-if="searchError" class="error">{{ searchError }}</p>

      <div v-if="results.length" class="results">
        <p class="label">搜索结果（点击「查画像」按需计算）</p>
        <div v-for="p in results" :key="p.id" class="result-row">
          <span class="name">
            <b>{{ p.code }}</b> {{ p.name }}
            <span class="badge" :class="'r' + p.risk_level">{{ p.risk_label }}</span>
            <span v-if="p.curated" class="curated">精选</span>
          </span>
          <span class="ops">
            <span class="price">¥{{ p.latest_price }}</span>
            <button class="mini" @click="loadTempProfile(p.id)">查画像</button>
            <button class="mini star" :class="{ on: inWatchlist(p.id) }" @click="toggleWatchById(p.id, p)">
              {{ inWatchlist(p.id) ? '★ 已自选' : '☆ 加自选' }}
            </button>
          </span>
        </div>
      </div>
    </div>

    <div class="card">
      <h2>我的自选（{{ watchlist.length }}）</h2>
      <p class="tip">自选标的的画像自动加载（单次最多 30 只）；首次拉取历史行情约需十几秒，之后 1 小时内走缓存。</p>
      <p v-if="!watchlist.length" class="empty">自选为空。搜索标的并「☆ 加自选」后，画像会出现在这里。</p>
      <p v-else-if="wlLoading" class="empty">画像加载中…</p>
      <p v-else-if="wlError" class="error">{{ wlError }}</p>
      <div v-else class="profiles">
        <ProfileCard v-for="q in profiles" :key="q.product_id" :q="q"
                     :watching="true" @toggle="removeWatch(q.product_id)" />
      </div>
    </div>

    <ProfileCard v-for="q in tempProfiles" :key="'t' + q.product_id" :q="q"
                 :watching="inWatchlist(q.product_id)" @toggle="toggleWatchById(q.product_id)" />
  </div>
</template>

<script setup>
import { defineComponent, h, onMounted, ref } from 'vue'
import api from '../api'

// 单品画像卡片（页内复用的轻量组件）
const ProfileCard = defineComponent({
  name: 'ProfileCard',
  props: { q: { type: Object, required: true }, watching: Boolean },
  emits: ['toggle'],
  setup(props, { emit }) {
    const pct = (v) => (v * 100).toFixed(1) + '%'
    const sparkPoints = (arr, w, hh) => {
      const min = Math.min(...arr)
      const max = Math.max(...arr)
      const range = max - min || 1
      return arr.map((v, i) =>
        `${((i / (arr.length - 1)) * (w - 4) + 2).toFixed(1)},${(hh - 4 - ((v - min) / range) * (hh - 8)).toFixed(1)}`
      ).join(' ')
    }
    return () => h('div', { class: 'profile' }, [
      h('div', { class: 'p-head' }, [
        h('div', null, [
          h('b', null, `${props.q.code} ${props.q.name}`),
          h('span', { class: `badge r${props.q.risk_label[1]}` }, props.q.risk_label),
        ]),
        h('button', {
          class: ['mini', 'star', { on: props.watching }],
          onClick: () => emit('toggle'),
        }, props.watching ? '★ 移出自选' : '☆ 加自选'),
      ]),
      props.q.spark && props.q.spark.length > 1
        ? h('svg', { width: '100%', height: 56, preserveAspectRatio: 'none', viewBox: '0 0 300 56' }, [
            h('polyline', {
              points: sparkPoints(props.q.spark, 300, 56),
              fill: 'none',
              stroke: props.q.spark[props.q.spark.length - 1] >= props.q.spark[0] ? '#d9534f' : '#21a05a',
              'stroke-width': 2,
            }),
          ])
        : null,
      h('div', { class: 'grid4' }, [
        ['年化收益', pct(props.q.annual_return), props.q.annual_return >= 0 ? 'up' : 'down'],
        ['年化波动', pct(props.q.annual_vol), ''],
        ['最大回撤', '-' + pct(props.q.max_drawdown), 'down'],
        ['夏普比率', String(props.q.sharpe), props.q.sharpe >= 1 ? 'up' : 'flat'],
      ].map(([k, v, cls]) => h('div', null, [
        h('p', { class: 'k' }, k),
        h('p', { class: ['v', cls] }, v),
      ]))),
      h('p', { class: 'src' }, '数据源：' + (props.q.data_source.startsWith('akshare') ? '真实历史行情' : '模拟行情（源不可用已降级）')),
    ])
  },
})

const searchQ = ref('')
const results = ref([])
const searchError = ref('')
const searchBusy = ref(false)
const watchlist = ref([])
const profiles = ref([])
const wlLoading = ref(false)
const wlError = ref('')
const tempProfiles = ref([])

function inWatchlist(pid) {
  return watchlist.value.some((p) => p.product_id === pid)
}

async function doSearch() {
  if (!searchQ.value) return
  searchBusy.value = true
  searchError.value = ''
  try {
    const { data } = await api.get('/products', { params: { search: searchQ.value, limit: 30 } })
    results.value = data
    if (!data.length) searchError.value = '没有匹配的标的，换个关键词试试'
  } catch {
    searchError.value = '搜索失败，请重试'
  } finally {
    searchBusy.value = false
  }
}

async function loadTempProfile(pid) {
  try {
    const { data } = await api.get(`/quant/profile/${pid}`)
    tempProfiles.value = [data, ...tempProfiles.value.filter((x) => x.product_id !== pid)].slice(0, 6)
  } catch {
    searchError.value = '画像加载失败，请重试'
  }
}

async function loadWatchlist() {
  const { data } = await api.get('/watchlist')
  watchlist.value = data
  if (data.length) {
    wlLoading.value = true
    wlError.value = ''
    try {
      const { data: list } = await api.post('/quant/profiles', { ids: data.map((p) => p.product_id) })
      profiles.value = list
    } catch {
      wlError.value = '画像加载失败，请刷新重试'
    } finally {
      wlLoading.value = false
    }
  } else {
    profiles.value = []
  }
}

async function toggleWatchById(pid) {
  try {
    if (inWatchlist(pid)) {
      await api.delete(`/watchlist/${pid}`)
    } else {
      await api.post(`/watchlist/${pid}`)
    }
    await loadWatchlist()
  } catch {
    /* 自选操作失败静默，下次操作会同步 */
  }
}

function removeWatch(pid) {
  toggleWatchById(pid)
}

onMounted(loadWatchlist)
</script>

<style scoped>
.quant-page { display: grid; gap: 16px; }
.card { background: #fff; border-radius: 12px; padding: 22px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.tip { color: #5e6d82; font-size: 13px; line-height: 1.8; margin: 8px 0 14px; }
.search-row { display: flex; gap: 10px; }
.search-row input { flex: 1; padding: 10px 14px; border: 1px solid #dcdfe6; border-radius: 8px; box-sizing: border-box; }
.btn { background: #1a56db; color: #fff; border: 0; padding: 10px 26px; border-radius: 8px; cursor: pointer; }
.btn:disabled { background: #5a7fd6; }
.error { color: #d33; font-size: 13px; margin-top: 10px; }
.label { font-size: 12px; color: #8492a6; margin: 14px 0 6px; }
.results { display: grid; gap: 6px; }
.result-row { display: flex; justify-content: space-between; align-items: center; border: 1px solid #eef1f5; border-radius: 8px; padding: 8px 12px; }
.name b { margin-right: 4px; }
.badge { font-size: 11px; padding: 1px 8px; border-radius: 8px; margin-left: 6px; font-weight: 600; }
.badge.r1 { background: #eef8f0; color: #237a48; }
.badge.r2 { background: #e8f4fb; color: #1677a3; }
.badge.r3 { background: #e8f0fe; color: #1a56db; }
.badge.r4 { background: #fdf6ec; color: #b8860b; }
.badge.r5 { background: #fef0f0; color: #d9534f; }
.curated { font-size: 11px; color: #1a56db; background: #e8f0fe; border-radius: 8px; padding: 1px 6px; margin-left: 4px; }
.ops { display: flex; align-items: center; gap: 10px; }
.price { font-size: 13px; color: #5e6d82; }
.mini { border: 1px solid #dcdfe6; background: #fff; border-radius: 8px; padding: 4px 12px; cursor: pointer; font-size: 12px; color: #5e6d82; }
.mini.star.on { background: #fdf6ec; border-color: #ecd9b0; color: #b8860b; }
.empty { color: #8492a6; font-size: 14px; padding: 10px 0; }
.profiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
.profile { border: 1px solid #eef1f5; border-radius: 10px; padding: 14px; }
.p-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
.grid4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 8px; }
.grid4 .k { font-size: 11px; color: #8492a6; }
.grid4 .v { font-size: 15px; font-weight: 700; margin-top: 2px; }
.up { color: #d9534f; }
.down { color: #21a05a; }
.flat { color: #8492a6; }
.src { font-size: 11px; color: #8492a6; margin-top: 10px; }
</style>
