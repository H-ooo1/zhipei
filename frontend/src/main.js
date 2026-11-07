import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import Home from './views/Home.vue'
import Assessment from './views/Assessment.vue'
import Trade from './views/Trade.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Home },
    { path: '/assessment', component: Assessment },
    { path: '/trade', component: Trade },
  ],
})

createApp(App).use(router).mount('#app')
