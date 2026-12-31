// společné funkce stránky zápasu a stránky hráčů, vkládají se do obou
const $ = q => document.querySelector(q)
const esc = t => String(t).replace(/[&<>"]/g, c => `&#${c.charCodeAt()};`)
const cislo = (x, d = 0) => x.toFixed(d).replace('.', ',')
const tvar = (n, j, d, p) => `${n} ${n === 1 ? j : n > 1 && n < 5 ? d : p}`
const zeZ = (a, b) => `${a} ${[2, 3, 4, 6, 7, 14, 16, 17].includes(b) || b > 29 && b < 50 || b > 59 && b < 80 || b > 99 ? 'ze' : 'z'} ${b}`
const podil = (a, b) => b ? `${Math.round(100 * a / b)} %` : '–'
const ikona = d => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`
const vedle = () => getComputedStyle($('.kurt')).position === 'sticky'      // kurt je vedle textu, ne pod ním
const bunka = v => `<td${v === 0 || v === '–' ? ' class="nic"' : ''}>${v}</td>`
const list = n => { const e = document.createElement('div'); e.className = 'list'; e.innerHTML = `<b>${n}</b>`; return e }

// pás výměn nebo zápasů: kolečko nahoru jde na starší, dolů na novější; na nejnovější už kolečko dolů roluje stránku
let cil = 0, prvni = null      // kam pás jede; první viditelná výměna, null = pás je na konci
const klid = matchMedia('(prefers-reduced-motion:reduce)').matches
const maxPas = () => $('.pas').scrollWidth - $('.pas').clientWidth
function posun(x, hned) { cil = Math.max(0, Math.min(maxPas(), x)); $('.pas').scrollTo({ left: cil, behavior: hned || klid ? 'auto' : 'smooth' }) }
function okraje() {
  const p = $('.pas'), w = p.scrollWidth / p.children.length, s = Math.round(p.scrollLeft / w), n = Math.round((maxPas() - p.scrollLeft) / w), [a, b] = document.querySelectorAll('[data-pas]')
  a.disabled = !s; b.disabled = !n; prvni = n ? s : null
  a.innerHTML = ikona('m15 18-6-6 6-6') + tvar(s, 'starší', 'starší', 'starších'); b.innerHTML = tvar(n, 'novější', 'novější', 'novějších') + ikona('m9 18 6-6-6-6')
}
let sirkaPasu = () => {}
function pas() {
  const p = $('.pas')
  p.addEventListener('wheel', e => {
    const d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY
    if (e.ctrlKey || d < 0 && cil <= 0 || d > 0 && cil >= maxPas() - 1) return
    e.preventDefault(); posun(cil + d * (e.deltaMode ? 32 : 1))
  }, { passive: false })
  p.addEventListener('scroll', okraje); p.addEventListener('scrollend', () => cil = p.scrollLeft)
  // nejdelší popisek určí, kolik výměn se vejde vedle sebe
  const R = document.createRange(), popisek = Math.max(62, ...[...p.querySelectorAll('span,.bod button')].map(s => { R.selectNodeContents(s); return R.getBoundingClientRect().width + 10 }))
  sirkaPasu = () => { p.style.setProperty('--n', Math.max(1, Math.min(p.children.length, 8, Math.floor(p.clientWidth / popisek)))); posun(prvni === null ? maxPas() : prvni * p.scrollWidth / p.children.length, true); okraje() }
  sirkaPasu()
}

let ulozeno; try { ulozeno = localStorage.tema } catch {}      // všechny stránky mají stejný vzhled, v otevřeném souboru úložiště být nemusí
const tema = t => { try { localStorage.tema = t } catch {} document.documentElement.dataset.tema = t; $('#tema').textContent = t === 'tmavy' ? 'Světlý vzhled' : 'Tmavý vzhled' }
const vzhled = ulozeno === 'svetly' ? 'svetly' : 'tmavy', prepniVzhled = () => tema(document.documentElement.dataset.tema === 'tmavy' ? 'svetly' : 'tmavy')
for (const k in D?.pisky) $('#' + k).style.backgroundImage = `url(${D.pisky[k]})`

// stránka jezdí po částech: z první obrazovky kousek kolečkem a sjede přesně na začátek statistik, zpátky stejně; delší část se uvnitř roluje normálně
let jede = 0, dojel = 0, minule = 0
function sjed(y) {
  const z = scrollY, od = performance.now(), T = klid ? 1 : Math.min(600, 200 + Math.abs(y - z))
  const krok = t => {
    const p = Math.max(0, Math.min(1, (t - od) / T))
    scrollTo({ top: z + (y - z) * (p < .5 ? 2 * p * p : 1 - 2 * (1 - p) ** 2), behavior: 'instant' })
    if (p < 1) jede = requestAnimationFrame(krok); else { jede = 0; dojel = performance.now() }
  }
  jede = requestAnimationFrame(krok)
}
function poCastech(d) {      // true = pohyb převzala jízda
  if (!$('#uvod')) return false
  const y = scrollY, C = (vedle() ? ['#uvod', '.dal'] : ['#uvod', '.kurt', '.dal']).map(q => Math.round($(q).getBoundingClientRect().top + y))
  const K = C.map((c, i) => i + 1 < C.length ? Math.max(c, C[i + 1] - innerHeight) : Infinity)      // kam až se část roluje normálně
  const i = C.findLastIndex(c => c <= y + 1)
  if (d > 0) { if (y + d <= K[i]) return false; sjed(y < K[i] - 1 ? K[i] : C[i + 1]) }
  else if (y > K[i] + 1) sjed(K[i])
  else { if (y + d >= C[i] || !i && y <= 1) return false; sjed(y > C[i] + 1 ? C[i] : K[i - 1]) }
  return true
}
addEventListener('wheel', e => {      // dojezd kolečka po jízdě se zahodí, aby stránka neujela dál
  if (e.ctrlKey) return
  const proud = e.timeStamp - minule < 120; minule = e.timeStamp
  if (jede || proud && performance.now() - dojel < 400) { e.preventDefault(); e.stopPropagation() }
}, { passive: false, capture: true })
addEventListener('wheel', e => {
  if (!e.defaultPrevented && !e.ctrlKey && Math.abs(e.deltaY) > Math.abs(e.deltaX) && poCastech(e.deltaY * (e.deltaMode ? 32 : 1))) e.preventDefault()
}, { passive: false })
addEventListener('keydown', e => {
  const d = { ArrowDown: 40, ArrowUp: -40, PageDown: .9 * innerHeight, PageUp: -.9 * innerHeight }[e.key]
  if (d && !e.target.matches('input') && !e.ctrlKey && !e.altKey && !e.metaKey && (jede || poCastech(d))) e.preventDefault()
})
