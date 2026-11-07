<template>
  <header class="nav">
    <span class="logo">智配</span>
    <nav>
      <RouterLink to="/">首页</RouterLink>
      <RouterLink to="/assessment">风险测评</RouterLink>
      <RouterLink to="/trade">模拟交易</RouterLink>
    </nav>
  </header>
  <main class="page">
    <RouterView />
  </main>
</template>

<script setup>
import { RouterLink, RouterView } from 'vue-router'
</script>

<style>
* { margin: 0; box-sizing: border-box; }
body { font-family: 'Microsoft YaHei', system-ui, sans-serif; background: #f5f7fa; color: #1f2d3d; }
.nav { display: flex; align-items: center; gap: 24px; padding: 14px 32px; background: #1a56db; color: #fff; }
.nav .logo { font-size: 20px; font-weight: 700; }
.nav nav { display: flex; gap: 16px; }
.nav a { color: rgba(255,255,255,.85); text-decoration: none; font-size: 14px; }
.nav a.router-link-active { color: #fff; font-weight: 600; }
.page { max-width: 1080px; margin: 24px auto; padding: 0 16px; }
</style>
