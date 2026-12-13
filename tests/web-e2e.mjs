// 웹페이지 끝까지 시험 — 휴대폰 크기 브라우저에서 실제 시트 · 실제 폴링 에이전트로: 채팅 질문 → 답, 회의 녹음 올리기 → 등록, 장부 보기.
// 구글 로그인 창 대신 에이전트 계정의 접근 토큰을 이 시험 브라우저에만 넣는다(파일 · 기록에 남기지 않음).
//   node tests/web-e2e.mjs [--shots <폴더>] [--skip-meeting]
// playwright 는 PLAYWRIGHT_FROM(그 아래 node_modules/playwright 가 있는 폴더)에서 빌려 온다.
import { createRequire } from 'module'
import { execFileSync, spawn } from 'child_process'
import fs from 'fs'
import path from 'path'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const req = createRequire((process.env.PLAYWRIGHT_FROM || process.cwd()) + '/')
const { chromium } = req('playwright')
const arg = (k) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null }
const SHOTS = arg('--shots') || path.join(ROOT, 'tests', 'shots')
const SKIP_MEETING = process.argv.includes('--skip-meeting')
fs.mkdirSync(SHOTS, { recursive: true })

const py = (code) => execFileSync('python3', ['-c', `import sys; sys.path.insert(0, 'tools'); ${code}`], { cwd: ROOT, encoding: 'utf8' }).trim()
const token = py('import g; print(g.access_token())')
const sheet = py('import g; print(g.config()["sheet_id"])')
const PORT = Number(execFileSync('python3', ['-c', 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'], { encoding: 'utf8' }).trim())
const srv = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1'], { cwd: path.join(ROOT, 'web'), stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 800))

let ok = 0, fail = 0
const check = (cond, what) => { if (cond) { ok++; console.log('  ✓', what) } else { fail++; console.log('  ✗', what) } }
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
let page = null
try {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, locale: 'ko-KR', isMobile: true, hasTouch: true })
  await ctx.addInitScript(([t, s]) => {
    localStorage.setItem('ss-auth', JSON.stringify({ access_token: t, exp: Date.now() + 50 * 60000, me: { name: '김도윤', email: '' } }))
    localStorage.setItem('ss-sheet', s)
    window.__browserTts = 0
    if (window.speechSynthesis) speechSynthesis.speak = () => { window.__browserTts++ }
  }, [token, sheet])
  page = await ctx.newPage()
  page.on('pageerror', (e) => { fail++; console.log('  ✗ 페이지 오류:', e.message) })
  await page.goto(`http://127.0.0.1:${PORT}/`)
  await page.waitForSelector('#composer:not([hidden])')
  console.log('1. 채팅 화면')
  await page.waitForSelector('.empty, .pair')
  await page.screenshot({ path: `${SHOTS}/01-chat-empty.png` })
  check(await page.isVisible('#tabs'), '위쪽 탭이 보임')

  console.log('2. 질문 → 답')
  check((await page.textContent('#speak')) === '🔊', '🔊 저절로 틀기가 기본으로 켜져 있음')
  await page.fill('#q', '이번 달 챙길 일 알려줘')
  await page.click('#send')
  await page.waitForSelector('.bubble.a.pending')
  await page.screenshot({ path: `${SHOTS}/02-asking.png` })
  check(true, '보내자마자 「접수 대기」 말풍선')
  const t0 = Date.now()
  await page.waitForFunction(() => document.querySelectorAll('.bubble.a:not(.pending)').length >= 1, null, { timeout: 180000 })
  check(true, `답이 화면에 옴(${Math.round((Date.now() - t0) / 1000)}초)`)
  const ans = await page.textContent('.pair:last-child .bubble.a')
  check(/한결정밀/.test(ans) && /(12-19|12월 19일|12\/19)/.test(ans), '답에 한결정밀 무상 종료(12-19)가 들어 있음')
  check(!/\[음성\]/.test(ans), '화면 답에 [음성] 표시가 남지 않음')
  await page.screenshot({ path: `${SHOTS}/03-answer.png` })
  const t2 = Date.now()
  await page.waitForSelector('.pair:last-child .listen', { timeout: 120000 })
  check(true, `답 음성이 드라이브에 올라와 ▶ 듣기가 생김(답 뒤 ${Math.round((Date.now() - t2) / 1000)}초)`)
  await page.waitForFunction(() => (window.__played || 0) >= 1, null, { timeout: 20000 })
  check(true, '🔊 켜 둔 상태에서 새 답 음성을 저절로 틂(드라이브에서 받아서)')
  check((await page.evaluate(() => window.__browserTts)) === 0, '브라우저 내장 음성은 쓰지 않음')
  await page.screenshot({ path: `${SHOTS}/03b-voice.png` })

  if (!SKIP_MEETING) {
    console.log('3. 회의 녹음 올리기')
    await page.setInputFiles('#file', path.join(ROOT, 'samples', '가상회의-미르화학.m4a'))
    await page.waitForSelector('.sheet #memo')
    await page.fill('.sheet #memo', '미르화학 첫 미팅')
    await page.screenshot({ path: `${SHOTS}/04-upload.png` })
    await page.click('.sheet #doUp')
    await page.waitForSelector('.sheet', { state: 'detached', timeout: 120000 })
    await page.waitForFunction(() => /받아쓰는 중|답을 만드는 중|접수 대기/.test(document.querySelector('.pair:last-child')?.textContent || ''), null, { timeout: 60000 })
    check(/회의 녹음/.test(await page.textContent('.pair:last-child')), '질문 줄에 🎙 회의 녹음 링크')
    await page.waitForFunction(() => /받아쓰는 중|답을 만드는 중/.test(document.querySelector('.pair:last-child')?.textContent || ''), null, { timeout: 60000 })
    await page.screenshot({ path: `${SHOTS}/05-transcribing.png` })
    const t1 = Date.now()
    await page.waitForFunction(() => !document.querySelector('.pair:last-child .bubble.a.pending'), null, { timeout: 600000 })
    const m = await page.textContent('.pair:last-child .bubble.a')
    check(true, `회의 녹음 처리 끝(${Math.round((Date.now() - t1) / 1000)}초)`)
    check(/미르화학/.test(m) && /이슈/.test(m) && /영업기회/.test(m), '답에 미르화학 · 이슈 · 영업기회 등록')
    check(/문서 열기/.test(await page.innerHTML('.pair:last-child .bubble.a')), '회의록 문서 링크')
    await page.evaluate(() => { const m = document.querySelector('#main'); m.scrollTop = m.scrollHeight })
    await page.screenshot({ path: `${SHOTS}/06-meeting-answer.png` })
  }

  console.log('4. 장부 보기')
  for (const [tab, file, expect] of [['이슈', '07-issues', SKIP_MEETING ? null : /미르화학/], ['영업기회', '08-pipeline', /진행 중/], ['회의록', '09-minutes', SKIP_MEETING ? null : /미르화학/], ['고객', '10-customers', /한결정밀/]]) {
    await page.click(`#tabs button[data-v="${tab}"]`)
    await page.waitForSelector('#cards')
    await page.waitForTimeout(300)
    if (expect) check(expect.test(await page.textContent('#main')), `${tab} 탭: ${expect}`)
    await page.screenshot({ path: `${SHOTS}/${file}.png` })
  }
  await page.fill('#find', '미르')
  await page.waitForTimeout(200)
  await page.screenshot({ path: `${SHOTS}/11-find.png` })

  console.log('5. 보드(영업 단계 칸반) → 다음 단계')
  await page.click('#tabs button[data-v="board"]')
  await page.waitForSelector('.board .col')
  const cols = await page.$$eval('.board .col .ch b', (xs) => xs.map((x) => x.textContent))
  check(cols.join(',') === '리드,제안,협상,계약,수금,유지보수,갱신,실주', `단계 열 8개(단계표 그대로): ${cols.join(' · ')}`)
  await page.screenshot({ path: `${SHOTS}/12-board.png` })
  const card = page.locator('.kc', { hasText: '한결정밀' }).filter({ hasText: 'DRM 확장' })
  check((await card.locator('.nx').textContent()).includes('계약'), '한결정밀 카드 단추: ▸ 계약(계약서 초안)')
  await card.locator('.nx').click()
  await page.waitForSelector('.sheet #doUp')
  await page.fill('.sheet #memo', '날인은 12/20 예정')
  await page.screenshot({ path: `${SHOTS}/13-move-confirm.png` })
  await page.click('.sheet #doUp')
  await page.waitForSelector('#composer:not([hidden])')
  const t3 = Date.now()
  await page.waitForFunction(() => /\[단계\]/.test(document.querySelector('.pair:last-child .bubble.q')?.textContent || '') && !document.querySelector('.pair:last-child .bubble.a.pending'), null, { timeout: 600000 })
  const mv = await page.textContent('.pair:last-child .bubble.a')
  check(true, `단계 넘기기 답(${Math.round((Date.now() - t3) / 1000)}초)`)
  check(/계약/.test(mv) && /문서 열기/.test(await page.innerHTML('.pair:last-child .bubble.a')), '답에 계약 단계 · 계약서 문서 링크')
  await page.screenshot({ path: `${SHOTS}/14-move-answer.png` })
  await page.click('#tabs button[data-v="board"]')
  await page.waitForSelector('.board .col')
  await page.waitForTimeout(300)
  const inContract = await page.$$eval('.board .col', (cs) => { const c = cs.find((x) => x.querySelector('.ch b').textContent === '계약'); return c ? c.textContent : '' })
  check(/한결정밀/.test(inContract) && /계약서/.test(inContract), '보드: 한결정밀 카드가 계약 열로, 📄 계약서 초안')
  await page.screenshot({ path: `${SHOTS}/15-board-after.png` })
  const log = py('from sheet import rows; r=rows("단계기록")[1]; print(r[-1][1]["이전 단계"], r[-1][1]["다음 단계"], bool(r[-1][1]["만든 문서"]))')
  check(log === '협상 계약 True', `단계기록 탭: ${log}`)
  const nextTodo = py('from sheet import rows; r=dict(rows("영업기회")[1])[2]; print(r["다음 할 일"])')
  check(nextTodo !== '12/18 최종 견적 회신', `단계를 넘기면 「다음 할 일」도 바뀜: ${nextTodo}`)

  console.log('6. 채팅으로 수금 단계 → 회차 · 계산서 요청')
  await page.click('#tabs button[data-v="chat"]')
  await page.waitForSelector('#composer:not([hidden])')
  await page.fill('#q', '한결정밀 DRM 확장 날인 끝났어. 수금 단계로 넘기고 계약금 청구해 줘')
  await page.click('#send')
  const t4 = Date.now()
  await page.waitForFunction(() => /수금 단계로/.test(document.querySelector('.pair:last-child .bubble.q')?.textContent || '') && !document.querySelector('.pair:last-child .bubble.a.pending'), null, { timeout: 600000 })
  check(true, `수금 답(${Math.round((Date.now() - t4) / 1000)}초)`)
  await page.screenshot({ path: `${SHOTS}/16-billing-answer.png` })
  const bill = py("from sheet import rows; print(';'.join('%s=%d=%s' % (r['회차'], int(float(r['금액(원)'])), r['상태']) for _, r in rows('수금')[1]))")
  check(bill === '계약금=36000000=청구 요청;중도금=48000000=청구 전;잔금=36000000=청구 전', `수금 탭 세 행(코드로 나눈 금액): ${bill}`)
  const memo = py('from sheet import rows; print([r for _, r in rows("계약")[1] if "확장" in str(r.get("계약명"))][0].get("메모"))')
  check(!/날인 전/.test(memo), `「날인 끝났어」가 계약 메모에도: ${memo}`)
} catch (e) {
  fail++
  console.log('  ✗ 멈춤:', e.message.split('\n')[0])
  if (page) await page.screenshot({ path: `${SHOTS}/zz-failed.png` }).catch(() => {})
} finally {
  await browser.close()
  srv.kill()
}
console.log(`\n${ok}개 통과 · ${fail}개 실패 — 화면 사진: ${SHOTS}`)
process.exit(fail ? 1 : 0)
