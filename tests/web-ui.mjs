// 웹페이지 화면 시험(시트에 쓰지 않음) — 넓은 화면 폭 · 이 페이지에서 바로 녹음해 올리기.
// 시트 읽기는 실제 시트 그대로, 「질문」 탭 쓰기와 드라이브 올리기는 가로채서 가짜로 받는다(돌고 있는 에이전트가 맡지 않게).
// 마이크는 Chromium 가짜 장치(삐 소리)를 쓴다.
//   PLAYWRIGHT_FROM=<node_modules/playwright 가 있는 폴더> node tests/web-ui.mjs [--shots <폴더>]
import { createRequire } from 'module'
import { execFileSync, spawn } from 'child_process'
import fs from 'fs'
import path from 'path'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const req = createRequire((process.env.PLAYWRIGHT_FROM || process.cwd()) + '/')
const { chromium } = req('playwright')
const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null }
const SHOTS = arg('--shots') || path.join(ROOT, 'tests', 'shots')
fs.mkdirSync(SHOTS, { recursive: true })

const py = (code) => execFileSync('python3', ['-c', `import sys; sys.path.insert(0, 'tools'); ${code}`], { cwd: ROOT, encoding: 'utf8' }).trim()
const token = py('import g; print(g.access_token())')
const sheet = py('import g; print(g.config()["sheet_id"])')
const PORT = Number(execFileSync('python3', ['-c', 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'], { encoding: 'utf8' }).trim())
const srv = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1'], { cwd: path.join(ROOT, 'web'), stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))

let ok = 0, fail = 0
const check = (cond, what) => { if (cond) { ok++; console.log('  ✓', what) } else { fail++; console.log('  ✗', what) } }
const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'] })

// 쓰기 가로채기: 질문 탭 append · 드라이브 올리기
const writes = { append: [], uploadStart: [], put: [], failNextPut: false }
async function newPage(viewport, mobile) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: mobile ? 2 : 1, locale: 'ko-KR', isMobile: !!mobile, hasTouch: !!mobile, permissions: ['microphone'] })
  await ctx.addInitScript(([t, s]) => {
    localStorage.setItem('ss-auth', JSON.stringify({ access_token: t, exp: Date.now() + 50 * 60000, me: { name: '시험', email: 'test@example.com' } }))
    localStorage.setItem('ss-sheet', s)
    localStorage.setItem('ss-speak', '0')
  }, [token, sheet])
  await ctx.route('https://accounts.google.com/**', (r) => r.fulfill({ status: 200, contentType: 'text/javascript', body: '' }))
  await ctx.route('https://sheets.googleapis.com/**', (r) => {
    if (r.request().method() === 'POST' && /:append/.test(r.request().url())) {
      writes.append.push({ url: decodeURIComponent(r.request().url()), body: JSON.parse(r.request().postData() || '{}') })
      return r.fulfill({ status: 200, contentType: 'application/json', body: '{"updates":{}}' })
    }
    if (r.request().method() !== 'GET') return r.fulfill({ status: 500, body: 'unexpected write' })
    return r.continue()
  })
  await ctx.route('https://www.googleapis.com/upload/drive/**', (r) => {
    const q = r.request()
    if (q.method() === 'POST') {
      writes.uploadStart.push({ headers: q.headers(), body: JSON.parse(q.postData() || '{}') })
      return r.fulfill({ status: 200, headers: { Location: 'https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id=fake', 'Access-Control-Expose-Headers': 'Location', 'Access-Control-Allow-Origin': '*' }, body: '' })
    }
    if (q.method() === 'PUT') {
      if (writes.failNextPut) { writes.failNextPut = false; return r.fulfill({ status: 403, headers: { 'Access-Control-Allow-Origin': '*' }, body: 'no' }) }
      const size = (q.postDataBuffer() || Buffer.alloc(0)).length
      writes.put.push({ size, range: q.headers()['content-range'] })
      return r.fulfill({ status: 200, headers: { 'Access-Control-Allow-Origin': '*' }, contentType: 'application/json', body: JSON.stringify({ id: 'FAKEFILEID0000000000000001', name: 'x' }) })
    }
    return r.fulfill({ status: 200, headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'POST, PUT', 'Access-Control-Allow-Headers': '*' }, body: '' })
  })
  const page = await ctx.newPage()
  page.on('pageerror', (e) => { fail++; console.log('  ✗ 페이지 오류:', e.message) })
  page.on('dialog', (d) => d.accept())
  await page.goto(`http://127.0.0.1:${PORT}/`)
  await page.waitForSelector('#composer:not([hidden])')
  await page.waitForSelector('.empty, .pair')
  return page
}
const box = (page, sel) => page.$eval(sel, (e) => { const r = e.getBoundingClientRect(); return { x: r.x, w: r.width, sw: e.scrollWidth, cw: e.clientWidth } })

try {
  console.log('1. 넓은 화면(1920) — 앱 폭')
  let page = await newPage({ width: 1920, height: 1080 })
  const app = await box(page, '#app')
  check(app.w >= 1900, `앱이 화면 폭을 씀(${Math.round(app.w)}px, 전에는 720)`)
  const bubble = await page.$eval('.pair:last-child .bubble.a, .empty', (e) => { const m = e.closest('main').getBoundingClientRect(); const r = e.getBoundingClientRect(); return { left: r.x - m.x, right: m.right - r.right } })
  check(bubble.left > 500, `채팅 글은 가운데 읽기 좋은 폭(왼쪽 여백 ${Math.round(bubble.left)}px)`)
  const foot = await page.$eval('#q', (e) => e.getBoundingClientRect().width)
  check(foot < 800 && foot > 500, `입력창도 가운데 폭(${Math.round(foot)}px)`)
  await page.screenshot({ path: `${SHOTS}/w1-chat-1920.png` })

  console.log('2. 넓은 화면 — 보드 열이 모두 한 화면에')
  await page.click('#tabs button[data-v="board"]')
  await page.waitForSelector('.board .col')
  const cols = await page.$$eval('.board .col', (xs) => xs.map((x) => x.getBoundingClientRect().width))
  const board = await box(page, '.board')
  check(board.sw <= board.cw + 1, `가로로 밀지 않아도 ${cols.length}열이 다 보임(보드 ${board.cw}px)`)
  check(Math.min(...cols) >= 170, `열 폭 ${Math.round(Math.min(...cols))}px 이상(170 넘음)`)
  await page.screenshot({ path: `${SHOTS}/w2-board-1920.png` })

  console.log('3. 넓은 화면 — 목록은 카드 여러 줄')
  await page.click('#tabs button[data-v="영업기회"]')
  await page.waitForSelector('#cards .rec')
  const xs = await page.$$eval('#cards .rec', (xs) => [...new Set(xs.map((x) => Math.round(x.getBoundingClientRect().x)))].length)
  check(xs >= 3, `카드가 한 줄에 ${xs}개`)
  await page.screenshot({ path: `${SHOTS}/w3-list-1920.png` })
  await page.context().close()

  console.log('4. 휴대폰(390) — 예전 그대로')
  page = await newPage({ width: 390, height: 844 }, true)
  check(Math.round((await box(page, '#app')).w) === 390, '앱 폭 390')
  await page.click('#tabs button[data-v="board"]')
  await page.waitForSelector('.board .col')
  const pc = await page.$eval('.board .col', (e) => e.getBoundingClientRect().width)
  check(Math.round(pc) === 250, `보드 열 250px 그대로(${Math.round(pc)})`)
  await page.screenshot({ path: `${SHOTS}/m1-board-390.png` })
  await page.click('#tabs button[data-v="chat"]')
  await page.waitForSelector('.empty, .pair')

  console.log('5. 🎙 누르면 바로 녹음 → 끝내고 올리기 → 드라이브 + 질문 한 줄')
  await page.click('#mic')
  await page.waitForSelector('.sheet .recnow')
  check(await page.isVisible('#doUp'), '녹음 창이 뜨고 「끝내고 올리기」가 보임')
  await page.waitForTimeout(3200)
  check(/^0:0[3-4]$/.test(await page.textContent('#recT')), `시간이 흐름(${await page.textContent('#recT')})`)
  const lvl = await page.$eval('.level i', (e) => parseFloat(e.style.width) || 0)
  check(lvl > 0, `소리 크기 막대가 움직임(${lvl}%)`)
  await page.screenshot({ path: `${SHOTS}/m2-recording.png` })
  await page.fill('#memo', '시험 미팅')
  await page.click('#doUp')
  await page.waitForSelector('.sheet', { state: 'detached', timeout: 15000 })
  const up = writes.uploadStart.at(-1), put = writes.put.at(-1), ap = writes.append.at(-1)
  check(up && /^audio\/(webm|mp4|ogg)/.test(up.headers['x-upload-content-type']), `드라이브에 소리 파일로 올림(${up && up.headers['x-upload-content-type']})`)
  check(up && /회의 녹음\(\d+초\)\.(webm|m4a|ogg)$/.test(up.body.name) && up.body.parents && up.body.parents[0], `파일 이름 · 「영업 회의록」 폴더(${up && up.body.name})`)
  check(put && put.size > 5000, `녹음 내용이 실림(${put && put.size} 바이트)`)
  const row = ap && ap.body.values[0]
  check(ap && /질문/.test(ap.url) && row[2] === '시험 미팅' && /drive\.google\.com\/file\/d\/FAKEFILEID/.test(row[7]), '「질문」 탭에 메모 + 첨부 링크 한 줄')
  await page.screenshot({ path: `${SHOTS}/m3-uploaded.png` })

  console.log('6. 메모 없이 — 제목은 「회의 녹음 · N초」')
  await page.click('#mic'); await page.waitForSelector('.sheet .recnow'); await page.waitForTimeout(1500)
  await page.click('#doUp'); await page.waitForSelector('.sheet', { state: 'detached', timeout: 15000 })
  check(/^회의 녹음 · \d+초$/.test(writes.append.at(-1).body.values[0][2]), `제목 ${writes.append.at(-1).body.values[0][2]}`)

  console.log('7. 올리기 실패 → 창이 남고 「다시 올리기」 · 「이 기기에 저장」 → 다시 올리면 됨')
  const n0 = writes.append.length
  await page.click('#mic'); await page.waitForSelector('.sheet .recnow'); await page.waitForTimeout(1500)
  writes.failNextPut = true
  await page.click('#doUp')
  await page.waitForSelector('.sheet .save', { timeout: 15000 })
  check((await page.textContent('#doUp')) === '다시 올리기' && writes.append.length === n0, '실패해도 녹음이 남음 — 질문 줄은 아직 없음')
  await page.screenshot({ path: `${SHOTS}/m4-upload-failed.png` })
  await page.click('#doUp')
  await page.waitForSelector('.sheet', { state: 'detached', timeout: 15000 })
  check(writes.append.length === n0 + 1, '다시 올리기로 올라감')

  console.log('8. 버리기 — 아무것도 안 올림')
  const u0 = writes.uploadStart.length
  await page.click('#mic'); await page.waitForSelector('.sheet .recnow'); await page.waitForTimeout(800)
  await page.click('#cancelUp'); await page.waitForSelector('.sheet', { state: 'detached' })
  check(writes.uploadStart.length === u0, '버리면 올리지 않음')

  console.log('9. 파일에서 고르기 — 예전 녹음 파일 올리는 길')
  await page.click('#mic'); await page.waitForSelector('.sheet .recnow')
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.click('#pickFile')])
  check(!!chooser, '파일 고르기 창이 열림')
  const sample = path.join(ROOT, 'samples', fs.readdirSync(path.join(ROOT, 'samples')).find((f) => /\.m4a$/.test(f)))
  await chooser.setFiles(sample)
  await page.waitForSelector('.sheet .file')
  await page.click('#doUp'); await page.waitForSelector('.sheet', { state: 'detached', timeout: 20000 })
  check(/^회의 녹음 · .+\.m4a$/.test(writes.append.at(-1).body.values[0][2]), '고른 파일도 올라감')
  await page.context().close()
} catch (e) {
  fail++; console.log('  ✗ 시험 중단:', e.message)
} finally {
  await browser.close(); srv.kill()
  console.log(`\n통과 ${ok} · 실패 ${fail} — 화면: ${SHOTS}`)
  process.exit(fail ? 1 : 0)
}
