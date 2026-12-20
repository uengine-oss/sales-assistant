// 영업 비서 웹페이지 — 구글 로그인 + 「보는 사람의 시트 권한」으로 시트를 읽고 쓴다. Apps Script · 팀 키 · 서버 없음.
//   · 채팅: 질문을 「질문」 탭에 한 줄로 적고, 폴링 에이전트(이 PC 의 Claude Code)가 그 줄 오른쪽에 단 답을 몇 초마다 읽어 보여 준다.
//   · 회의 녹음: 드라이브 「영업 회의록」 폴더(설정 탭에 적힌 폴더)에 올리고, 「질문」 탭에 첨부 링크와 함께 한 줄 — 에이전트가 받아쓰고 등록한다.
//   · 답 음성: 폴링 에이전트가 이 맥의 Qwen3-TTS 로 만든 음성을 드라이브 「영업 음성」 폴더에 올리고 「음성」 칸에 링크를 적는다 — 여기서 받아 튼다
//     (🔊 켜 두면 새 답이 오자마자 저절로). 브라우저 내장 음성은 쓰지 않는다(12-13 사용자 「품질이 너무 안 나옴」).
//   · 보드: 영업 단계 칸반 — 열은 시트 「단계」 탭(회사마다 다른 단계표), 카드는 「영업기회」 한 줄. 카드의 「▸ 다음 단계」는 시트를 직접 고치지 않고
//     「질문」 탭에 「[단계] …」 한 줄을 올린다 — 오케스트레이터(pipeline 스킬)가 그 단계의 문서를 만들고 단계 · 단계기록을 남긴다.
//   · 장부 보기: 영업기회 · 고객 · 이슈 · 활동 · 회의록 · 계약 탭을 읽기 전용 목록으로.
// 설정: index.html 의 window.SALES_CONFIG = { clientId, domain } — 구글 OAuth 웹 클라이언트(이 페이지 주소가 「승인된 자바스크립트 원본」).
// 시트: 처음 한 번 주소를 붙여 넣거나 ?sheet=<주소 또는 ID> 링크로 연다(이 기기에 기억). 시트를 공유받지 못한 계정은 아무것도 못 본다.
(function () {
  'use strict'
  var CFG = Object.assign({ clientId: '', domain: '', title: '영업 비서' }, window.SALES_CONFIG || {})
  var SCOPES = 'https://www.googleapis.com/auth/spreadsheets https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/drive.readonly openid email profile'
  var SILENT = 'data:audio/wav;base64,UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YSADAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA=='
  var API = 'https://sheets.googleapis.com/v4/spreadsheets/'
  var K = { auth: 'ss-auth', sheet: 'ss-sheet', speak: 'ss-speak', state: 'ss-oauth-state' }
  var VIEWS = [['chat', '채팅'], ['board', '보드'], ['영업기회', '영업기회'], ['고객', '고객'], ['이슈', '이슈'], ['영업활동', '활동'], ['회의록', '회의록'], ['계약', '계약'], ['지원이력', '지원']]
  var $ = function (s, el) { return (el || document).querySelector(s) }
  var app = $('#app')
  var auth = load(K.auth)
  var view = 'chat', chatRows = [], seenVoice = {}, firstLoad = true, timer = null, busy = false, factoryOn = false
  var speakOn = localStorage.getItem(K.speak) !== '0' // (기본은 켬 — 이동 중에 듣는 앱)
  var player = new Audio(), unlocked = false, voiceUrl = {}, playingRow = null

  function load(k) { try { var v = JSON.parse(localStorage.getItem(k) || 'null'); return v && v.exp > Date.now() + 60000 ? v : null } catch (e) { return null } }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] }) }
  function nowKst() { return new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16).replace('T', ' ') }
  function sheetId() { return localStorage.getItem(K.sheet) || '' }
  function idFrom(s) { var m = /\/d\/([A-Za-z0-9_-]{20,})/.exec(s || ''); return m ? m[1] : (/^[A-Za-z0-9_-]{20,}$/.test(String(s || '').trim()) ? String(s).trim() : '') }

  // ---------- 시트 고르기(?sheet= 링크 또는 붙여 넣기) ----------
  ;(function () {
    var p = new URLSearchParams(location.search).get('sheet')
    if (p && idFrom(p)) { localStorage.setItem(K.sheet, idFrom(p)); history.replaceState(null, '', location.pathname + location.hash) }
  })()

  // ---------- 로그인(Google Identity Services — 팝업, 아이폰 홈 화면 앱은 되돌아오기) ----------
  var IOS_APP = window.navigator.standalone === true
  var client = null
  function signIn() {
    if (IOS_APP || CFG.signIn === 'redirect') return redirectSignIn()
    if (!(window.google && google.accounts && google.accounts.oauth2)) return gate('구글 로그인을 불러오는 중이에요 — 잠시 뒤 다시 눌러 주세요.')
    if (!client) client = google.accounts.oauth2.initTokenClient({ client_id: CFG.clientId, scope: SCOPES, hd: CFG.domain || undefined,
      include_granted_scopes: true, callback: onToken, error_callback: function (e) { gate('로그인하지 못했어요 — ' + ((e && (e.message || e.type)) || '창이 닫혔어요')) } })
    client.requestAccessToken({ prompt: '', login_hint: (auth && auth.me && auth.me.email) || undefined })
  }
  function redirectSignIn() {
    var a = new Uint8Array(16); crypto.getRandomValues(a)
    var st = Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2) }).join('')
    sessionStorage.setItem(K.state, st)
    var q = { client_id: CFG.clientId, redirect_uri: location.origin + location.pathname, response_type: 'token', scope: SCOPES, include_granted_scopes: 'true', state: st, prompt: 'select_account' }
    if (CFG.domain) q.hd = CFG.domain
    location.assign('https://accounts.google.com/o/oauth2/v2/auth?' + new URLSearchParams(q).toString())
  }
  function takeRedirect() {
    var h = location.hash || ''
    if (!/(?:^#|&)(?:access_token|error)=/.test(h)) return false
    var p = new URLSearchParams(h.slice(1)), want = sessionStorage.getItem(K.state)
    sessionStorage.removeItem(K.state)
    history.replaceState(null, '', location.pathname + location.search)
    if (!want || p.get('state') !== want) { gate('로그인 응답을 확인하지 못했어요 — 다시 로그인해 주세요.'); return true }
    onToken(p.get('error') ? { error: p.get('error') } : { access_token: p.get('access_token'), expires_in: p.get('expires_in'), scope: p.get('scope') })
    return true
  }
  function onToken(r) {
    if (!r || r.error || !r.access_token) return gate('로그인하지 못했어요 — ' + ((r && r.error) || '알 수 없는 오류'))
    var t = { access_token: r.access_token, exp: Date.now() + (Number(r.expires_in) || 3600) * 1000, scope: String(r.scope || SCOPES) }
    fetch('https://www.googleapis.com/oauth2/v3/userinfo', { headers: { Authorization: 'Bearer ' + t.access_token } })
      .then(function (x) { return x.json() })
      .then(function (u) {
        if (CFG.domain && String(u.email || '').split('@')[1] !== CFG.domain) return gate(CFG.domain + ' 계정으로만 들어올 수 있어요.')
        t.me = { email: String(u.email || ''), name: String(u.name || u.email || '').trim() }
        auth = t
        localStorage.setItem(K.auth, JSON.stringify(t))
        start()
      }, function () { gate('사용자 정보를 읽지 못했어요 — 다시 로그인해 주세요.') })
  }
  function signOut() {
    try { if (auth) google.accounts.oauth2.revoke(auth.access_token, function () {}) } catch (e) {}
    localStorage.removeItem(K.auth); auth = null; gate()
  }

  // ---------- 시트 호출 ----------
  function api(path, opt) {
    if (!auth || auth.exp < Date.now() + 30000) { auth = null; gate('로그인 시간이 지났어요 — 다시 로그인해 주세요.'); return Promise.reject(new Error('auth')) }
    opt = opt || {}
    var h = { Authorization: 'Bearer ' + auth.access_token }
    if (opt.body) h['Content-Type'] = 'application/json'
    return fetch(API + sheetId() + path, { method: opt.method || 'GET', headers: h, body: opt.body ? JSON.stringify(opt.body) : undefined })
      .then(function (r) {
        if (r.status === 401) { auth = null; localStorage.removeItem(K.auth); gate('로그인 시간이 지났어요 — 다시 로그인해 주세요.'); throw new Error('auth') }
        if (r.status === 403 || r.status === 404) { noAccess(); throw new Error('access') }
        if (!r.ok) throw new Error('시트가 답하지 않았어요(' + r.status + ')')
        return r.json()
      })
  }
  function rng(tab, a1) { return encodeURIComponent("'" + tab + "'" + (a1 ? '!' + a1 : '')) }
  function readTab(tab) {
    return api('/values/' + rng(tab, 'A1:Z') + '?valueRenderOption=UNFORMATTED_VALUE&dateTimeRenderOption=FORMATTED_STRING').then(function (j) {
      var v = j.values || [], head = (v[0] || []).map(function (x) { return String(x).trim() }), out = []
      for (var i = 1; i < v.length; i++) {
        var r = v[i] || []
        if (!r.some(function (c) { return String(c).trim() })) continue
        var o = { _row: i + 1 }
        head.forEach(function (h, j) { if (h) o[h] = r[j] == null ? '' : r[j] })
        out.push(o)
      }
      return { head: head, rows: out }
    })
  }
  function readMany(tabs) {
    // 여러 탭을 한 번에(분당 읽기 한도를 아끼려고)
    var q = tabs.map(function (t) { return 'ranges=' + rng(t, 'A1:Z') }).join('&')
    return api('/values:batchGet?' + q + '&valueRenderOption=UNFORMATTED_VALUE&dateTimeRenderOption=FORMATTED_STRING').then(function (j) {
      var out = {}
      ;(j.valueRanges || []).forEach(function (vr, k) {
        var v = vr.values || [], head = (v[0] || []).map(function (x) { return String(x).trim() }), rows = []
        for (var i = 1; i < v.length; i++) {
          var r = v[i] || []
          if (!r.some(function (c) { return String(c).trim() })) continue
          var o = { _row: i + 1 }
          head.forEach(function (h, j) { if (h) o[h] = r[j] == null ? '' : r[j] })
          rows.push(o)
        }
        out[tabs[k]] = { head: head, rows: rows }
      })
      return out
    })
  }
  function append(tab, row) {
    return api('/values/' + rng(tab, 'A1') + ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS', { method: 'POST', body: { values: [row] } })
  }

  // ---------- 화면 뼈대 ----------
  function gate(msg) {
    stopTimer()
    app.innerHTML = '<div class="gate"><div class="logo">💬</div><h1>' + esc(CFG.title) + '</h1>' +
      '<p>구글 계정으로 로그인하면 영업 관리 시트를 그대로 씁니다.<br>시트를 공유받은 사람만 들어올 수 있어요.</p>' +
      '<button class="primary" id="login">Google 계정으로 로그인</button>' + (msg ? '<p class="err">' + esc(msg) + '</p>' : '') + '</div>'
    $('#login').onclick = signIn
  }
  function askSheet(msg) {
    stopTimer()
    app.innerHTML = '<div class="gate"><div class="logo">📗</div><h1>어느 시트를 쓸까요?</h1>' +
      '<p>영업 관리 구글 시트의 주소를 붙여 넣어 주세요. 이 기기에 기억합니다.</p>' +
      '<input id="sheetUrl" placeholder="https://docs.google.com/spreadsheets/d/…" autocomplete="off">' +
      '<button class="primary" id="useSheet">이 시트 쓰기</button>' + (msg ? '<p class="err">' + esc(msg) + '</p>' : '') + '</div>'
    $('#useSheet').onclick = function () {
      var id = idFrom($('#sheetUrl').value)
      if (!id) return askSheet('시트 주소가 아니에요 — docs.google.com/spreadsheets/d/… 로 시작하는 주소를 붙여 넣어 주세요.')
      localStorage.setItem(K.sheet, id); start()
    }
  }
  function noAccess() {
    askSheet((auth && auth.me ? auth.me.name + ' 계정으로는' : '이 계정으로는') + ' 이 시트를 열 수 없어요 — 시트 주인에게 공유(편집자)를 부탁하거나 다른 시트 주소를 넣어 주세요.')
  }
  function shell() {
    app.innerHTML =
      '<header><div class="top"><b>' + esc(CFG.title) + '</b><span class="sp"></span>' +
      '<button class="icon" id="speak" title="새 답 음성을 저절로 틀기">' + (speakOn ? '🔊' : '🔇') + '</button>' +
      '<button class="icon" id="menuBtn" title="메뉴">⋯</button></div>' +
      '<nav id="tabs">' + VIEWS.map(function (v) { return '<button data-v="' + v[0] + '"' + (v[0] === view ? ' class="on"' : '') + '>' + v[1] + '</button>' }).join('') + '</nav>' +
      '<div id="menu" hidden><div class="who">' + esc(auth.me.name) + '</div>' +
      '<a href="https://docs.google.com/spreadsheets/d/' + esc(sheetId()) + '/edit" target="_blank" rel="noopener">시트 열기</a>' +
      '<button id="changeSheet">다른 시트 쓰기</button><button id="logout">로그아웃</button></div></header>' +
      '<main id="main"></main>' +
      '<footer id="composer"' + (view === 'chat' ? '' : ' hidden') + '>' +
      '<button class="icon" id="mic" title="회의 녹음 — 누르면 바로 녹음">🎙</button>' +
      '<textarea id="q" rows="1" placeholder="무엇이든 물어보세요"></textarea>' +
      '<button class="primary" id="send">보내기</button>' +
      '<input type="file" id="file" accept="audio/*,video/*,.m4a,.mp3,.wav,.aac,.ogg,.webm" hidden></footer>'
    $('#tabs').onclick = function (e) { var b = e.target.closest('button'); if (b) go(b.getAttribute('data-v')) }
    $('#menuBtn').onclick = function () { $('#menu').hidden = !$('#menu').hidden }
    $('#logout').onclick = signOut
    $('#changeSheet').onclick = function () { localStorage.removeItem(K.sheet); askSheet() }
    $('#speak').onclick = toggleSpeak
    $('#send').onclick = function () { unlock(); send() }
    $('#mic').onclick = function () { unlock(); startRecording() }
    $('#file').onchange = function () { var f = this.files[0]; this.value = ''; if (f) confirmUpload(f) }
    var q = $('#q')
    q.oninput = function () { q.style.height = 'auto'; q.style.height = Math.min(q.scrollHeight, 140) + 'px' }
    q.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !/Mobi/.test(navigator.userAgent)) { e.preventDefault(); send() } }
  }
  function go(v) {
    view = v
    Array.prototype.forEach.call(document.querySelectorAll('#tabs button'), function (b) { b.classList.toggle('on', b.getAttribute('data-v') === v) })
    $('#composer').hidden = v !== 'chat'
    $('#menu').hidden = true
    $('#main').className = v === 'chat' ? 'chat' : v === 'board' ? 'boardv' : 'listv'
    $('#main').innerHTML = '<div class="loading">불러오는 중…</div>'
    if (v === 'chat') { firstLoad = true; refreshChat() } else if (v === 'board') { stopTimer(); showBoard() } else { stopTimer(); showTab(v) }
  }
  function start() {
    if (!auth) return gate()
    if (!sheetId()) return askSheet()
    shell(); go(view)
  }

  // ---------- 채팅 ----------
  function stopTimer() { if (timer) { clearTimeout(timer); timer = null } }
  function schedule() {
    stopTimer()
    if (view !== 'chat') return
    var pending = chatRows.some(function (r) { return r['질문자'] === auth.me.name && ((r['상태'] !== '완료' && r['상태'] !== '오류') || waitingVoice(r)) })
    timer = setTimeout(refreshChat, document.hidden ? 30000 : pending ? 3000 : 10000)
  }
  function refreshChat() {
    if (busy) return schedule()
    busy = true
    readTab('질문').then(function (t) {
      busy = false
      chatRows = t.rows.slice(-80)
      renderChat()
      schedule()
    }, function (e) { busy = false; if (e.message !== 'auth' && e.message !== 'access') { toast(e.message); schedule() } })
  }
  function status(r) {
    var s = String(r['상태'] || '')
    if (s === '완료' || s === '오류') return ''
    if (s === '받아쓰는 중') return '녹음을 받아쓰는 중…'
    if (s === '처리 중') return '답을 만드는 중…'
    return '접수 대기 중…'
  }
  function fmtAnswer(s) {
    var h = esc(s)
    h = h.replace(/(https?:\/\/[^\s<)]+)/g, function (u) { var label = /docs\.google\.com\/document/.test(u) ? '📄 문서 열기' : /drive\.google\.com/.test(u) ? '📁 파일 열기' : u; return '<a href="' + u + '" target="_blank" rel="noopener">' + label + '</a>' })
    h = h.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    return h.split('\n').map(function (l) { return /^\s*[-•]\s+/.test(l) ? '<div class="li">' + l.replace(/^\s*[-•]\s+/, '') + '</div>' : l ? '<div>' + l + '</div>' : '<div class="gap"></div>' }).join('')
  }
  function renderChat() {
    var main = $('#main'), nearBottom = main.scrollHeight - main.scrollTop - main.clientHeight < 120
    if (!chatRows.length) {
      main.innerHTML = '<div class="empty"><p>질문을 적으면 시트의 「질문」 탭에 올라가고, 몇 초 뒤 영업 비서가 답을 답니다.</p>' +
        ['이번 달 챙길 일 알려줘', '한결정밀 어떻게 돼 가?', '담당자별 영업 현황', '오늘 새빛에너지 방문했어 — 견적 요청 받음'].map(function (x) { return '<button class="chip">' + esc(x) + '</button>' }).join('') +
        '<p class="hint">🎙 단추를 누르면 바로 회의를 녹음하고, 끝내면 드라이브에 올려 받아쓴 뒤 고객 · 이슈 · 영업기회를 알아서 등록합니다.</p></div>'
      Array.prototype.forEach.call(main.querySelectorAll('.chip'), function (b) { b.onclick = function () { $('#q').value = b.textContent; $('#q').focus() } })
      return
    }
    main.innerHTML = chatRows.map(function (r) {
      if (r['질문자'] === '공장 연결' && /^\[반영\]/.test(String(r['질문'] || ''))) return noticeCard(r)
      var mine = r['질문자'] === auth.me.name
      var att = r['첨부'] ? '<a class="att" href="' + esc(r['첨부']) + '" target="_blank" rel="noopener">🎙 회의 녹음</a>' : ''
      var st = status(r)
      var ans = st ? '<div class="bubble a pending"><span class="dot"></span>' + st + '</div>'
        : '<div class="bubble a' + (r['상태'] === '오류' ? ' error' : '') + '">' + fmtAnswer(r['답변']) +
          '<div class="meta">' + esc(String(r['답변 시각'] || '').slice(5)) + voiceButton(r) + '</div></div>'
      return '<div class="pair"><div class="bubble q' + (mine ? ' mine' : '') + '"><div class="meta">' + esc(r['질문자']) + ' · ' + esc(String(r['시각']).slice(5)) + '</div>' +
        esc(r['질문']) + att + '</div>' + ans + '</div>'
    }).join('')
    Array.prototype.forEach.call(main.querySelectorAll('.copydraft'), function (b) {
      b.onclick = function () {
        var r = chatRows.filter(function (x) { return String(x._row) === b.getAttribute('data-row') })[0]
        var text = r ? String(r['답변'] || '').replace(/^\[[^\n]*\]\n/, '') : ''
        var done = function () { toast('안내 초안을 복사했어요 — 고객에게 보내는 것은 담당자가 합니다') }
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { toast('복사하지 못했어요 — 글을 길게 눌러 복사해 주세요') })
        else toast('이 브라우저는 복사를 못 해요 — 글을 길게 눌러 복사해 주세요')
      }
    })
    Array.prototype.forEach.call(main.querySelectorAll('.listen'), function (b) {
      b.onclick = function () {
        unlock()
        var r = chatRows.filter(function (x) { return String(x._row) === b.getAttribute('data-row') })[0]
        if (!r) return
        if (playingRow === r._row && !player.paused) { player.pause(); return }
        playVoice(r, false)
      }
    })
    // 이번에 새로 도착한 내 답 음성은 저절로(🔊 켜 두었을 때)
    chatRows.forEach(function (r) {
      if (r['음성'] && !seenVoice[r._row]) { seenVoice[r._row] = true; if (!firstLoad && speakOn && r['질문자'] === auth.me.name) playVoice(r, true) }
    })
    if (firstLoad || nearBottom) main.scrollTop = main.scrollHeight
    firstLoad = false
  }
  // 공장 「반영 알림」 — 공장에서 만든 change 가 반영되면 영업 비서가 [반영] 줄과 고객 안내 초안을 올린다(보내기는 사람)
  function noticeCard(r) {
    var parts = String(r['질문']).replace(/^\[반영\]\s*/, '').split(' · ')
    var body = String(r['답변'] || '').replace(/^\[[^\n]*\]\n/, '')
    return '<div class="pair"><div class="notice"><div class="nh"><span class="nb">🚀 반영됨</span><span class="idc">' + esc(parts[0]) + '</span>' +
      '<span class="muted">' + esc(String(r['시각'] || '').slice(5)) + '</span></div>' +
      '<div class="nt">' + esc(parts.slice(2).join(' · ')) + '</div>' +
      '<div class="nk">' + esc(parts[1] || '') + '</div>' +
      '<div class="draft">' + esc(body).replace(/\n/g, '<br>') + '</div>' +
      '<div class="na"><button class="copydraft" data-row="' + r._row + '">📋 안내 초안 복사</button><span class="muted">초안이에요 — 보내기는 담당자가 해요</span></div></div></div>'
  }
  function send() {
    var q = $('#q'), text = q.value.trim()
    if (!text) return
    q.value = ''; q.style.height = 'auto'
    var row = [nowKst(), auth.me.name, text, '', '', '', auth.me.email, '']
    chatRows.push({ _row: 'new', '시각': row[0], '질문자': row[1], '질문': text, '상태': '' })
    renderChat(); $('#main').scrollTop = $('#main').scrollHeight
    append('질문', row).then(function () { refreshChat() }, function (e) { if (e.message !== 'auth') toast('보내지 못했어요 — ' + e.message) })
  }

  // ---------- 회의 녹음(이 페이지에서 바로 녹음 → 드라이브 → 질문 탭 한 줄) ----------
  // 🎙 를 누르면 곧바로 녹음하고, 「끝내고 올리기」로 드라이브 「영업 회의록」 폴더에 저절로 올린다
  // (12-14 사용자 「음성 버튼을 누르면 곧바로 녹음할 줄 알았어 — 녹음해서 알아서 구글 드라이브에 올리면 좋겠다」).
  // 이미 있는 녹음 파일은 녹음 창의 「파일에서 고르기」로. 올리기가 실패해도 녹음은 버리지 않고 「다시 올리기」.
  var REC_TYPES = [['audio/webm;codecs=opus', '.webm'], ['audio/mp4', '.m4a'], ['audio/webm', '.webm'], ['audio/ogg;codecs=opus', '.ogg']]
  function clock(s) { s = Math.floor(s); return Math.floor(s / 60) + ':' + ('0' + s % 60).slice(-2) }
  function spoken(s) { s = Math.max(1, Math.round(s)); var m = Math.floor(s / 60); return (m ? m + '분 ' : '') + (s % 60 || !m ? s % 60 + '초' : '') }
  function startRecording() {
    if (!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder)) {
      toast('이 브라우저는 바로 녹음을 못 해요 — 녹음 파일을 골라 주세요'); return $('#file').click()
    }
    var pick = REC_TYPES.filter(function (t) { return MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t[0]) })[0] || ['', '.webm']
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      try { recordSheet(stream, pick) } catch (e) {
        stream.getTracks().forEach(function (t) { t.stop() })
        toast('이 브라우저에서 녹음을 시작하지 못했어요 — 녹음 파일을 골라 주세요'); $('#file').click()
      }
    }, function (e) {
      toast(e && e.name === 'NotAllowedError' ? '마이크를 쓸 수 없어요 — 브라우저 설정에서 이 페이지의 마이크를 허용해 주세요' : '마이크를 열지 못했어요 — ' + ((e && e.message) || e))
    })
  }
  function recordSheet(stream, pick) {
    var rec = new MediaRecorder(stream, pick[0] ? { mimeType: pick[0], audioBitsPerSecond: 64000 } : undefined)
    var chunks = [], blob = null, wanted = '', t0 = Date.now(), secs = 0, tick = null, lock = null, raf = null, ac = null
    var guard = function (e) { e.preventDefault(); e.returnValue = '' }
    var d = document.createElement('div')
    d.className = 'sheet'
    d.innerHTML = '<div class="card"><h3>회의 녹음</h3>' +
      '<div class="recnow"><span class="recdot"></span><b id="recT">0:00</b><span class="level"><i></i></span></div>' +
      '<input id="memo" placeholder="메모(선택) — 예: 미르화학 첫 미팅">' +
      '<p class="hint" id="recHint">녹음하는 동안 이 화면을 켜 두세요(화면이 꺼지면 녹음이 멈출 수 있어요). 끝내면 드라이브 「영업 회의록」 폴더에 저절로 올라가고, 영업 비서가 받아써서 고객 · 이슈 · 영업기회 · 활동을 등록합니다.</p>' +
      '<div class="row"><button class="linkbtn" id="pickFile">파일에서 고르기</button><button id="cancelUp">버리기</button><button class="primary" id="doUp">끝내고 올리기</button></div>' +
      '<div class="bar" hidden><i></i></div></div>'
    document.body.appendChild(d)
    window.addEventListener('beforeunload', guard)
    tick = setInterval(function () { secs = (Date.now() - t0) / 1000; $('#recT', d).textContent = clock(secs) }, 500)
    try { if (navigator.wakeLock) navigator.wakeLock.request('screen').then(function (l) { lock = l }, function () {}) } catch (e) {}
    try { // 소리 크기 막대 — 마이크가 제대로 듣는지 눈으로 확인
      ac = new (window.AudioContext || window.webkitAudioContext)()
      var an = ac.createAnalyser(), buf = new Uint8Array(512)
      an.fftSize = 512; ac.createMediaStreamSource(stream).connect(an); if (ac.resume) ac.resume()
      var draw = function () {
        an.getByteTimeDomainData(buf)
        var sq = 0; for (var i = 0; i < buf.length; i++) { var x = (buf[i] - 128) / 128; sq += x * x }
        $('.level i', d).style.width = Math.min(100, Math.round(Math.sqrt(sq / buf.length) * 400)) + '%'
        raf = requestAnimationFrame(draw)
      }
      draw()
    } catch (e) {}
    var release = function () {
      clearInterval(tick); if (raf) cancelAnimationFrame(raf)
      try { if (ac) ac.close() } catch (e) {}
      stream.getTracks().forEach(function (t) { t.stop() })
      if (lock) { lock.release().catch(function () {}); lock = null }
      $('.level i', d).style.width = '0'
    }
    var done = function () { window.removeEventListener('beforeunload', guard); d.remove() }
    var sendIt = function () {
      if (!blob || !blob.size) { done(); return toast('녹음된 소리가 없어요 — 다시 녹음해 주세요') }
      var file = new File([blob], '회의 녹음(' + spoken(secs) + ')' + pick[1], { type: blob.type })
      sendRecording(file, $('#memo', d).value.trim(), d, '회의 녹음 · ' + spoken(secs), done, true)
    }
    rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data) }
    rec.onstop = function () {
      secs = (Date.now() - t0) / 1000
      release()
      blob = new Blob(chunks, { type: String(rec.mimeType || pick[0] || 'audio/webm').split(';')[0] })
      if (wanted === 'discard') return done()
      if (wanted === 'upload') return sendIt()
      // 사람이 끝내지 않았는데 멈춤(화면 꺼짐 · 전화 · 다른 앱이 마이크를 가져감) — 지금까지 녹음한 것은 살려 둔다
      $('.recnow', d).classList.add('stopped')
      $('#recT', d).textContent = clock(secs)
      $('#recHint', d).textContent = '녹음이 멈췄어요(화면이 꺼졌거나 다른 앱이 마이크를 썼어요). 지금까지 녹음한 ' + spoken(secs) + '을 올릴 수 있어요.'
      $('#doUp', d).textContent = '올리기'
    }
    stream.getAudioTracks().forEach(function (t) { t.onended = function () { if (rec.state !== 'inactive') rec.stop() } })
    $('#doUp', d).onclick = function () {
      if (rec.state === 'inactive') return sendIt()
      wanted = 'upload'; $('#doUp', d).disabled = true; rec.stop()
    }
    $('#cancelUp', d).onclick = function () {
      if (secs > 5 && !confirm('녹음한 ' + spoken(secs) + '을 버릴까요?')) return
      wanted = 'discard'; if (rec.state === 'inactive') done(); else rec.stop()
    }
    $('#pickFile', d).onclick = function () {
      if (secs > 5 && !confirm('지금 녹음을 버리고 파일을 고를까요?')) return
      wanted = 'discard'; if (rec.state === 'inactive') done(); else rec.stop()
      $('#file').click()
    }
    rec.start(1000)
  }
  function confirmUpload(file) {
    var mb = (file.size / 1048576).toFixed(1)
    var d = document.createElement('div')
    d.className = 'sheet'
    d.innerHTML = '<div class="card"><h3>회의 녹음 올리기</h3><p class="file">🎙 ' + esc(file.name) + ' · ' + mb + 'MB</p>' +
      '<input id="memo" placeholder="메모(선택) — 예: 미르화학 첫 미팅">' +
      '<p class="hint">드라이브 「영업 회의록」 폴더에 올리면, 영업 비서가 받아써서 고객 · 이슈 · 영업기회 · 활동을 등록하고 회의록 문서를 만듭니다.</p>' +
      '<div class="row"><button id="cancelUp">취소</button><button class="primary" id="doUp">올리기</button></div><div class="bar" hidden><i></i></div></div>'
    document.body.appendChild(d)
    $('#cancelUp', d).onclick = function () { d.remove() }
    $('#doUp', d).onclick = function () { sendRecording(file, $('#memo', d).value.trim(), d, '회의 녹음 · ' + file.name, function () { d.remove() }) }
  }
  function sendRecording(file, memo, d, title, done, recorded) {
    // 드라이브에 올리고 「질문」 탭에 첨부 링크와 한 줄. 실패해도 창을 닫지 않는다 — 「다시 올리기」, 이 페이지에서 녹음한 것은 「이 기기에 저장」도
    // (긴 회의 중에 로그인 시간(1시간)이 지나도 녹음을 잃지 않게: 먼저 다시 로그인하고 같은 창에서 올린다).
    var btns = d.querySelectorAll('.row button')
    var hold = function (on) { Array.prototype.forEach.call(btns, function (b) { b.disabled = on }) }
    var failed = function (msg) {
      hold(false); $('.bar', d).hidden = true; $('#doUp', d).textContent = '다시 올리기'
      if (recorded && !$('.save', d)) {
        var a = document.createElement('a'); a.className = 'save att'; a.href = URL.createObjectURL(file); a.download = file.name
        a.textContent = '⬇ 이 기기에 저장(나중에 「파일에서 고르기」로 올릴 수 있어요)'; $('.card', d).appendChild(a)
      }
      toast(msg)
    }
    if (!auth || auth.exp < Date.now() + 60000) {
      auth = null
      // 되돌아오기 로그인(아이폰 홈 화면 앱)은 페이지를 떠나 녹음이 사라진다 — 그때는 먼저 기기에 저장하게 한다
      if (IOS_APP || CFG.signIn === 'redirect') {
        if (d.warned) return redirectSignIn()
        d.warned = true
        return failed('로그인 시간이 지났어요 — 먼저 「이 기기에 저장」을 누르고, 「다시 올리기」를 누르면 로그인 화면으로 갑니다')
      }
      signIn()
      return failed('로그인 시간이 지났어요 — 다시 로그인한 뒤 「다시 올리기」를 눌러 주세요(녹음은 그대로 있어요)')
    }
    hold(true); $('.bar', d).hidden = false; $('.bar i', d).style.width = '0'; $('#doUp', d).textContent = '올리는 중…'
    folderId().then(function (fid) {
      return upload(file, fid, function (p) { $('.bar i', d).style.width = Math.round(p * 100) + '%' })
    }).then(function (f) {
      return append('질문', [nowKst(), auth.me.name, memo || title, '', '', '', auth.me.email, 'https://drive.google.com/file/d/' + f.id + '/view'])
    }).then(function () { done(); toast('올렸어요 — 받아쓰기가 끝나면 답이 달립니다.'); refreshChat() },
      function (e) { failed(e.message === 'auth' ? '로그인 시간이 지났어요 — 다시 로그인한 뒤 「다시 올리기」를 눌러 주세요(녹음은 그대로 있어요)' : '올리지 못했어요 — ' + e.message) })
  }
  function folderId() {
    return readTab('설정').then(function (t) {
      var r = t.rows.filter(function (x) { return x['항목'] === '회의록 폴더' })[0]
      if (!r || !r['값']) throw new Error('설정 탭에 「회의록 폴더」가 없어요 — 관리자에게 알려 주세요.')
      return String(r['값'])
    })
  }
  function upload(file, folder, onProgress) {
    var CH = 8 * 1024 * 1024, size = file.size, type = file.type || 'audio/mp4'
    var name = nowKst().replace(/[: ]/g, '').replace(/-/g, '') + ' ' + file.name
    return fetch('https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&fields=id,name', {
      method: 'POST', headers: { Authorization: 'Bearer ' + auth.access_token, 'Content-Type': 'application/json; charset=UTF-8', 'X-Upload-Content-Type': type, 'X-Upload-Content-Length': String(size) },
      body: JSON.stringify({ name: name, parents: [folder] })
    }).then(function (r) {
      if (r.status === 404) throw new Error('「영업 회의록」 폴더에 올릴 권한이 없어요 — 폴더 공유를 부탁해 주세요.')
      if (!r.ok) throw new Error('드라이브가 받지 않았어요(' + r.status + ')')
      var loc = r.headers.get('Location')
      var put = function (from, tries) {
        return new Promise(function (resolve, reject) {
          var to = Math.min(size, from + CH), x = new XMLHttpRequest()
          x.open('PUT', loc)
          x.setRequestHeader('Content-Range', 'bytes ' + from + '-' + (to - 1) + '/' + size)
          x.upload.onprogress = function (e) { onProgress((from + e.loaded) / size) }
          x.onload = function () {
            if (x.status === 200 || x.status === 201) return resolve(JSON.parse(x.responseText))
            if (x.status === 308) { var m = /bytes=\d+-(\d+)/.exec(x.getResponseHeader('Range') || ''); return resolve(put(m ? Number(m[1]) + 1 : 0, 0)) }
            if (x.status >= 500 && tries < 4) return setTimeout(function () { resolve(put(from, tries + 1)) }, 1000 * Math.pow(2, tries))
            reject(new Error('드라이브가 받지 않았어요(' + x.status + ')'))
          }
          x.onerror = function () { if (tries < 4) setTimeout(function () { resolve(put(from, tries + 1)) }, 1000 * Math.pow(2, tries)); else reject(new Error('네트워크가 끊겼어요')) }
          x.send(file.slice(from, to))
        })
      }
      return put(0, 0)
    })
  }

  // ---------- 답 음성(드라이브 「영업 음성」 폴더의 m4a — 이 맥의 Qwen3-TTS 가 만든 것) ----------
  function minutesAgo(t) { var d = Date.parse(String(t || '').replace(' ', 'T') + ':00+09:00'); return isFinite(d) ? (Date.now() - d) / 60000 : 99 }
  function waitingVoice(r) { return r['상태'] === '완료' && !r['음성'] && minutesAgo(r['답변 시각']) < 3 }
  function voiceButton(r) {
    if (r['음성']) return ' · <button class="listen" data-row="' + r._row + '">' + (playingRow === r._row && !player.paused ? '⏸ 멈춤' : '▶ 듣기') + '</button>'
    if (waitingVoice(r) && r['질문자'] === auth.me.name) return ' · <span class="muted">🎧 음성 만드는 중…</span>'
    return ''
  }
  function unlock() {
    // 아이폰은 사람이 누른 순간에 한 번 재생해 둔 소리 요소만 나중에 저절로 틀 수 있다 — 누를 때마다 무음으로 풀어 둔다
    if (unlocked || !player.paused) return
    try { player.src = SILENT; var p = player.play(); if (p) p.then(function () { unlocked = true }, function () {}) } catch (e) {}
  }
  function fileIdOf(link) { var m = /\/d\/([A-Za-z0-9_-]{20,})/.exec(String(link || '')); return m ? m[1] : '' }
  function voiceBlob(id) {
    if (voiceUrl[id]) return Promise.resolve(voiceUrl[id])
    return fetch('https://www.googleapis.com/drive/v3/files/' + id + '?alt=media', { headers: { Authorization: 'Bearer ' + auth.access_token } })
      .then(function (x) {
        if (x.status === 401 || x.status === 403) throw new Error('drive-scope')
        if (!x.ok) throw new Error('음성을 받지 못했어요(' + x.status + ')')
        return x.blob()
      }).then(function (b) { voiceUrl[id] = URL.createObjectURL(b); return voiceUrl[id] })
  }
  function playVoice(r, auto) {
    var id = fileIdOf(r['음성'])
    if (!id) return
    voiceBlob(id).then(function (url) {
      playingRow = r._row
      player.src = url
      var p = player.play()
      if (p) p.catch(function () { if (auto) toast('▶ 듣기를 누르면 답을 들려 드려요') })
      redrawButtons()
    }, function (e) {
      if (e.message === 'drive-scope') { toast('음성을 들으려면 드라이브 읽기 허용이 필요해요 — 로그인 창에서 허용해 주세요'); signIn() }
      else toast(e.message)
    })
  }
  function redrawButtons() {
    Array.prototype.forEach.call(document.querySelectorAll('.listen'), function (b) {
      b.textContent = String(playingRow) === b.getAttribute('data-row') && !player.paused ? '⏸ 멈춤' : '▶ 듣기'
    })
  }
  player.addEventListener('play', function () { window.__played = (window.__played || 0) + (player.src === SILENT ? 0 : 1); redrawButtons() })
  player.addEventListener('pause', redrawButtons)
  player.addEventListener('ended', function () { playingRow = null; redrawButtons() })
  function toggleSpeak() {
    unlock()
    speakOn = !speakOn
    localStorage.setItem(K.speak, speakOn ? '1' : '0')
    $('#speak').textContent = speakOn ? '🔊' : '🔇'
    if (!speakOn && !player.paused) player.pause()
    toast(speakOn ? '새 답 음성을 저절로 틀어 드려요' : '저절로 틀기를 껐어요 — ▶ 듣기로 들을 수 있어요')
  }

  // ---------- 장부 보기(읽기 전용) ----------
  var TITLE = { '영업기회': ['고객명', '건명'], '고객': ['고객명', '업종'], '이슈': ['고객명', '이슈'], '영업활동': ['고객명', '내용'], '회의록': ['고객명', '제목'], '계약': ['고객명', '계약명'], '지원이력': ['고객명', '요청 내용'] }
  var DATE = { '이슈': '등록일', '영업활동': '날짜', '회의록': '날짜', '지원이력': '날짜' }
  function money(v) {
    // 한 화면에서 단위가 섞이지 않게: 1억 이상은 「1.2억」, 1만 이상은 「9,500만」, 그 아래는 원
    var n = Number(v); if (!isFinite(n) || v === '') return esc(v)
    if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2).replace(/\.?0+$/, '') + '억'
    if (Math.abs(n) >= 1e4) return Math.round(n / 1e4).toLocaleString('ko-KR') + '만'
    return n.toLocaleString('ko-KR') + '원'
  }
  var ID_OF = { '고객': '고객 ID', '영업기회': '영업기회 ID', '이슈': '이슈 ID' }
  function val(k, v) {
    if (/\((원|원\/년)\)$/.test(k)) return money(v)
    if (/\(%\)$/.test(k) && String(v) !== '') return esc(v) + '%'
    if (/^https?:\/\//.test(String(v))) return '<a href="' + esc(v) + '" target="_blank" rel="noopener">' + (/document/.test(v) ? '📄 문서' : '📁 열기') + '</a>'
    return esc(v)
  }
  function showTab(tab) {
    // 영업기회는 단계표(「단계」 탭)도 함께 읽어 진행 중 합계 · 정렬을 단계표대로(단계 이름을 코드에 박지 않음)
    var load = tab === '영업기회' ? readMany(['영업기회', '단계']).then(function (d) { var t = d['영업기회']; t.stages = d['단계'].rows; return t })
      : tab === '이슈' ? readMany(['이슈', '설정']).then(function (d) { var t = d['이슈']; factoryOn = d['설정'].rows.some(function (x) { return x['항목'] === '공장 연결' && String(x['값']) === '켬' }); return t })
      : readTab(tab)
    load.then(function (t) {
      var st = (t.stages || []).slice().sort(function (a, b) { return Number(a['순서']) - Number(b['순서']) })
      var OPEN = st.filter(function (x) { return x['구분'] === '영업' }).map(function (x) { return x['단계'] })
      var ORDER = OPEN.slice().reverse().concat(st.filter(function (x) { return x['구분'] !== '영업' }).map(function (x) { return x['단계'] }))
      if (view !== tab) return
      var rows = t.rows.slice()
      if (DATE[tab]) rows.sort(function (a, b) { return String(b[DATE[tab]]).localeCompare(String(a[DATE[tab]])) || b._row - a._row })
      if (tab === '영업기회') rows.sort(function (a, b) { return ORDER.indexOf(a['단계']) - ORDER.indexOf(b['단계']) || Number(b['금액(원)'] || 0) - Number(a['금액(원)'] || 0) })
      var main = $('#main')
      main.innerHTML = '<div class="list"><input id="find" placeholder="찾기 — 고객명, 담당, 내용…" autocomplete="off"><div id="sum"></div><div id="cards"></div></div>'
      var draw = function () {
        var f = $('#find').value.replace(/\s+/g, '').toLowerCase()
        var xs = rows.filter(function (r) { return !f || t.head.some(function (h) { return String(r[h] || '').replace(/\s+/g, '').toLowerCase().indexOf(f) >= 0 }) })
        var sum = xs.length + '건'
        if (tab === '영업기회') {
          var op = xs.filter(function (r) { return OPEN.indexOf(r['단계']) >= 0 })
          var a = op.reduce(function (s, r) { return s + (Number(r['금액(원)']) || 0) }, 0)
          var w = op.reduce(function (s, r) { return s + (Number(r['금액(원)']) || 0) * (Number(r['확률(%)']) || 0) / 100 }, 0)
          sum = '진행 중 ' + op.length + '건 · ' + money(a) + ' · 확률 반영 ' + money(Math.round(w)) + ' <span class="muted">(전체 ' + xs.length + '건)</span>'
        }
        if (tab === '이슈') sum = '열림 ' + xs.filter(function (r) { return r['상태'] !== '닫힘' }).length + '건 <span class="muted">(전체 ' + xs.length + '건)</span>'
        $('#sum').innerHTML = sum
        var tt = TITLE[tab] || [t.head[0], t.head[1]]
        var own = ID_OF[tab]
        $('#cards').innerHTML = xs.map(function (r) {
          var badge = r['단계'] || r['상태'] || r['유형'] || ''
          var dev = r['개발 상태'] && r['개발 상태'] !== badge ? '<span class="badge dev-' + esc(String(r['개발 상태']).replace(/\s/g, '')) + '">' + esc(r['개발 상태']) + '</span>' : ''
          var send = tab === '이슈' && factoryOn && r['이슈 ID'] && r['고객 ID'] && (!r['개발 상태'] || r['개발 상태'] === '요청 실패' || r['개발 상태'] === '버려짐') && r['상태'] !== '닫힘'
            ? '<button class="devsend" data-row="' + r._row + '">🛠 개발로 보내기</button>' : ''
          return '<div class="rec"><div class="h"><b>' + esc(r[tt[0]]) + '</b>' + (own && r[own] ? '<span class="idc">' + esc(r[own]) + '</span>' : '') +
            (badge ? '<span class="badge b-' + esc(badge) + '">' + esc(badge) + '</span>' : '') + dev + '</div>' +
            '<div class="t">' + esc(r[tt[1]]) + '</div><dl>' + t.head.filter(function (h) { return h && tt.indexOf(h) < 0 && h !== own && h !== '단계' && h !== '상태' && h !== '유형' && h !== '개발 상태' && String(r[h]).trim() !== '' })
            .map(function (h) { return '<dt>' + esc(h.replace(/\(.*\)$/, '')) + '</dt><dd>' + val(h, r[h]) + '</dd>' }).join('') + '</dl>' + send + '</div>'
        }).join('') || '<p class="muted">없어요.</p>'
        Array.prototype.forEach.call(document.querySelectorAll('.devsend'), function (b) {
          b.onclick = function () {
            var r = rows.filter(function (x) { return String(x._row) === b.getAttribute('data-row') })[0]
            if (r) confirmDevSend(r)
          }
        })
      }
      $('#find').oninput = draw
      draw()
    }, function (e) { if (e.message !== 'auth' && e.message !== 'access') $('#main').innerHTML = '<p class="err">' + esc(e.message) + '</p>' })
  }

  // ---------- 보드(영업 단계 칸반) ----------
  function showBoard() {
    readMany(['단계', '영업기회', '질문']).then(function (d) {
      if (view !== 'board') return
      var st = d['단계'].rows.slice().sort(function (a, b) { return Number(a['순서']) - Number(b['순서']) })
      if (!st.length) { $('#main').innerHTML = '<p class="muted">시트에 「단계」 탭(단계표)이 없어요 — 에이전트 창에서 「영업 에이전트 열어 줘」로 시트 형식을 맞춰 주세요.</p>'; return }
      var flow = st.filter(function (x) { return x['구분'] !== '종료' }).map(function (x) { return x['단계'] })
      var ops = d['영업기회'].rows
      var pend = {}
      d['질문'].rows.forEach(function (q) {
        var m = /\(영업기회 (\d+)행\)/.exec(String(q['질문'] || ''))
        if (m && q['상태'] !== '완료' && q['상태'] !== '오류') pend[m[1]] = q['상태'] || '접수 대기'
      })
      var sum = function (xs) { return xs.reduce(function (s, r) { return s + (Number(r['금액(원)']) || 0) }, 0) }
      var sales = ops.filter(function (r) { return st.some(function (x) { return x['단계'] === r['단계'] && x['구분'] === '영업' }) })
      var won = ops.filter(function (r) { return st.some(function (x) { return x['단계'] === r['단계'] && x['구분'] === '수주' }) })
      var wsum = sales.reduce(function (s, r) { return s + (Number(r['금액(원)']) || 0) * (Number(r['확률(%)']) || 0) / 100 }, 0)
      var html = '<div class="bsum"><div><b>' + sales.length + '건 · ' + money(sum(sales)) + '</b><span>영업 진행 중 · 확률 반영 ' + money(Math.round(wsum)) + '</span></div>' +
        '<div><b>' + won.length + '건 · ' + money(sum(won)) + '</b><span>수주(계약 이후)</span></div></div><div class="board">'
      st.forEach(function (col) {
        var cards = ops.filter(function (r) { return r['단계'] === col['단계'] })
        var next = flow.indexOf(col['단계']) >= 0 ? flow[flow.indexOf(col['단계']) + 1] : null
        var nextRow = next ? st.filter(function (x) { return x['단계'] === next })[0] : null
        html += '<div class="col' + (col['구분'] === '종료' ? ' end' : '') + '"><div class="ch"><b>' + esc(col['단계']) + '</b><span class="n">' + cards.length + '</span>' +
          '<span class="sum">' + (cards.length ? money(sum(cards)) : '') + '</span></div>' +
          '<div class="cd">' + esc(col['설명'] || '') + '</div>' +
          cards.map(function (r) {
            var docs = String(r['문서'] || '').split('\n').filter(Boolean)
            var p = pend[String(r._row)]
            return '<div class="kc' + (p ? ' busy' : '') + '"><div class="h"><b>' + esc(r['고객명']) + '</b><span class="amt">' + money(r['금액(원)']) + '</span></div>' +
              '<div class="t">' + esc(r['건명']) + (r['영업기회 ID'] ? ' <span class="idc">' + esc(r['영업기회 ID']) + '</span>' : '') + '</div>' +
              '<div class="m">' + esc(r['담당 영업'] || '') + (r['다음 할 일'] ? ' · ' + esc(r['다음 할 일']) : '') + '</div>' +
              (docs.length ? '<div class="docs">' + docs.map(function (x) {
                var u = /(https?:\/\/\S+)/.exec(x); var name = x.replace(/:\s*https?:\/\/\S+/, '')
                return u ? '<a href="' + esc(u[1]) + '" target="_blank" rel="noopener">📄 ' + esc(name) + '</a>' : '<span>📄 ' + esc(name) + '</span>'
              }).join('') + '</div>' : '') +
              (p ? '<div class="busytag"><span class="dot"></span>' + esc(p === '처리 중' ? '단계 넘기는 중…' : '접수 대기 중…') + '</div>'
                : next ? '<button class="nx" data-row="' + r._row + '" data-to="' + esc(next) + '" data-doc="' + esc(nextRow['넘어갈 때 만들 문서'] || '') + '">▸ ' + esc(next) +
                  (nextRow['넘어갈 때 만들 문서'] ? ' <small>(' + esc(nextRow['넘어갈 때 만들 문서']) + ')</small>' : '') + '</button>' : '') + '</div>'
          }).join('') + '</div>'
      })
      $('#main').innerHTML = html + '</div>'
      Array.prototype.forEach.call(document.querySelectorAll('.kc .nx'), function (b) {
        b.onclick = function () {
          var r = ops.filter(function (x) { return String(x._row) === b.getAttribute('data-row') })[0]
          if (r) confirmMove(r, b.getAttribute('data-to'), b.getAttribute('data-doc'))
        }
      })
    }, function (e) { if (e.message !== 'auth' && e.message !== 'access') $('#main').innerHTML = '<p class="err">' + esc(e.message) + '</p>' })
  }
  // 「개발로 보내기」 — 시트를 직접 고치지 않고 「질문」 탭에 `[개발로 보내기] …` 한 줄(영업 비서 dev-send 스킬이 고객 이름을 뺀 요청 글로 공장에 올리고 이슈 칸을 고침).
  // 유형(개발 · 조사 · 데모)은 사람이 고른다 — 뜻을 읽어 정하지 않는다.
  function confirmDevSend(r) {
    var d = document.createElement('div')
    d.className = 'sheet'
    d.innerHTML = '<div class="card"><h3>🛠 개발로 보내기 <span class="idc">' + esc(r['이슈 ID']) + '</span></h3>' +
      '<p class="file">' + esc(r['이슈']) + '</p>' +
      '<select id="kind"><option value="개발">개발 요청</option><option value="조사">조사 요청</option><option value="데모">제안 · 데모 요청</option></select>' +
      '<input id="memo" placeholder="덧붙일 말(선택) — 예: 다음 주 데모 전에 필요해요">' +
      '<p class="hint">고객 이름은 공장에 나가지 않아요(' + esc(r['고객 ID']) + ' 번호만). 소프트웨어 공장의 PO 가 확인한 뒤에 만들어요. 반영되면 채팅에 알림과 고객 안내 초안이 올라와요.</p>' +
      '<div class="row"><button id="cancelUp">취소</button><button class="primary" id="doUp">공장에 보내기</button></div></div>'
    document.body.appendChild(d)
    $('#cancelUp', d).onclick = function () { d.remove() }
    $('#doUp', d).onclick = function () {
      unlock()
      var memo = $('#memo', d).value.trim(), kind = $('#kind', d).value
      var text = '[개발로 보내기] ' + r['이슈 ID'] + ' · ' + kind + ' — ' + String(r['이슈']).slice(0, 60) + '(이슈 ' + r._row + '행)' + (memo ? ' / ' + memo : '')
      $('#doUp', d).disabled = true
      append('질문', [nowKst(), auth.me.name, text, '', '', '', auth.me.email, '']).then(function () {
        d.remove(); toast('보냈어요 — 채팅에서 결과를 볼 수 있어요'); go('chat')
      }, function (e) { d.remove(); if (e.message !== 'auth') toast('보내지 못했어요 — ' + e.message) })
    }
  }
  function confirmMove(r, to, doc) {
    var d = document.createElement('div')
    d.className = 'sheet'
    d.innerHTML = '<div class="card"><h3>' + esc(r['고객명']) + ' · ' + esc(r['건명']) + '</h3>' +
      '<p class="file">' + esc(r['단계']) + ' → <b>' + esc(to) + '</b>' + (doc ? ' — 「' + esc(doc) + '」을(를) 만듭니다' : '') + '</p>' +
      '<input id="memo" placeholder="덧붙일 말(선택) — 예: 날인은 12/20 예정">' +
      '<p class="hint">영업 비서(에이전트 창)가 문서를 만들고 단계와 단계기록을 남깁니다. 결과는 채팅에 답으로 옵니다.</p>' +
      '<div class="row"><button id="cancelUp">취소</button><button class="primary" id="doUp">넘기기</button></div></div>'
    document.body.appendChild(d)
    $('#cancelUp', d).onclick = function () { d.remove() }
    $('#doUp', d).onclick = function () {
      unlock()
      var memo = $('#memo', d).value.trim()
      var text = '[단계] ' + r['고객명'] + ' · ' + r['건명'] + '(영업기회 ' + r._row + '행): ' + r['단계'] + ' → ' + to + (doc ? ' — 「' + doc + '」을(를) 만들어 줘' : '') + (memo ? ' / ' + memo : '')
      $('#doUp', d).disabled = true
      append('질문', [nowKst(), auth.me.name, text, '', '', '', auth.me.email, '']).then(function () {
        d.remove(); toast('넘겼어요 — 채팅에서 결과를 볼 수 있어요'); go('chat')
      }, function (e) { d.remove(); if (e.message !== 'auth') toast('보내지 못했어요 — ' + e.message) })
    }
  }

  // ---------- 알림 한 줄 ----------
  function toast(m) {
    var t = document.createElement('div'); t.className = 'toast'; t.textContent = m
    document.body.appendChild(t); setTimeout(function () { t.remove() }, 3500)
  }

  document.addEventListener('visibilitychange', function () { if (!document.hidden && view === 'chat' && auth) refreshChat() })
  if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(function () {})
  if (!takeRedirect()) start()
})()
