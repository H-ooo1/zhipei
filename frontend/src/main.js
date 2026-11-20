import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import './theme.css'
import App from './App.vue'
import Home from './views/Home.vue'
import Assessment from './views/Assessment.vue'
import Trade from './views/Trade.vue'
import Login from './views/Login.vue'
import Admin from './views/Admin.vue'
import History from './views/History.vue'
import DailyReport from './views/DailyReport.vue'
import Positions from './views/Positions.vue'
import Quant from './views/Quant.vue'
import Market from './views/Market.vue'
import Watchlist from './views/Watchlist.vue'
import Ai from './views/Ai.vue'
import { getToken, getStoredUser } from './api'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Home },
    { path: '/login', component: Login },
    { path: '/assessment', component: Assessment, meta: { auth: true } },
    { path: '/trade', component: Trade, meta: { auth: true } },
    { path: '/positions', component: Positions, meta: { auth: true } },
    { path: '/quant', component: Quant, meta: { auth: true } },
    { path: '/market', component: Market },
    { path: '/history', component: History, meta: { auth: true } },
    { path: '/watchlist', component: Watchlist, meta: { auth: true } },
    { path: '/daily', component: DailyReport },
    { path: '/ai', component: Ai, meta: { auth: true } },
    { path: '/admin', component: Admin, meta: { auth: true, admin: true } },
  ],
})

// 路由守卫：未登录跳登录页；管理页还需复核员身份
router.beforeEach((to) => {
  if (to.meta.auth && !getToken()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (to.meta.admin) {
    const user = getStoredUser()
    if (!user?.is_reviewer) return { path: '/' }
  }
})

createApp(App).use(router).mount('#app')
