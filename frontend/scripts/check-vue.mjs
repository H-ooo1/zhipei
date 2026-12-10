// Vue 模板标识符静态检查：模板使用的根标识符必须存在于 script setup 定义/导入中
import { readFileSync, readdirSync, statSync } from 'fs'
import { join } from 'path'

import { dirname } from 'path'
const srcDir = join(dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Z]:)/, '')), '..', 'src')

// 白名单：Vue 内建（$event/$emit 等）、v-for 局部变量、模板级 HTML/SVG 属性、浏览器全局
const WHITELIST = new Set([
  'active', 'background', 'color', 'width', 'height', 'style', 'class', 'id', 'type', 'value',
  'on', 'mi', 'location', 'j', 'i', 'k', 'key', 'item', 'index', 'row', 'col', 'flag',
])
function isWhitelisted(name) {
  return name.startsWith('$') || WHITELIST.has(name)
}
function walk(dir) {
  let out = []
  for (const f of readdirSync(dir)) {
    const p = join(dir, f)
    if (statSync(p).isDirectory()) out.push(...walk(p))
    else if (f.endsWith('.vue')) out.push(p)
  }
  return out
}

const files = walk(srcDir)
let issues = 0
for (const f of files) {
  const src = readFileSync(f, 'utf-8')
  const tmplMatch = src.match(/<template>([\s\S]*)<\/template>\s*<script/)
  const scriptMatch = src.match(/<script setup>([\s\S]*?)<\/script>/)
  if (!tmplMatch || !scriptMatch) continue
  const tmpl = tmplMatch[1], script = scriptMatch[1]

  const defined = new Set()
  for (const m of script.matchAll(/(?:const|let|var|function)\s+([A-Za-z_$][\w$]*)/g)) defined.add(m[1])
  for (const m of script.matchAll(/import\s*\{([^}]+)\}\s*from/g))
    for (const x of m[1].split(',')) defined.add(x.trim().split(/\s+as\s+/).pop().trim())
  for (const m of script.matchAll(/import\s+([A-Za-z_$][\w$]*)\s+from/g)) defined.add(m[1])
    // defineProps 对象键名解析（多行/单行，非贪婪到第一个平衡括号近似）
  for (const m of script.matchAll(/defineProps\s*\(\s*\{([\s\S]*?)\}\s*\)/g)) {
    const body = m[1]
    for (const line of body.split('\n')) {
      const km = line.match(/^\s*(\w+)\s*:/)
      if (km) defined.add(km[1])
    }
  }
  // defineEmits([...]) 的字符串事件名不进模板变量，跳过
  // 解构赋值 const { a, b } = ... 支持
  for (const m of script.matchAll(/const\s*\{([^}]+)\}\s*=\s*(?!require)/g))
    for (const x of m[1].split(','))
      defined.add(x.trim().split(/\s+as\s+/).pop().trim())
defined.add('$route'); defined.add('$router'); defined.add('$emit')

  const exprs = []
  for (const m of tmpl.matchAll(/\{\{([^}]+)\}\}/g)) exprs.push(m[1])
  for (const m of tmpl.matchAll(/(?:v-if|v-else-if|v-for|v-show|:[\w-]+|@[\w.]+)="([^"]+)"/g)) exprs.push(m[1])

  for (const raw of exprs) {
    const e = raw.replace(/'[^']*'/g, "''").replace(/"[^"]*"/g, '""')
    for (const m of e.matchAll(/(?<![\w.$'"])([A-Za-z_$][\w$]*)/g)) {
      const id = m[1]
      if (['true','false','null','undefined','Math','Date','Number','String','JSON','Object','Array','Boolean','parseInt','parseFloat','isNaN','new','typeof','in','of','item','p','c','r','s','st','b','x','m','q','t','row','hp','u','prod','name','key','i','idx','tab','tag','li','w','n'].includes(id)) continue
      if (!defined.has(id) && !isWhitelisted(id)) {
        if (tmpl.includes(`v-for="${id} `) || tmpl.includes(`v-for="( ${id}`) || tmpl.includes(`v-for="(${id},`)) continue
                console.log(`✗ ${f.split("src")[1]}: 模板使用「${id}」但 script 未定义`)
        issues++
      }
    }
  }
}
console.log(issues ? `\n共 ${issues} 处可疑引用` : '\n✓ 所有 Vue 模板标识符均已定义')
