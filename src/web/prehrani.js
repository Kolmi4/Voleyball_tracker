// přehrání výměny na kurtu vedle videa: všechno se počítá z času od podání, takže jde videem posouvat kamkoli
// kurt se otočí jako na videu (tým blíž ke kameře dole) a ve 3D se sklopí; po konci výměny se narovná a zůstane na něm obyčejná mapa
(() => {
  const SKLON = 47, DALKA = 26, PASKA = 2.43, ZVEDNI = 2      // stupně; vzdálenost oka a výška sítě v metrech; výskok se kreslí dvakrát vyšší, jinak by nebyl na malém kurtu vidět
  const f = n => n.toFixed(2), mez = (a, x, b) => Math.max(a, Math.min(b, x)), hlad = x => { x = mez(0, x, 1); return x * x * (3 - 2 * x) }, ven = x => 1 - (1 - mez(0, x, 1)) ** 3
  const kurtEl = $('.kurt'), deska = $('#deska'), rozslap = $('#rozslap'), vzduch = $('#vzduch'), stopyEl = $('#zem g'), stari = n => [1, .6, .35][n] ?? .22
  let r = null, M, T, L, S, otoceni = 0, tri = 1, naklon, minule = 0, klic, popisek, puvodni
  try { tri = +(localStorage.pohled !== '2d') } catch {}
  naklon = tri; $('#zem defs').innerHTML = SLAPOTA

  const otocena = r => ({ ...r, doteky: r.doteky.map(d => d && [8 - d[0], 16 - d[1], d[2]]), dopad: r.dopad && [8 - r.dopad[0], 16 - r.dopad[1]], stopy: Object.fromEntries(ID.map(k => [k, r.stopy[k].map(([x, y, u, t]) => [8 - x, 16 - y, u + 180, t])])) })
  const vyskok = (k, t) => Math.max(0, ...M.vyskoky.filter(s => s.k === k).map(s => ZVEDNI * s.h * (1 - ((t - s.t) / Math.max(.2, Math.sqrt(2 * s.h / 9.81))) ** 2)))
  // výška míče: z doby mezi doteky vyjde, jak vysoko musel letět; nad hlavou začíná výš než z bagru
  const vyskaDoteku = d => (d.j ? d.horem ? 2.3 : .8 : 2.5) + vyskok(d.k, d.t)
  function lety() {
    const E = r.dopad ? [...T, { x: r.dopad[0], y: r.dopad[1], t: r.delka, j: r.doteky.length, zem: 1 }] : T
    return E.slice(1).map((b, i) => { const a = E[i], d = Math.max(.05, b.t - a.t), z0 = vyskaDoteku(a), z1 = b.zem ? .1 : vyskaDoteku(b), g = Math.min(9.81, 36 / d ** 2)      // výš než 4,5 m nad ruce se nekreslí
      return { a, b, d, i, cara: b.j === a.j + 1, kde: u => [a.x + (b.x - a.x) * u, a.y + (b.y - a.y) * u, z0 + (z1 - z0) * u + g / 2 * d * d * u * (1 - u)] } })
  }
  // kde hráč zrovna je; při doteku přesně na značce
  function misto(k, t) {
    const q = M.drahy[k]; if (!q) return null
    const v = s => { const i = mez(0, (s - M.od) * M.hz, q.length / 2 - 1.001), j = Math.floor(i), u = i - j; return [0, 1].map(c => (q[2 * j + c] * (1 - u) + q[2 * j + 2 + c] * u) / 100) }, p = v(t)
    for (const d of T) if (d.k === k && Math.abs(d.t - t) < 1.2) { const w = Math.exp(-(((t - d.t) / .4) ** 2)), o = v(d.t); p[0] += (d.x - o[0]) * w; p[1] += (d.y - o[1]) * w }
    return p
  }
  const mic = (x, y, m, uhel) => `<g transform="translate(${f(x)} ${f(y)}) rotate(${Math.round(uhel)}) scale(${f(m)})"><circle r="1" fill="#f3b928" stroke="var(--obrys)" stroke-width=".22"/><path d="M-.86-.32Q0 .12 .86-.32M-.5.8Q-.1.1-.3-.12M.55.76Q.2.2.3-.1" fill="none" stroke="#17405a" stroke-width=".2" stroke-linecap="round"/></g>`
  // postavička: nohy v x, y; vyska 0-1 podle sklopení, beh = rozkmit nohou, ruce 0-1 zvednuté k míči, horem = nad hlavu, jinak bagr, zady = tým blíž ke kameře
  function postava(x, y, m, vyska, k, beh, ruce, horem, zady, skok) {
    const B = barva(k), n = beh * .2, ruka = s => { const X = s * (.36 + ((horem ? .1 : .05) - .36) * ruce), Y = -.62 + ((horem ? -1.66 : -.5) + .62) * ruce; return `M${s * .25} -1.02Q${f(s * (.42 - .1 * ruce))} ${f((-1.02 + Y) / 2)} ${f(X)} ${f(Y)}` }
    const nohy = `M-.1-.5L${f(-.13 - n)} ${f(-Math.max(0, n) * .5)}M.1-.5L${f(.13 - n)} ${f(-Math.max(0, -n) * .5)}`, telo = 'M-.26-1.03Q0-1.14 .26-1.03L.17-.46Q0-.4-.17-.46Z', kuze = '#e2b48c', cary = (b, w) => `<path d="${nohy}" stroke="${b}" stroke-width="${.13 + w}"/><path d="${ruka(-1) + ruka(1)}" stroke="${b}" stroke-width="${.1 + w}"/>`
    return `<g transform="translate(${f(x)} ${f(y)}) scale(${f(m)})"><ellipse rx="${f(.36 - .12 * skok)}" ry="${f(.2 - .07 * skok)}" fill="#1f170a" opacity="${f(.3 + .15 * skok)}"/><g transform="translate(0 ${f(-.73 * vyska * skok)}) scale(1 ${f(Math.max(.02, vyska))})" fill="none" stroke-linecap="round" stroke-linejoin="round">${cary('var(--obrys)', .09)}<path d="${telo}" fill="var(--obrys)" stroke="var(--obrys)" stroke-width=".15"/>${cary(kuze, 0)}<path d="${telo}" fill="${B}" stroke="${B}" stroke-width=".06"/><path d="M-.175-.56L-.2-.3H-.03L0-.4L.03-.3H.2L.175-.56Z" fill="#23282c" stroke="#23282c" stroke-width=".04"/><circle cy="-1.28" r=".175" fill="${kuze}" stroke="var(--obrys)" stroke-width=".05"/><path d="${zady ? 'M-.165-1.24A.175.175 0 1 1 .165-1.24Q0-1.12-.165-1.24Z' : 'M-.17-1.31A.175.175 0 0 1 .17-1.31Q0-1.39-.17-1.31Z'}" fill="#3a2614"/></g></g>`
  }
  function napis(j) {      // co se zrovna děje, před podáním a po konci obyčejný popis výměny
    if (popisek === j) return; popisek = j
    const [n, p] = j < 0 ? puvodni : [`${j + 1}. dotek ${zeZ('', r.doteky.length).trim()}`, `${velke(r.hodnoceni[j][0])} ${J[r.kdo[j]]}`]; $('.popis h2').textContent = n; $('.popis p').textContent = p
  }
  function kresli(t) {
    const zpet = hlad((t - r.delka - .5) / .8), hra = 1 - zpet, oto = hlad(otoceni), tau = hlad((t + .95) / .8) * hra * hlad(naklon) * oto, th = SKLON * tau * Math.PI / 180, k0 = 1 + .1 * tau, ty = .1 * tau, klidna = zpet >= 1 && otoceni >= 1
    deska.style.transform = `translateY(${f(ty / 22 * 100)}%) scale(${f(k0)}) perspective(${f(DALKA / 12 * 100)}cqw) rotateX(${f(SKLON * tau)}deg) rotateZ(${f(180 * oto)}deg)`
    kurtEl.classList.toggle('hraje', !klidna)
    const ros = klidna ? '' : f(Math.round(20 * mez(0, t / r.delka, 1)) / 20); if (rozslap.style.opacity !== ros) rozslap.style.opacity = ros      // písek se překresluje jen po krocích
    const vsech = M.casy.filter(c => c <= t).length; napis(zpet ? -1 : vsech - 1); if (klidna) return
    const c = Math.cos(th), s = Math.sin(th), cf = Math.cos(Math.PI * oto), sf = Math.sin(Math.PI * oto)
    // místo na kurtu a výška v metrech -> [x, y na obrazovce, zvětšení, hloubka: záporná je za sítí]
    const P = (x, y, z = 0) => { const a = (x - 4) * cf - (y - 8) * sf, b = (x - 4) * sf + (y - 8) * cf, h = z * tau, m = DALKA / (DALKA - b * s - h * c) * k0; return [4 + a * m, 8 + (b * c - h * s) * m + ty, m, b] }, xy = p => `${f(p[0])} ${f(p[1])}`
    S.forEach((q, i) => { const v = q <= t; if (stopyEl.children[i].v !== v) { stopyEl.children[i].v = v; stopyEl.children[i].style.opacity = +v } })
    const posl = T.filter(d => d.t <= t).length - 1, leti = L.find(l => t >= l.a.t && t < l.a.t + l.d), stare = i => stari(Math.max(0, posl - i)) * hra + zpet
    let zem = '', vzadu = '', h = '', sit, balon = ''; const predni = []
    // síť: shora jen páska, při sklopení stojí; neotáčí se, otočená vypadá stejně
    const Q = (x, z = 0) => { const h = z * tau, m = DALKA / (DALKA - h * c) * k0; return `${f(4 + (x - 4) * m)} ${f(8 - h * s * m + ty)}` }
    if (tau > .02) { let oka = ''; for (let i = 1; i < 25; i++) oka += `M${Q(-1 + i * .4, 1.43)}L${Q(-1 + i * .4, PASKA)}`; for (const v of [1.68, 1.93, 2.18]) oka += `M${Q(-1, v)}L${Q(9, v)}`
      sit = `<g opacity="${f(tau)}"><path d="M${Q(-1)}L${Q(9)}" stroke="#000" stroke-width=".22" opacity=".14"/><path d="${oka}" stroke="#1f170a" stroke-width=".025" opacity=".5"/><path d="M${Q(-1, 1.43)}L${Q(9, 1.43)}" stroke="var(--sit)" stroke-width=".07"/><path d="M${Q(-1)}L${Q(-1, PASKA)}M${Q(9)}L${Q(9, PASKA)}" stroke="var(--mic)" stroke-width=".16" stroke-linecap="round"/></g><path d="M${Q(-1, PASKA)}L${Q(9, PASKA)}" stroke="var(--sit)" stroke-width="${f(.15 - .03 * tau)}"/>`
    } else sit = '<path d="M-40 8H9" stroke="var(--sit)" stroke-width=".15"/><circle cx="9" cy="8" r=".2" fill="var(--mic)"/>'
    for (const l of L) {      // kudy míč letěl, ve 3D obloukem
      if (t < l.a.t) break; if (!l.cara) continue
      const u = mez(0, (t - l.a.t) / l.d, 1), o = stare(l.i), n = tau ? 18 : 1, d = 'M' + Array.from({ length: n + 1 }, (_, i) => xy(P(...l.kde(u * i / n)))).join('L')
      if (tau) h += `<path d="M${xy(P(l.a.x, l.a.y))}L${xy(P(...l.kde(0)))}" stroke="${barva(l.a.k)}" stroke-width=".06" opacity="${f(.5 * o * tau)}"/>`
      if (tau && o > .8) h += `<path d="${d}" fill="none" stroke="var(--obrys)" stroke-width=".13" opacity="${f(.55 * tau)}"/>`
      h += `<path d="${d}" fill="none" stroke="var(--mic)" stroke-width="${f(.05 + .02 * tau)}" opacity="${f(o)}"/>`
    }
    if (r.dopad && t >= r.delka) {      // dopad: rozstříknutý písek a křížek
      const a = t - r.delka, [x, y] = P(...r.dopad), e = ven(a / .5), kriz = (b, w, o) => `<path d="M-.2-.2 .2 .2M.2-.2-.2 .2" transform="translate(${f(x)} ${f(y)}) scale(${f(e)})" stroke="${b}" stroke-width="${w}" stroke-linecap="round" opacity="${f(o)}"/>`
      if (a < .7) for (let i = 0; i < 14; i++) { const u = i * 2.4, q = (.25 + .065 * (i * 37 % 10)) * e; h += `<circle cx="${f(x + Math.cos(u) * q)}" cy="${f(y + Math.sin(u) * q * (1 - .4 * tau) - Math.sin(Math.PI * mez(0, a / .5, 1)) * .3)}" r="${f(.05 + .03 * (i % 3))}" fill="var(--stopa)" opacity="${f(mez(0, 1.4 - a * 2, .8))}"/>` }
      h += kriz('var(--obrys)', .19, hra) + kriz('var(--mic)', .09, 1)
    }
    T.forEach((d, i) => {      // číslo leží na písku, hráč stojí na něm
      if (d.t > t) return
      const a = t - d.t, [x, y, m] = P(d.x, d.y), male = tau > .5 && i === posl ? 1 : 1 - .38 * hlad((a - .5) / .4) * hra
      if (a < .5) h += `<circle cx="${f(x)}" cy="${f(y)}" r="${f(.3 + .75 * ven(a / .5))}" fill="none" stroke="var(--obrys)" stroke-width=".08" opacity="${f(1 - a / .5)}"/>`
      const z = `<g transform="translate(${f(x)} ${f(y)}) scale(${f((1 + (m - 1) * .6) * ven(a / .25) * male)})" opacity="${f(stare(i))}" style="color:${barva(d.k)};--pismo:${pismo(d.k)}">${sPismenem(d.j + 1, 'ok')}</g>`; if (tau > .5) zem += z; else h += z
    })
    for (const k of ID) {      // hráči: shora kolečka, při sklopení se z nich zvednou postavičky
      const p = hra > .02 && misto(k, t); if (!p) continue
      const [x, y, m, hloubka] = P(...p), jmeno = (dy, o) => `<text class="jmeno" x="${f(mez(-1.2, x, 9.2))}" y="${f(y + dy)}" opacity="${f(o)}">${esc(J[k])}</text>`
      if (tau > 0) {
        const a = misto(k, t - .12), b = misto(k, t + .12), rychlost = Math.hypot(b[0] - a[0], b[1] - a[1]) / .24, sk = vyskok(k, t), beh = sk ? .8 * Math.min(1, sk * 4) : rychlost < .5 ? 0 : Math.min(1, rychlost / 3) * Math.sin(t * 13 + ID.indexOf(k))
        const d = T.reduce((n, d) => d.k === k && Math.abs(d.t - t) < Math.abs((n?.t ?? 1e9) - t) ? d : n, null), blok = Math.max(0, ...M.vyskoky.filter(s => s.k === k).map(s => Math.exp(-(((t - s.t) / .3) ** 4)))), ruce = Math.max(blok, d ? Math.exp(-(((t - d.t) / .24) ** 2)) : 0)
        const q = `<g opacity="${f(hra)}">${postava(x, y, m, tau, k, beh, ruce, blok > .1 || d?.horem, hloubka > 0, sk)}</g>`, n = jmeno(.42 * m, 1 - hlad(2 * zpet))
        if (hloubka < 0) { vzadu += q; predni.push([hloubka, n]) } else predni.push([hloubka, q + n])
      }
      if (tau < .5) { const ma = T[posl]?.k === k; h += `<g opacity="${f(hra * (1 - 2 * tau))}"><circle cx="${f(x)}" cy="${f(y)}" r=".46" fill="${barva(k)}" stroke="var(--obrys)" stroke-width="${ma ? .13 : .07}"/>${ma ? `<text x="${f(x)}" y="${f(y)}" style="--pismo:${pismo(k)};font-size:.5px">${T[posl].j + 1}</text>` : ''}${tau ? '' : jmeno(.92, 1)}</g>` }
    }
    if (zpet > .5) h += `<g opacity="${f(hlad(2 * zpet - 1))}">${jmenaUStop(otocena(r))}</g>`
    const kresliMic = (kde, o) => { const [x, y, m] = P(...kde), [sx, sy] = P(kde[0], kde[1]), v = kde[2], w = .2 + .02 * v; balon = `<g opacity="${f(o)}"><ellipse cx="${f(sx)}" cy="${f(sy)}" rx="${f(w)}" ry="${f(w * (1 - .4 * tau))}" fill="#1f170a" opacity="${f(mez(.16, .5 - .07 * v, .5))}"/>${mic(x, y, .2 * m, t * 260)}</g>` }, d0 = T[0], dn = T.at(-1)
    if (leti) kresliMic(leti.kde((t - leti.a.t) / leti.d), 1)
    else if (d0 && t < d0.t) kresliMic([d0.x, d0.y, 1.2 + (vyskaDoteku(d0) - 1.2) * hlad((t - d0.t + .3) / .3)], hlad((t - d0.t + .9) / .3))      // podávající ho drží a nadhodí
    else if (r.dopad && t < r.delka + .6) kresliMic([...r.dopad, .1], 1 - hlad((t - r.delka - .25) / .35))
    else if (dn && !r.dopad && t < dn.t + .4) kresliMic([dn.x, dn.y, vyskaDoteku(dn)], 1 - hlad((t - dn.t) / .4))      // kam pak letěl, kamera neviděla
    vzduch.innerHTML = zem + vzadu + sit + h + predni.sort((a, b) => a[0] - b[0]).map(q => q[1]).join('') + balon
  }
  return {
    otocena,
    nastav(n) {      // volá se po každém překreslení kurtu; null = na kurtu je obyčejná mapa
      if (!n) { if (r) { kurtEl.classList.remove('hraje'); deska.style.transform = rozslap.style.opacity = vzduch.innerHTML = '' } r = null; return }
      if (!r) { otoceni = +klid; naklon = tri }
      r = n; M = r.pohyb; T = r.doteky.flatMap((d, j) => d ? [{ x: d[0], y: d[1], k: d[2], t: M.casy[j], horem: M.horem[j], j }] : []); L = lety(); klic = popisek = null; puvodni = [$('.popis h2').textContent, $('.popis p').textContent]
      S = ID.flatMap(k => r.stopy[k].map(q => q[3] * r.delka)); stopyEl.innerHTML = ID.flatMap(k => r.stopy[k].map((q, i) => noha(q, i))).join('')
    },
    snimek(t, ted) {
      const dt = Math.min(.05, (ted - minule) / 1000) / .6; minule = ted; if (!r) return
      otoceni = Math.min(1, otoceni + dt); naklon = klid ? tri : naklon + mez(-dt, tri - naklon, dt)
      const n = `${t} ${otoceni} ${naklon}`; if (n !== klic) { klic = n; kresli(t) }
    },
    pohled(n) { tri = n; try { localStorage.pohled = n ? '3d' : '2d' } catch {} document.querySelectorAll('[data-pohled]').forEach(b => b.setAttribute('aria-pressed', +b.dataset.pohled === tri)) },
    prepinac: () => `<div class="rezim pohled" role="group" aria-label="Pohled na kurt">${[[0, '2D', 'Kurt shora'], [1, '3D', 'Nakloněný kurt s postavičkami']].map(([n, t, p]) => `<button data-pohled="${n}" title="${p}" aria-pressed="${n === tri}">${t}</button>`).join('')}</div>`
  }
})()
