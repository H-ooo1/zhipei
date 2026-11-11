import { ref } from 'vue'

const saved = localStorage.getItem('theme') || 'light'
export const theme = ref(saved)

export function applyTheme(t) {
  document.documentElement.classList.toggle('dark', t === 'dark')
}

applyTheme(theme.value)

export function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
  localStorage.setItem('theme', theme.value)
  applyTheme(theme.value)
}
