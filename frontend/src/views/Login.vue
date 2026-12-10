<template>
  <div class="card">
    <h2>{{ mode === 'login' ? '登录' : '注册' }}</h2>
    <p class="tip">仅用于课程演示系统，不涉及任何真实资金。</p>

    <label>用户名（3-50 字符）</label>
    <input v-model.trim="username" maxlength="50" placeholder="用户名" @keyup.enter="submit" />
    <label>密码（至少 6 位）</label>
    <input v-model="password" type="password" maxlength="64" placeholder="密码" @keyup.enter="submit" />

    <p v-if="error" class="error">{{ error }}</p>
    <button class="btn" :disabled="!valid || busy" @click="submit">
      {{ busy ? '请稍候…' : mode === 'login' ? '登录' : '注册并登录' }}
    </button>
    <p class="switch">
      {{ mode === 'login' ? '还没有账号？' : '已有账号？' }}
      <a href="#" @click.prevent="toggle">{{ mode === 'login' ? '去注册' : '去登录' }}</a>
    </p>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api, { saveSession } from '../api'

const router = useRouter()
const route = useRoute()
const mode = ref('login')
const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

const valid = computed(() => username.value.length >= 3 && password.value.length >= 6)

function toggle() {
  mode.value = mode.value === 'login' ? 'register' : 'login'
  error.value = ''
}

async function submit() {
  if (!valid.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const url = mode.value === 'login' ? '/auth/login' : '/auth/register'
    const { data } = await api.post(url, {
      username: username.value,
      password: password.value,
    })
    saveSession(data)
    // 支持守卫带回的原页（被拦截后登录回来）；无 redirect 时管理员直达管理端，普通用户回首页
    const redirect = route.query.redirect
    if (redirect && String(redirect).startsWith('/')) {
      router.push(String(redirect))
    } else if (data.is_reviewer) {
      router.push('/admin')
    } else {
      router.push('/')
    }
  } catch (e) {
    error.value = e.response?.data?.detail || '网络异常，请重试'
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.card { background: var(--bg-card); border-radius: 12px; padding: 32px; max-width: 420px; margin: 40px auto; box-shadow: var(--shadow-card); }
.tip { color: var(--text-2); font-size: 13px; margin: 8px 0 16px; }
label { display: block; font-size: 13px; color: var(--text-2); margin: 12px 0 4px; }
input { width: 100%; padding: 10px 12px; border: 1px solid var(--border-strong); border-radius: 8px; box-sizing: border-box; }
.btn { margin-top: 20px; width: 100%; background: var(--btn-blue); color: #fff; border: 0; padding: 11px; border-radius: 8px; cursor: pointer; font-size: 15px; }
.btn:disabled { background: var(--text-3); cursor: not-allowed; }
.error { color: #d33; font-size: 13px; margin-top: 12px; }
.switch { margin-top: 16px; font-size: 13px; color: var(--text-2); }
.switch a { color: var(--c-blue); }
</style>
