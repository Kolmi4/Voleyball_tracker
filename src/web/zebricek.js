// Rating hráčů a generátor týmů. Jen výpočty: nic neví o stránce ani o tom, kde jsou data uložená. Testy: node --test tests/test_zebricek.mjs
// Data: hraci [{id, jmeno, aktivni, vyhry, prohry}] s počáteční bilancí, dny [{datum, pritomni, blok}], zapasy [{id, den, poradi, a, b, sedi, skoreA, skoreB, zdroj}]. den je datum dne, a, b, sedi jsou id hráčů.

export const LADENI = {
  start: 1000, skala: 400,      // rating bez historie; rozdíl 400 znamená šanci 10 : 1
  navic: 5,                     // tolik výher i proher se připočte k počáteční bilanci, aby pár zápasů nedalo extrém
  kNovy: 48, kBezny: 32, novyDo: 10,      // o kolik nejvýš se rating hne v prvních 10 zápasech a potom
  rozdil: .5,                   // jak moc přidá výhra o hodně bodů
}
export const NEJMENE = 4, NEJVIC = 6

export function startovni(vyhry, prohry) {
  const p = (vyhry + LADENI.navic) / (vyhry + prohry + 2 * LADENI.navic)
  return LADENI.start + LADENI.skala * Math.log10(p / (1 - p))
}
export const sance = (ra, rb) => 1 / (1 + 10 ** ((rb - ra) / LADENI.skala))
export const sila = ([x, y], rating) => (rating[x] + rating[y]) / 2
const nasobek = (a, b) => 1 + LADENI.rozdil * Math.abs(a - b) / Math.max(a, b)

export const serazene = zapasy => [...zapasy].sort((x, y) => x.den < y.den ? -1 : x.den > y.den ? 1 : x.poradi - y.poradi)

// Všechno se počítá od začátku ze zápasů, takže oprava starého zápasu se promítne do všech pozdějších.
// Vrací hráče {id: {rating, start, zmena, vyhry, prohry, vyvoj, spolu, proti}}, zápasy {id: {sanceA, zmeny}} a datum posledního hracího dne.
export function spocti({ hraci, zapasy }) {
  const rating = {}, H = {}, Z = {}; let den = null
  for (const h of hraci) { rating[h.id] = startovni(h.vyhry, h.prohry); H[h.id] = { start: rating[h.id], predDnem: rating[h.id], vyhry: h.vyhry, prohry: h.prohry, vyvoj: [], spolu: {}, proti: {} } }
  for (const z of serazene(zapasy)) {
    if (z.den !== den) { den = z.den; for (const id in H) H[id].predDnem = rating[id] }
    const sanceA = sance(sila(z.a, rating), sila(z.b, rating)), vyhralA = z.skoreA > z.skoreB, zmeny = {}
    for (const [my, oni, vyhra, cekano] of [[z.a, z.b, vyhralA, sanceA], [z.b, z.a, !vyhralA, 1 - sanceA]]) for (const id of my) {
      const h = H[id], k = h.vyvoj.length < LADENI.novyDo ? LADENI.kNovy : LADENI.kBezny
      zmeny[id] = k * nasobek(z.skoreA, z.skoreB) * (vyhra - cekano)
      rating[id] += zmeny[id]; h[vyhra ? 'vyhry' : 'prohry']++; h.vyvoj.push({ zapas: z.id, rating: rating[id] })
      for (const [kam, kdo] of [['spolu', my.filter(x => x !== id)], ['proti', oni]]) for (const x of kdo) (h[kam][x] ??= [0, 0])[vyhra ? 0 : 1]++
    }
    Z[z.id] = { sanceA, zmeny }
  }
  for (const id in H) { H[id].rating = rating[id]; H[id].zmena = rating[id] - H[id].predDnem }
  return { hraci: H, zapasy: Z, posledniDen: den }
}

const dvojice = p => [...p].sort((x, y) => x - y).join('-')
export const spolu = zapasy => new Set(zapasy.flatMap(z => [dvojice(z.a), dvojice(z.b)]))      // kdo s kým už hrál

// Kdo v kterém zápase bloku sedí: každý právě jednou, při čtyřech nikdo.
function sedeni(H) {
  if (H.length === 4) return [[[], [], []]]
  if (H.length === 5) return [H.map(h => [h])]
  const [a, ...Z] = H
  return Z.flatMap(b => { const [c, ...Y] = Z.filter(x => x !== b); return Y.map(d => [[a, b], [c, d], Y.filter(x => x !== d)]) })
}
// Všechny bloky, ve kterých se žádná dvojice spoluhráčů neopakuje. Při čtyřech tak vyjdou všechna tři rozdělení, při pěti každá dvojice právě jednou.
function bloky(H) {
  const vse = []
  for (const plan of sedeni(H)) (function dal(hotove) {
    if (hotove.length === plan.length) return vse.push(hotove)
    const sedi = plan[hotove.length], [a, ...Z] = H.filter(h => !sedi.includes(h)), byli = spolu(hotove)
    for (const b of Z) { const z = { a: [a, b], b: Z.filter(x => x !== b), sedi }; if (!byli.has(dvojice(z.a)) && !byli.has(dvojice(z.b))) dal([...hotove, z]) }
  })([])
  return vse
}
// Na začátek dá první zápas, ve kterém nesedí nikdo z těch, co seděli teď.
export function navaz(zapasy, sedeli) {
  const i = zapasy.findIndex(z => !z.sedi.some(x => sedeli.includes(x)))
  return i > 0 ? [zapasy[i], ...zapasy.filter((_, j) => j !== i)] : zapasy
}
// Nový blok pro přítomné. dnes = co se ten den už odehrálo, podle toho se vyhýbá stejným dvojicím a dvojímu sezení.
export function blok(H, rating, dnes = [], nahoda = Math.random) {
  if (H.length < NEJMENE || H.length > NEJVIC) throw new RangeError(`Blok jde sestavit pro ${NEJMENE} až ${NEJVIC} hráčů`)
  const byli = spolu(dnes), rozdil = z => Math.abs(sila(z.a, rating) - sila(z.b, rating))
  const klic = B => [[...spolu(B)].filter(p => byli.has(p)).length, +B.reduce((s, z) => s + rozdil(z), 0).toFixed(6), nahoda()]      // zaokrouhlení, aby shoda byla opravdu shoda
  const podle = (x, y) => { const i = x.k.findIndex((v, j) => v !== y.k[j]); return i < 0 ? 0 : x.k[i] - y.k[i] }
  const [nej] = bloky(H).map(B => ({ B, k: klic(B) })).sort(podle)
  const odNejvyrovnanejsiho = nej.B.map(z => ({ z, k: [+rozdil(z).toFixed(6), nahoda()] })).sort(podle).map(x => x.z)
  return navaz(odNejvyrovnanejsiho, serazene(dnes).at(-1)?.sedi ?? [])
}
// Ruční změna sestavy: hráči si prohodí místa, i když jeden z nich sedí. Kdo v zápase nebyl, nahradí toho druhého.
export function prohod(z, x, y) {
  const f = T => T.map(h => h === x ? y : h === y ? x : h)
  return { ...z, a: f(z.a), b: f(z.b), sedi: f(z.sedi) }
}
