// Rating a generátor týmů. Spuštění: node --test tests/test_zebricek.mjs
import test from 'node:test'
import assert from 'node:assert/strict'
import { LADENI, blok, navaz, prohod, sance, spocti, spolu, startovni } from '../src/web/zebricek.js'

const blizko = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} není ${b}`)
const hrac = (id, vyhry = 0, prohry = 0) => ({ id, jmeno: 'h' + id, aktivni: true, vyhry, prohry })
const zapas = (id, a, b, skoreA, skoreB, den = '2026-12-01', sedi = []) => ({ id, den, poradi: id, a, b, sedi, skoreA, skoreB, zdroj: 'manual' })
const ratingy = n => Object.fromEntries(Array.from({ length: n }, (_, i) => [i + 1, 800 + Math.random() * 400]))
const lide = n => Array.from({ length: n }, (_, i) => i + 1)
const dvojice = B => B.flatMap(z => [z.a, z.b]).map(p => [...p].sort().join('-'))
const odehraj = (B, dnes, den = '2026-12-01') => B.reduce((D, z) => [...D, { ...z, id: D.length + 1, poradi: D.length + 1, den, skoreA: 21, skoreB: 15 }], dnes)

test('startovní rating', () => {
  blizko(startovni(0, 0), 1000)
  assert.ok(startovni(3, 0) > 1000 && startovni(0, 3) < 1000)
  blizko(startovni(3, 0), 1000 + 400 * Math.log10(8 / 5))
  assert.ok(startovni(30, 0) > startovni(3, 0))
})

test('výhra a prohra posunou rating podle vzorce', () => {
  const { hraci: H, zapasy: Z } = spocti({ hraci: [1, 2, 3, 4].map(i => hrac(i)), zapasy: [zapas(1, [1, 2], [3, 4], 21, 14)] })
  blizko(Z[1].sanceA, .5)
  blizko(H[1].rating, 1000 + 48 * (1 + .5 * 7 / 21) * .5); blizko(H[3].rating, 1000 - 48 * (1 + .5 * 7 / 21) * .5)
  blizko(sance(1400, 1000), 10 / 11)
  assert.deepEqual([H[1].vyhry, H[1].prohry, H[3].vyhry, H[3].prohry], [1, 0, 0, 1])
  assert.deepEqual([H[1].spolu, H[1].proti], [{ 2: [1, 0] }, { 3: [1, 0], 4: [1, 0] }])
})

test('po deseti zápasech v appce se K sníží, počáteční bilance se do nich nepočítá', () => {
  const Z = Array.from({ length: 11 }, (_, i) => zapas(i + 1, [1, 2], [3, 4], i % 2 ? 0 : 21, i % 2 ? 21 : 0)), { zapasy: V } = spocti({ hraci: [hrac(1, 20, 20), hrac(2), hrac(3), hrac(4)], zapasy: Z })
  const k = i => V[i].zmeny[1] / (1.5 * ((i % 2 ? 1 : 0) - V[i].sanceA))
  blizko(k(10), LADENI.kNovy); blizko(k(11), LADENI.kBezny)
})

test('výhry a prohry zahrnují počáteční bilanci', () => {
  const { hraci: H } = spocti({ hraci: [hrac(1, 5, 2), hrac(2), hrac(3), hrac(4)], zapasy: [zapas(1, [1, 2], [3, 4], 10, 21)] })
  assert.deepEqual([H[1].vyhry, H[1].prohry], [5, 3])
})

test('změna je od konce minulého hracího dne', () => {
  const hraci = [1, 2, 3, 4, 5].map(i => hrac(i)), Z = [zapas(1, [1, 2], [3, 5], 21, 10), zapas(2, [1, 3], [2, 4], 21, 19, '2026-12-08'), zapas(3, [1, 4], [2, 3], 12, 21, '2026-12-08')]
  const V = spocti({ hraci, zapasy: Z }), pred = spocti({ hraci, zapasy: Z.slice(0, 1) })
  for (const i of [1, 2, 3, 4]) blizko(V.hraci[i].zmena, V.hraci[i].rating - pred.hraci[i].rating)
  blizko(V.hraci[5].zmena, 0); assert.equal(V.posledniDen, '2026-12-08')
})

test('úprava a smazání staršího zápasu přepočítá všechny pozdější ratingy', () => {
  const hraci = [1, 2, 3, 4].map(i => hrac(i)), Z = [zapas(1, [1, 2], [3, 4], 21, 10), zapas(2, [1, 3], [2, 4], 21, 18), zapas(3, [1, 4], [2, 3], 15, 21, '2026-12-08'), zapas(4, [1, 2], [3, 4], 21, 19, '2026-12-08')]
  const pred = spocti({ hraci, zapasy: Z }), po = spocti({ hraci, zapasy: [{ ...Z[0], skoreA: 10, skoreB: 21 }, ...Z.slice(1)] })
  for (const h of hraci) for (let i = 0; i < 4; i++) assert.notEqual(pred.hraci[h.id].vyvoj[i].rating, po.hraci[h.id].vyvoj[i].rating)
  assert.deepEqual(spocti({ hraci, zapasy: Z.slice(1) }).hraci[1].vyvoj.length, 3)
  assert.deepEqual(spocti({ hraci, zapasy: [...Z].reverse() }), pred)      // na pořadí v souboru nezáleží
})

test('blok pro 4: všechna tři rozdělení, první je nejvyrovnanější', () => {
  for (let i = 0; i < 50; i++) {
    const R = ratingy(4), B = blok(lide(4), R), rozdil = B.map(z => Math.abs(R[z.a[0]] + R[z.a[1]] - R[z.b[0]] - R[z.b[1]]))
    assert.equal(B.length, 3); assert.equal(new Set(dvojice(B)).size, 6); assert.ok(B.every(z => !z.sedi.length))
    assert.ok(rozdil[0] <= rozdil[1] && rozdil[1] <= rozdil[2])
  }
})

test('blok pro 5: každý jednou sedí a každá dvojice hraje právě jednou', () => {
  for (let i = 0; i < 50; i++) {
    const B = blok(lide(5), ratingy(5))
    assert.equal(B.length, 5); assert.deepEqual(B.flatMap(z => z.sedi).sort(), lide(5)); assert.deepEqual([new Set(dvojice(B)).size, dvojice(B).length], [10, 10])
    for (const z of B) assert.deepEqual([...z.a, ...z.b, ...z.sedi].sort(), lide(5))
  }
})

test('blok pro 6: každý jednou sedí a žádná dvojice se neopakuje', () => {
  for (let i = 0; i < 50; i++) {
    const B = blok(lide(6), ratingy(6))
    assert.equal(B.length, 3); assert.deepEqual(B.flatMap(z => z.sedi).sort(), lide(6)); assert.equal(new Set(dvojice(B)).size, 6)
    for (const z of B) assert.deepEqual([...z.a, ...z.b, ...z.sedi].sort(), lide(6))
  }
})

test('nikdo nesedí dvakrát po sobě ani mezi bloky, i když se mění počet hráčů', () => {
  for (let i = 0; i < 100; i++) {
    let dnes = []
    for (let b = 0; b < 6; b++) { const n = 4 + Math.floor(Math.random() * 3); dnes = odehraj(blok(lide(n), ratingy(n), dnes), dnes) }
    for (let j = 1; j < dnes.length; j++) assert.ok(!dnes[j].sedi.some(x => dnes[j - 1].sedi.includes(x)), JSON.stringify(dnes.slice(j - 1, j + 1)))
  }
})

test('nejdřív se vybírají dvojice, které ten den ještě nehrály, teprve pak vyrovnanost', () => {
  for (let i = 0; i < 30; i++) {
    const R = ratingy(6), prvni = odehraj(blok(lide(6), R), []), druhy = blok(lide(6), R, prvni)
    assert.equal(dvojice(druhy).filter(p => spolu(prvni).has(p)).length, 0)
  }
})

test('při stejných opakováních rozhodne nejmenší součet rozdílů', () => {
  const R = { 1: 1300, 2: 1200, 3: 1100, 4: 1000, 5: 900, 6: 800 }, soucet = B => B.reduce((s, z) => s + Math.abs(R[z.a[0]] + R[z.a[1]] - R[z.b[0]] - R[z.b[1]]) / 2, 0)
  assert.equal(soucet(blok(lide(6), R)), 0)      // jde sestavit úplně vyrovnaný blok
})

test('při shodě se vybírá náhodně', () => {
  const R = Object.fromEntries(lide(6).map(i => [i, 1000]))
  assert.ok(new Set(Array.from({ length: 40 }, () => JSON.stringify(blok(lide(6), R)))).size > 5)
})

test('jiný počet hráčů než 4 až 6 blok nemá', () => {
  for (const n of [0, 3, 7]) assert.throws(() => blok(lide(n), ratingy(n)), RangeError)
})

test('ruční změna prohodí místa a zbytek bloku se přerovná, aby nikdo neseděl dvakrát', () => {
  const [z, ...dal] = [{ a: [1, 2], b: [3, 4], sedi: [5] }, { a: [1, 3], b: [2, 5], sedi: [4] }, { a: [2, 4], b: [3, 5], sedi: [1] }], y = prohod(z, 4, 5)
  assert.deepEqual(y, { a: [1, 2], b: [3, 5], sedi: [4] })
  assert.deepEqual(navaz(dal, y.sedi).map(x => x.sedi), [[1], [4]])
  assert.deepEqual(prohod(z, 1, 3), { a: [3, 2], b: [1, 4], sedi: [5] }); assert.deepEqual(prohod(z, 1, 9), { a: [9, 2], b: [3, 4], sedi: [5] })
})
