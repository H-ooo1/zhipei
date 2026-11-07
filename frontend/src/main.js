import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import Home from './views/Home.vue'
import Assessment from './views/Assessment.vue'
import Trade from './views/Trade.vue'
import Login from './views/Login.vue'
import { getToken } from './api'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Home },
    { path: '/login', component: Login },
    { path: '/assessment', component: Assessment, meta: { auth: true } },
    { path: '/trade', component: Trade, meta: { auth: true } },
  ],
})

// 路由守卫：未登录跳登录页
router.beforeEach((to) => {
  if (to.meta.auth && !getToken()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
})

createApp(App).use(router).mount('#app')
