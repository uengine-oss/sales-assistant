// 웹페이지 화면 시험 — 고객 · 이슈 ID 보이기 · 「개발로 보내기」 단추 · 반영 알림 카드(공장 연결). 구글 API 는 모두 가짜(실제 시트 · 토큰에 닿지 않음).
//   PLAYWRIGHT_FROM=<node_modules/playwright 가 있는 폴더> node tests/web-link.mjs [--shots <폴더>]
import { createRequire } from 'module'
import { execFileSync, spawn } from 'child_process'
import fs from 'fs'
import os from 'os'
import path from 'path'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const req = createRequire((process.env.PLAYWRIGHT_FROM || process.cwd()) + '/')
const { chromium } = req('playwright')
const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null }
const SHOTS = arg('--shots') || path.join(ROOT, 'tests', 'shots')
fs.mkdirSync(SHOTS, { recursive: true })

const fx = path.join(os.tmpdir(), 'sales-web-link-fixture.json')
execFileSync('python3', [path.join(ROOT, 'tests', 'make_web_fixture.py'), fx], { cwd: ROOT })
const BOOK = JSON.parse(fs.readFileSync(fx, 'utf8'))

const PORT = Number(execFileSync('python3', ['-c', 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'], { encoding: 'utf8' }).trim())
const srv = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1'], { cwd: path.join(ROOT, 'web'), stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))
let ok = 0, fail = 0
const check = (cond, what) => { if (cond) { ok++; console.log('  ✓', what) } else { fail++; console.log('  ✗', what) } }
const browser = await chromium.launch()
const appended = []

const rows = (tab) => BOOK[tab] || []
const tabOf = (rng) => decodeURIComponent(rng).replace(/^'/, '').replace(/'!.*$/, '').replace(/'$/, '')

async function newPage(viewport, mobile) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: mobile ? 2 : 1, locale: 'ko-KR', isMobile: !!mobile, hasTouch: !!mobile })
  await ctx.addInitScript(() => {
    localStorage.setItem('ss-auth', JSON.stringify({ access_token: 'fake-token', exp: Date.now() + 50 * 60000, me: { name: '영업B', email: 'sales-b@example.com' } }))
    localStorage.setItem('ss-sheet', 'FAKESHEETID00000000000')
    localStorage.setItem('ss-speak', '0')
  })
  await ctx.route('https://accounts.google.com/**', (r) => r.fulfill({ status: 200, contentType: 'text/javascript', body: '' }))
  await ctx.route('https://sheets.googleapis.com/**', (r) => {
    const q = r.request(), url = new URL(q.url())
    const j = (o) => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(o) })
    if (q.method() === 'POST' && /:append/.test(url.pathname)) {
      appended.push({ tab: tabOf(url.pathname.split('/values/')[1].replace(':append', '')), body: JSON.parse(q.postData() || '{}') })
      return j({ updates: {} })
    }
    if (/values:batchGet/.test(url.pathname)) return j({ valueRanges: url.searchParams.getAll('ranges').map((rg) => ({ values: rows(tabOf(rg)) })) })
    if (/\/values\//.test(url.pathname)) return j({ values: rows(tabOf(url.pathname.split('/values/')[1])) })
    return r.fulfill({ status: 500, body: 'unexpected' })
  })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => { fail++; console.log('  ✗ 페이지 오류:', e.message) })
  await page.goto(`http://127.0.0.1:${PORT}/`)
  await page.waitForSelector('#composer')
  return page
}

try {
  for (const [name, vp, mobile] of [['390', { width: 390, height: 844 }, true], ['1280', { width: 1280, height: 800 }, false]]) {
    console.log(`── ${name}px`)
    const page = await newPage(vp, mobile)
    // 1) 채팅 — 반영 알림 카드
    await page.waitForSelector('.notice')
    const nt = await page.$eval('.notice', (e) => e.innerText)
    check(/반영됨/.test(nt) && /IS-0001/.test(nt) && /lite\/mobile-doc-open/.test(nt), '알림 카드에 이슈 ID · change 가 보임')
    check(/보내기는 담당자가 해요/.test(nt) && /안내 초안 복사/.test(nt), '안내 초안이고 보내는 것은 사람이라고 말함')
    check((await page.$$('.notice button')).length === 1, '단추는 복사 하나뿐(자동 발송 단추 없음)')
    await page.screenshot({ path: `${SHOTS}/notice-${name}.png` })
    // 2) 이슈 보기
    await page.click('#tabs button[data-v="이슈"]')
    await page.waitForSelector('.rec .idc')
    const ids = await page.$$eval('.rec .idc', (xs) => xs.map((x) => x.textContent))
    check(ids.join(',') === 'IS-0004,IS-0003,IS-0002,IS-0001', `이슈 카드마다 ID 칩(${ids.join(', ')})`)
    const devs = await page.$$eval('.rec .badge[class*="dev-"]', (xs) => xs.map((x) => x.textContent))
    check(devs.join(',') === '개발 중', `개발 상태 배지(상태와 같으면 한 번만, ${devs.join(', ')})`)
    const btns = await page.$$eval('.rec .devsend', (xs) => xs.map((x) => x.closest('.rec').querySelector('.idc').textContent))
    check(btns.join(',') === 'IS-0004', `「개발로 보내기」는 아직 안 보냈고 고객 ID 가 있는 이슈에만(${btns.join(', ')})`)
    await page.screenshot({ path: `${SHOTS}/issues-${name}.png` })
    // 3) 보내기 창 → 질문 탭 한 줄
    await page.click('.devsend')
    await page.waitForSelector('.sheet #kind')
    const hint = await page.$eval('.sheet .hint', (e) => e.innerText)
    check(/고객 이름은 공장에 나가지 않아요/.test(hint) && /CU-0001/.test(hint), '창에서 고객 이름이 나가지 않는다고 알림')
    await page.screenshot({ path: `${SHOTS}/send-sheet-${name}.png` })
    await page.fill('#memo', '다음 주 전에 필요해요')
    appended.length = 0
    await page.click('#doUp')
    await page.waitForFunction(() => document.querySelector('#tabs button[data-v="chat"].on'))
    check(appended.length === 1 && appended[0].tab === '질문', '「질문」 탭에만 한 줄을 씀(공장 시트에 직접 쓰지 않음)')
    const row = appended[0].body.values[0]
    check(row[2] === '[개발로 보내기] IS-0004 · 개발 — 보고서 인쇄 글꼴이 깨져요(이슈 5행) / 다음 주 전에 필요해요', `질문 줄 모양: ${row[2]}`)
    check(row[6] === 'sales-b@example.com', '보낸 사람의 메일이 함께(공장 역할 확인용)')
    // 4) 고객 보기 — ID 칩
    await page.click('#tabs button[data-v="고객"]')
    await page.waitForSelector('.rec .idc')
    check((await page.$eval('.rec .idc', (e) => e.textContent)) === 'CU-0001', '고객 카드에 고객 ID')
    await page.close()
  }
} finally {
  await browser.close()
  srv.kill()
}
console.log(`\n${ok} 통과 · ${fail} 실패`)
process.exit(fail ? 1 : 0)
