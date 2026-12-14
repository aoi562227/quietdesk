"""Render recorded decisions into one self-contained console page."""

from __future__ import annotations

import json
from pathlib import Path

from .models import DecisionRecord, Ledger, Persona
from .store import DeskStore

KIND_LABEL = {
    "act": "초안 준비",
    "silent": "침묵",
    "await_approval": "승인 대기",
    "cancelled": "거절됨",
}

CSS = """
:root{
  --paper:#f4f2ec; --surface:#fffdf7; --ink:#17181a; --muted:#6f6d64; --line:#e3ded2;
  --act:#0e6b52; --act-soft:#e6f2ec; --pending:#8a5b0a; --pending-soft:#fbf0d8;
  --silent:#7b7a72; --silent-soft:#eeede7; --reject:#a03a31; --reject-soft:#fbe9e6;
  --radius:14px;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--paper); color:var(--ink);
  font-family:'Pretendard Variable',Pretendard,-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',system-ui,sans-serif;
  font-size:15px; line-height:1.62; -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1240px;margin:0 auto;padding:28px 24px 80px}
a{color:inherit}
.mono{font-family:ui-monospace,SFMono-Regular,'JetBrains Mono',Menlo,monospace;font-variant-numeric:tabular-nums}
header.top{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-end;justify-content:space-between;margin-bottom:22px}
.brand{display:flex;gap:14px;align-items:center}
.mark{width:42px;height:42px;border-radius:12px;background:var(--ink);color:#f7f5ee;display:grid;place-items:center;font-size:19px}
h1{font-size:23px;margin:0;letter-spacing:-.02em}
.brand p{margin:2px 0 0;color:var(--muted);font-size:13.5px}
.kpis{display:flex;gap:8px;flex-wrap:wrap}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:9px 14px;min-width:92px}
.kpi b{display:block;font-size:19px;letter-spacing:-.02em;font-family:ui-monospace,monospace}
.kpi span{font-size:11.5px;color:var(--muted);letter-spacing:.02em}
main{display:grid;grid-template-columns:352px minmax(0,1fr);gap:20px;align-items:start}
.inbox{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;position:sticky;top:20px}
.inbox-head{padding:14px 16px 10px;border-bottom:1px solid var(--line)}
.inbox-head h2{margin:0;font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.filters{display:flex;gap:6px;margin-top:10px}
.filters button{font:inherit;font-size:12px;padding:4px 10px;border-radius:999px;border:1px solid var(--line);background:transparent;color:var(--muted);cursor:pointer}
.filters button[aria-pressed="true"]{background:var(--ink);color:#f7f5ee;border-color:var(--ink)}
ul.events{list-style:none;margin:0;padding:6px}
ul.events li{padding:10px 11px;border-radius:10px;cursor:pointer;display:grid;grid-template-columns:8px 1fr auto;gap:10px;align-items:start}
ul.events li:hover{background:#f3f0e7}
ul.events li[aria-selected="true"]{background:#efece2;box-shadow:inset 0 0 0 1px var(--line)}
.dot{width:8px;height:8px;border-radius:50%;margin-top:7px;background:var(--silent)}
.dot.act{background:var(--act)} .dot.await_approval{background:var(--pending)} .dot.cancelled{background:var(--reject)}
.ev-subject{font-size:13.4px;line-height:1.4;margin:0}
.ev-meta{font-size:11.5px;color:var(--muted);margin-top:3px}
.ev-kind{font-size:11px;color:var(--muted);white-space:nowrap;padding-top:2px}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:24px 26px}
.panel + .panel{margin-top:16px}
.pill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;padding:4px 11px;border-radius:999px;letter-spacing:.01em}
.pill.act{background:var(--act-soft);color:var(--act)}
.pill.silent{background:var(--silent-soft);color:#565550}
.pill.await_approval{background:var(--pending-soft);color:var(--pending)}
.pill.cancelled{background:var(--reject-soft);color:var(--reject)}
.d-head{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:8px}
.d-head h2{margin:0;font-size:20px;letter-spacing:-.02em;line-height:1.35;flex:1 1 320px;min-width:0}
.d-meta{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin-bottom:18px}
.d-meta b{font-weight:600;color:var(--ink)}
.grid4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:0 0 20px}
.cell{border:1px solid var(--line);border-radius:11px;padding:11px 13px;background:#fbf9f3}
.cell span{display:block;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.cell b{display:block;font-size:16px;margin-top:3px;letter-spacing:-.01em}
section h3{font-size:12px;letter-spacing:.13em;text-transform:uppercase;color:var(--muted);margin:22px 0 10px;font-weight:600}
.reason{font-size:15.5px;line-height:1.7;margin:0}
figure.cite{margin:0 0 8px;border-left:3px solid var(--line);padding:2px 0 2px 14px}
figure.cite blockquote{margin:0;font-size:14px;color:#2b2b27}
figure.cite figcaption{font-size:11.5px;color:var(--muted);margin-top:3px}
.mail{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#fffefb}
.mail-head{padding:12px 16px;border-bottom:1px solid var(--line);background:#f9f6ee;font-size:13px}
.mail-head div{display:flex;gap:8px}
.mail-head span{color:var(--muted);width:52px;flex:none}
.mail-body{padding:16px 18px;font-size:14px;white-space:pre-wrap;line-height:1.72}
.card-actions{display:flex;gap:8px;padding:0 16px 14px}
button.ghost{font:inherit;font-size:12.5px;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:#fff;cursor:pointer}
button.ghost:hover{background:#f4f1e8}
.approval{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#fcfaf4;font-size:13.5px}
.approval .state{font-weight:600}
.trace{list-style:none;margin:0;padding:0;border-left:1px solid var(--line);margin-left:9px}
.trace li{position:relative;padding:0 0 14px 22px}
.trace li::before{content:"";position:absolute;left:-4.5px;top:8px;width:8px;height:8px;border-radius:50%;background:#cdc7b8;border:1px solid var(--surface)}
.trace li.done::before{background:var(--act)}
.trace .t-name{font-family:ui-monospace,monospace;font-size:13px;font-weight:600}
.trace .t-ms{font-size:11.5px;color:var(--muted);margin-left:8px}
.trace .t-args{font-size:12px;color:#4c4b45;margin-top:2px;word-break:break-word}
.trace details{margin-top:4px}
.trace summary{font-size:11.5px;color:var(--muted);cursor:pointer}
.trace pre{margin:6px 0 0;padding:10px 12px;background:#f7f4ec;border:1px solid var(--line);border-radius:8px;font-size:11.5px;line-height:1.6;max-height:220px;overflow:auto;white-space:pre-wrap;word-break:break-word}
.empty{padding:26px;border:1px dashed var(--line);border-radius:12px;color:var(--muted);font-size:13.5px;text-align:center}
.p-grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:24px}
.p-grid h4{margin:0 0 6px;font-size:14px}
.p-grid p{margin:0 0 10px;font-size:13.5px;color:#3d3c37}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.chip{font-size:11.5px;padding:3px 9px;border-radius:999px;background:#efece2;color:#54534c}
ul.rules{margin:0;padding:0;list-style:none;font-size:13px;color:#3d3c37}
ul.rules li{position:relative;padding-left:14px;margin-bottom:5px}
ul.rules li::before{content:'';position:absolute;left:0;top:9px;width:5px;height:5px;border-radius:50%;background:#c9c3b2}
table.ledger{width:100%;border-collapse:collapse;font-size:13px}
table.ledger th{text-align:left;font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:500;padding:0 0 6px}
table.ledger td{padding:6px 0;border-top:1px solid var(--line)}
table.ledger td:last-child{text-align:right;font-family:ui-monospace,monospace}
table.ledger tr.total td{border-top:1px solid var(--ink);font-weight:600}
.eyebrow{font-size:12px;letter-spacing:.13em;text-transform:uppercase;color:var(--muted);margin:26px 0 10px;font-weight:600}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.compare .panel{padding:20px 22px}
.compare h4{margin:0 0 4px;font-size:15px}
.compare p{margin:0 0 10px;font-size:13px;color:var(--muted)}
footer{margin-top:26px;font-size:12.5px;color:var(--muted);line-height:1.9}
footer code{background:#eceadf;padding:1px 6px;border-radius:5px;font-size:12px}
@media (max-width:1000px){
  main{grid-template-columns:1fr}
  .inbox{position:static}
  .grid4{grid-template-columns:repeat(2,minmax(0,1fr))}
  .compare{grid-template-columns:1fr}
}
"""

JS = r"""
const DATA = JSON.parse(document.getElementById('data').textContent);
const LABEL = {act:'초안 준비', silent:'침묵', await_approval:'승인 대기', cancelled:'거절됨'};
const RECORDS = DATA.records;
const EVENTS = DATA.events;
let filter = 'all';
let current = RECORDS[0] ? RECORDS[0].event_id : null;

const won = (n) => (n === null || n === undefined) ? '—' : n.toLocaleString('ko-KR') + '원';

function kpis(){
  const counts = {act:0, silent:0, await_approval:0, cancelled:0};
  RECORDS.filter(r=>!r.event_id.startsWith('evt-2026-12-12-spotify') || !r.notes.some(n=>n.includes('개인화'))).forEach(r=>counts[r.kind]++);
  const handled = RECORDS.filter(r=>r.kind==='act'||r.kind==='cancelled').length;
  const saved = RECORDS.filter(r=>r.kind==='act').reduce((sum,r)=>sum+(r.annual_impact_krw||0),0);
  document.getElementById('kpis').innerHTML = [
    ['판단', RECORDS.length - 1],
    ['개입', handled],
    ['침묵', counts.silent],
    ['연 환산 점검액', saved.toLocaleString('ko-KR')+'원'],
  ].map(([k,v])=>`<div class="kpi"><b>${v}</b><span>${k}</span></div>`).join('');
}

function list(){
  const items = RECORDS.filter(r => {
    const variant = r.notes.some(n=>n.includes('개인화'));
    if (variant) return false;
    if (filter === 'all') return true;
    if (filter === 'silent') return r.kind === 'silent';
    return r.kind !== 'silent';
  });
  document.getElementById('list').innerHTML = items.map(r=>{
    const ev = EVENTS[r.event_id] || {subject:r.event_subject, source:'', received_at:r.received_at};
    return `<li data-id="${r.event_id}" aria-selected="${r.event_id===current}">
      <span class="dot ${r.kind}"></span>
      <div><p class="ev-subject">${esc(ev.subject)}</p>
      <div class="ev-meta">${esc(ev.received_at.slice(5,16))} · ${esc(ev.source)}</div></div>
      <span class="ev-kind">${LABEL[r.kind]}</span></li>`;
  }).join('');
  document.getElementById('count').textContent = items.length;
  document.querySelectorAll('#list li').forEach(li=>li.addEventListener('click',()=>{current=li.dataset.id;list();detail();}));
}

function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}

function detail(){
  const r = RECORDS.find(x=>x.event_id===current) || RECORDS[0];
  if (!r) return;
  const ev = EVENTS[r.event_id] || {subject:r.event_subject, source:'', received_at:r.received_at, body:''};
  const approval = r.approval ? `<div class="approval">
      <div class="state">${r.approval.status==='approved'?'승인됨 — 발송 어댑터로 넘김':r.approval.status==='rejected'?'거절됨 — 보내지 않음':'승인 대기 — 보내지 않고 멈춤'}</div>
      <div class="mono" style="font-size:12.5px;color:#5b5a53;margin-top:6px">
        ${(r.approval.gated||[]).map(g=>`${esc(g.tool)} → ${esc(g.to||'')}`).join('<br>')}
      </div>
      ${r.approval.outbox?`<div style="font-size:12px;color:#5b5a53;margin-top:6px">outbox: ${esc(r.approval.outbox)}</div>`:''}
    </div>` : '';

  const artifact = r.artifact ? (r.artifact.kind === 'draft_email' ? `
    <div class="mail">
      <div class="mail-head">
        <div><span>받는 곳</span><b>${esc(r.artifact.destination||'—')}</b></div>
        <div style="margin-top:4px"><span>제목</span><b>${esc(r.artifact.title)}</b></div>
      </div>
      <div class="mail-body">${esc(r.artifact.body)}</div>
      <div class="card-actions"><button class="ghost" data-copy>본문 복사</button></div>
    </div>` : `
    <div class="mail">
      <div class="mail-head"><div><span>카드</span><b>${esc(r.artifact.title)}</b></div></div>
      <div class="mail-body">${esc(r.artifact.body)}</div>
    </div>`) : '';

  const cites = (r.citations||[]).length ? (r.citations||[]).map(c=>
      `<figure class="cite"><blockquote>${esc(c.quote)}</blockquote><figcaption>${esc(c.source)}</figcaption></figure>`).join('')
    : '<div class="empty">인용한 원문이 없다 — 이 판단은 원문 대조 없이 내려지지 않았다.</div>';

  const trace = (r.tool_calls||[]).map(t=>`
    <li class="done"><span class="t-name">${esc(t.name)}</span><span class="t-ms">${t.ms}ms · ${esc(t.started_at.slice(11,19))}</span>
      <div class="t-args">${Object.entries(t.args||{}).map(([k,v])=>`${esc(k)}=${esc(String(v).slice(0,90))}`).join(' · ')||'—'}</div>
      <details><summary>결과 보기</summary><pre>${esc(t.result)}</pre></details></li>`).join('');

  document.getElementById('detail').innerHTML = `
    <div class="panel">
      <div class="d-head"><span class="pill ${r.kind}">${LABEL[r.kind]}</span><h2>${esc(ev.subject)}</h2></div>
      <div class="d-meta"><span>도착 <b>${esc(ev.received_at.replace('T',' '))}</b></span>
        <span>출처 <b>${esc(ev.source)}</b></span>
        <span>판단 <b>${esc(r.started_at.replace('T',' ').slice(0,16))}</b></span>
        <span>처리 <b>${r.ms}ms</b></span></div>
      <div class="grid4">
        <div class="cell"><span>서비스</span><b>${esc(r.service||'—')}</b></div>
        <div class="cell"><span>연 환산 영향</span><b>${won(r.annual_impact_krw)}</b></div>
        <div class="cell"><span>외부 행동</span><b>${r.approval?'승인 필요':'없음'}</b></div>
        <div class="cell"><span>도구 호출</span><b>${(r.tool_calls||[]).length}회</b></div>
      </div>
      <section><h3>판단</h3><p class="reason">${esc(r.reason)}</p></section>
      <section><h3>도착한 원문</h3>
        <details style="border:1px solid var(--line);border-radius:10px;background:#fbf9f2">
          <summary style="padding:10px 14px;font-size:12.5px;color:#54534c;cursor:pointer">${esc(ev.source)} · ${esc((ev.body||'').split('\n').length)}줄 펼쳐 보기</summary>
          <pre style="margin:0;padding:0 14px 14px;white-space:pre-wrap;font-size:12.5px;line-height:1.7;color:#3d3c37;font-family:inherit">${esc(ev.body)}</pre>
        </details>
      </section>
      <section><h3>읽은 원문</h3>${cites}</section>
      ${r.artifact?`<section><h3>결과물</h3>${artifact}</section>`:''}
      ${r.approval?`<section><h3>승인 게이트</h3>${approval}</section>`:''}
      ${r.notes.length?`<section><h3>기록 메모</h3><div style="font-size:13px;color:#54534c">${r.notes.map(n=>'· '+esc(n)).join('<br>')}</div></section>`:''}
    </div>
    <div class="panel">
      <div class="d-head" style="margin-bottom:12px"><h2 style="font-size:15px;flex:1">실행 기록</h2>
        <button class="ghost" id="replay">단계 재생</button></div>
      <ol class="trace" id="trace">${trace}</ol>
    </div>`;

  const copy = document.querySelector('[data-copy]');
  if (copy) copy.addEventListener('click', ()=>{
    navigator.clipboard?.writeText(r.artifact.body);
    copy.textContent='복사됨'; setTimeout(()=>copy.textContent='본문 복사', 1400);
  });

  const replay = document.getElementById('replay');
  if (replay) replay.addEventListener('click', ()=>{
    const items = [...document.querySelectorAll('#trace li')];
    items.forEach(li=>{li.style.opacity=0.15; li.classList.remove('done');});
    items.forEach((li,i)=>setTimeout(()=>{li.style.opacity=1; li.classList.add('done');}, 260*(i+1)));
  });
}

function compare(){
  const base = RECORDS.find(r=>r.event_id==='evt-2026-12-12-spotify-student' && !r.notes.some(n=>n.includes('개인화')));
  const variant = RECORDS.find(r=>r.notes.some(n=>n.includes('개인화')));
  if (!base || !variant) return;
  const card = (r, title, note) => `
    <div class="panel">
      <span class="pill ${r.kind}">${LABEL[r.kind]}</span>
      <h4 style="margin-top:10px">${esc(title)}</h4>
      <p>${esc(note)}</p>
      <div style="font-size:13.5px;line-height:1.68">${esc(r.reason)}</div>
      ${r.artifact?`<div style="margin-top:12px;border-top:1px solid var(--line);padding-top:10px;font-size:12.5px;color:#54534c">준비한 것: ${esc(r.artifact.title)}</div>`:''}
    </div>`;
  document.getElementById('compare').innerHTML =
    card(base, '알림 기준 연 12,000원', '월 500원(연 6,000원) 인상은 알리지 않기로 한 사람') +
    card(variant, '알림 기준 0원', '같은 안내, 같은 코드 — 기준만 바꾼 사람');
}

function personaStrip(){
  const p = DATA.persona, l = DATA.ledger;
  if (!p || !l) return;
  const total = l.entries.reduce((s,e)=>s+e.monthly_krw,0);
  document.getElementById('persona').innerHTML = `
    <div class="p-grid">
      <div>
        <h4>${esc(p.name)} · ${esc(p.role)}</h4>
        <p>${esc(p.goal)}</p>
        <div class="chips">
          <span class="chip">월 예산 ${won(p.monthly_budget_krw)}</span>
          <span class="chip">알림 기준 연 ${won(p.notify_annual_impact_krw)}</span>
          ${(p.shared_services||[]).map(s=>`<span class="chip">공유 중 · ${esc(s)}</span>`).join('')}
        </div>
        <ul class="rules">${(p.rules||[]).map(r=>`<li>${esc(r)}</li>`).join('')}</ul>
      </div>
      <div>
        <h4>반복 결제 원장 <span style="font-weight:400;color:#6f6d64;font-size:12px">(${esc(l.as_of)} 기준)</span></h4>
        <table class="ledger">
          <tr><th>서비스</th><th></th><th style="text-align:right">월</th></tr>
          ${l.entries.map(e=>`<tr><td>${esc(e.service)}</td><td style="color:#6f6d64;font-size:11.5px">${esc(e.shared_with||e.note||'')}</td><td>${won(e.monthly_krw)}</td></tr>`).join('')}
          <tr class="total"><td>합계</td><td></td><td>${won(total)}</td></tr>
        </table>
      </div>
    </div>`;
}

kpis(); list(); detail(); personaStrip(); compare();
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
  filter = b.dataset.filter;
  document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed', String(x===b)));
  list();
}));
document.querySelector('.filters button').setAttribute('aria-pressed','true');
"""

PAGE = """<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Quiet Desk — 조용한 정산 데스크 실행 기록</title>
<meta name="description" content="구독·고정비 결제를 지켜보고, 정말 바뀐 것만 알리며, 바로 보낼 문장까지 준비하는 개인 에이전트의 실행 기록.">
<style>__CSS__</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div class="brand">
      <div class="mark">◔</div>
      <div>
        <h1>Quiet Desk</h1>
        <p>구독·고정비를 지켜보는 조용한 데스크 · __PERSONA__</p>
      </div>
    </div>
    <div class="kpis" id="kpis"></div>
  </header>

  <main>
    <aside class="inbox">
      <div class="inbox-head">
        <h2>받은편지함 · <span id="count"></span></h2>
        <div class="filters">
          <button data-filter="all">전체</button>
          <button data-filter="silent">침묵</button>
          <button data-filter="act">개입</button>
        </div>
      </div>
      <ul class="events" id="list"></ul>
    </aside>
    <div id="detail"></div>
  </main>

  <section style="margin-top:26px">
    <h3 class="eyebrow">이 데스크가 일하는 사람과 규칙</h3>
    <div class="panel" id="persona"></div>
  </section>

  <section>
    <h3 class="eyebrow">같은 안내, 다른 사람 — 개인화가 판단을 바꾼다</h3>
    <div class="compare" id="compare"></div>
  </section>

  <footer>
    <div><b>재현</b> — <code>pip install -r requirements.txt</code> · <code>python scripts/run_demo.py</code> · <code>python -m quietdesk.cli render</code></div>
    <div><b>실시간 모델</b> — <code>python scripts/run_demo.py --model openai:gpt-5-mini</code> (같은 그래프, 같은 도구, 같은 승인 게이트)</div>
    <div><b>그래프</b> — Deep Agents · 서브에이전트 evidence_auditor · send_mail 승인 게이트 · 판단마다 인용 원문 대조</div>
    <div>기록 시각 기준 데이터이며, 원문과 초안은 저장소 <code>examples/inbox</code> · <code>examples/drafts</code>에 있다.</div>
  </footer>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>__JS__</script>
</body>
</html>
"""


def build_data(store: DeskStore, records: list[DecisionRecord], persona: Persona, ledger: Ledger) -> dict:
    events = {
        event.id: {
            "subject": event.subject,
            "source": event.source,
            "received_at": event.received_at,
            "body": event.body,
        }
        for event in store.events()
    }
    return {
        "records": [record.model_dump() for record in records],
        "events": events,
        "persona": persona.model_dump(),
        "ledger": ledger.model_dump(),
    }


def render(store: DeskStore, out: Path, records: list[DecisionRecord] | None = None) -> Path:
    persona = store.persona()
    ledger = store.ledger()
    records = records if records is not None else store.decisions()
    data = build_data(store, records, persona, ledger)
    html = (
        PAGE.replace("__CSS__", CSS)
        .replace("__JS__", JS)
        .replace("__DATA__", json.dumps(data, ensure_ascii=False))
        .replace("__PERSONA__", f"{persona.name}님")
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, "utf-8")
    return out
