<template>
  <header class="nav">
    <span class="logo">智配</span>
    <nav>
      <RouterLink to="/">首页</RouterLink>
      <RouterLink to="/market">行情</RouterLink>
      <RouterLink to="/assessment">风险测评</RouterLink>
      <RouterLink to="/trade">模拟交易</RouterLink>
      <RouterLink to="/positions">我的持仓</RouterLink>
      <RouterLink to="/quant">风险画像</RouterLink>
      <RouterLink to="/watchlist">自选</RouterLink>
      <RouterLink to="/ai">问AI</RouterLink>
      <RouterLink v-if="user?.is_reviewer" to="/admin">管理端</RouterLink>
    </nav>
    <span class="spacer"></span>
    <button class="theme-btn" :title="theme === 'dark' ? '切换浅色' : '切换深色'" @click="toggleTheme">
      {{ theme === 'dark' ? '☀️' : '🌙' }}
    </button>
    <span v-if="user" class="user">
      {{ user.nickname || user.username }}
      <a href="#" @click.prevent="logout">退出</a>
    </span>
    <RouterLink v-else to="/login" class="login-link">登录</RouterLink>
  </header>
  <main class="page">
    <RouterView />
  </main>
</template>

<script setup>
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { ref } from 'vue'
import { clearSession, getStoredUser } from './api'
import { theme, toggleTheme } from './theme'

const router = useRouter()
const user = ref(getStoredUser())
// 监听登录成功后的跳转，刷新导航栏状态
router.afterEach(() => { user.value = getStoredUser() })

function logout() {
  clearSession()
  user.value = null
  router.push('/login')
}
</script>

<style>
* { margin: 0; box-sizing: border-box; }
body { font-family: 'Microsoft YaHei', system-ui, sans-serif; background: var(--bg-page); color: var(--text-1); }
.nav { display: flex; align-items: center; gap: 24px; padding: 14px 32px; background: var(--btn-blue); color: #fff; }
.nav .logo { font-size: 20px; font-weight: 700; }
.nav nav { display: flex; gap: 16px; }
.nav a { color: rgba(255,255,255,.85); text-decoration: none; font-size: 14px; }
.nav a.router-link-active { color: #fff; font-weight: 600; }
.spacer { flex: 1; }
.user { font-size: 14px; }
.user a { color: rgba(255,255,255,.85); margin-left: 8px; }
.login-link { font-size: 14px; }
.page { max-width: 1080px; margin: 24px auto; padding: 0 16px; }
</style>
