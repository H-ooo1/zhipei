<template>
  <section class="hero card">
    <h1>智配 · 投资者风险适配与模拟交易系统</h1>
    <p>先测评，后交易：每一笔模拟买入都会经过适当性检查，超配拦截、留痕可查。</p>
    <RouterLink class="btn" to="/assessment">开始风险测评</RouterLink>
  </section>
</template>

<script setup>
import { RouterLink } from 'vue-router'
</script>

<style scoped>
.card { background: #fff; border-radius: 12px; padding: 32px; box-shadow: 0 1px 4px rgba(0,0,0,.06); }
.hero h1 { font-size: 24px; margin-bottom: 12px; }
.hero p { color: #5e6d82; margin-bottom: 20px; }
.btn { display: inline-block; background: #1a56db; color: #fff; padding: 10px 24px; border-radius: 8px; text-decoration: none; }
</style>
