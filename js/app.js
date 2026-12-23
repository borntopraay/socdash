'use strict';
const NET = {telegram:'Telegram', vk:'VK', instagram:'Instagram', tiktok:'TikTok', locket:'Locket'};
const STATUS = {running:'Выполняется', awaiting_manual:'Ожидает ручного подтверждения', captcha:'Требуется CAPTCHA', awaiting_auth:'Ожидает авторизации', confirmed:'Подтверждение успешно', resumed:'Продолжено после подтверждения', done:'Завершено', error:'Ошибка', platform_limited:'Недоступно по ограничениям платформы', not_implemented:'Адаптер пока не реализован'};
const PST = {new:'Новая', active:'Активна', modified:'Изменена', deleted:'Удалена в оригинале', unavailable:'Оригинал недоступен', unconfirmed:'Статус не подтверждён'};
const ARCH = {full:'Архив сохранён полностью', partial:'Архив сохранён частично', none:'Медиа не сохранено'};
const EVT = {new_post:'Новая публикация', post_changed:'Изменение публикации', post_deleted:'Удалена в оригинале', post_restored:'Снова доступна', new_media:'Новые фото/видео', profile_changed:'Изменение профиля', check_error:'Ошибка проверки', imported:'Первичный импорт'};
const HTYPE = {post_text:'Текст публикации', post_media:'Вложения', post_deleted:'Удаление', post_restored:'Восстановление', profile_name:'Имя', profile_username:'Username', profile_bio:'Bio', profile_avatar:'Аватарка'};

const S = {profiles:[], state:{tasks:{}}, stats:{}, activity:[], history:[], data:{}, posts:[], f:{archive:{}, feed:{}, history:{}}, limit:{feed:100, archive:60, history:100}};
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const bytes = n => n > 1073741824 ? (n/1073741824).toFixed(2)+' ГБ' : n > 1048576 ? (n/1048576).toFixed(1)+' МБ' : n > 1024 ? Math.round(n/1024)+' КБ' : (n||0)+' Б';
const fmt = ts => ts ? new Date(ts).toLocaleString('ru-RU', {day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit'}) : '—';
function ago(ts){ if(!ts) return 'никогда'; const m = Math.round((Date.now()-new Date(ts))/60000); if(m<1) return 'только что'; if(m<60) return m+' мин назад'; if(m<1440) return Math.round(m/60)+' ч назад'; return Math.round(m/1440)+' дн назад'; }
function toast(t){ const d=document.createElement('div'); d.className='toast'; d.textContent=t; $('#toasts').append(d); setTimeout(()=>d.remove(), 4500); }

async function getJSON(p, def){ try{ const r = await fetch(p+'?t='+Date.now()); if(!r.ok) return def; return await r.json(); }catch(e){ return def; } }

async function loadAll(){
  $('#sync').textContent = 'Загрузка…';
  const [pr, st, stats, act, his] = await Promise.all([getJSON('data/profiles.json',{profiles:[]}), getJSON('data/state.json',{tasks:{}}), getJSON('data/stats.json',{}), getJSON('data/activity.json',[]), getJSON('data/history.json',[])]);
  S.profiles = pr.profiles || []; S.state = st; S.stats = stats; S.activity = act; S.history = his; S.data = {}; S.posts = [];
  const jobs = [];
  for(const p of S.profiles) for(const n of Object.keys(p.networks||{})) jobs.push(getJSON(`data/profiles/${p.id}/${n}.json`, null).then(d => { if(d){ S.data[p.id+'/'+n] = d; for(const [id, post] of Object.entries(d.posts||{})) S.posts.push(Object.assign({}, post, {pid:p.id, pname:p.name, net:n, _key:`${p.id}|${n}|${id}`})); } }));
  await Promise.all(jobs);
  S.posts.sort((a,b) => (b.date||'').localeCompare(a.date||''));
  $('#sync').innerHTML = `<span class="dot ${S.state.last_run?'done':''}"></span> Последний запуск: ${ago(S.state.last_run)}`;
  $('#runAll').href = repoUrl() + '/actions/workflows/monitor.yml';
  render();
}

function repo(){
  if(S.state.repo) return S.state.repo;
  const m = location.hostname.match(/^(.+)\.github\.io$/); const seg = location.pathname.split('/')[1];
  return m && seg ? `${m[1]}/${seg}` : (localStorage.repo || '');
}
function repoUrl(){ return 'https://github.com/' + repo(); }
let lastReq = null;
const FORM_LABELS = {action:'Действие', profile_id:'ID профиля', name:'Название профиля', network:'Соцсеть', target:'Адрес / username / ссылка', interval:'Интервал проверки (часов)', enabled:'Мониторинг включён', kind:'Тип Telegram', wipe:'Удалить также архив'};
const tokenGet = () => localStorage.getItem('gh_owner_token') || '';
async function gh(method, path, body){
  const r = await fetch('https://api.github.com' + path, {method, headers:{'Authorization':'Bearer '+tokenGet(), 'Accept':'application/vnd.github+json', 'X-GitHub-Api-Version':'2022-11-28', 'Content-Type':'application/json'}, body: body ? JSON.stringify(body) : undefined});
  if(!r.ok){ let m=''; try{ m=(await r.json()).message; }catch(e){} throw new Error(r.status+' '+m); }
  return r.status===204 ? null : r.json();
}
async function submitDirect(req){
  const body = Object.entries(FORM_LABELS).map(([k,l]) => `### ${l}\n\n${req.fields[k] || '_No response_'}`).join('\n\n');
  try{
    await gh('POST', `/repos/${repo()}/issues`, {title:'[Управление] '+req.title, body});
    toast('Отправлено. Изменение применится через 1–2 минуты.');
    setTimeout(loadAll, 50000); setTimeout(loadAll, 100000);
  }catch(e){ toast('Не удалось отправить: '+e.message+'. Проверьте токен (кнопка «Быстрое управление»).'); }
}
async function dispatchRun(profile, network){
  try{
    const info = await gh('GET', `/repos/${repo()}`);
    await gh('POST', `/repos/${repo()}/actions/workflows/monitor.yml/dispatches`, {ref:info.default_branch, inputs:{force:'true', profile:profile||'', network:network||''}});
    toast('Проверка запущена. Обновите данные через 1–3 минуты.'); setTimeout(loadAll, 90000);
  }catch(e){ toast('Не удалось запустить: '+e.message); }
}
function issueUrl(fields, title){
  lastReq = {fields, title};
  if(!repo()){ const r = prompt('Введите адрес репозитория в виде ВАШ_ЛОГИН/НАЗВАНИЕ'); if(!r) return null; localStorage.repo = r; }
  const q = new URLSearchParams(Object.assign({template:'manage.yml', title:'[Управление] '+title}, fields));
  return `${repoUrl()}/issues/new?${q}`;
}

// ---------- разметка ----------
function route(){ return (location.hash || '#/home').slice(2).split('/'); }
function render(){
  const [pg, a, b] = route();
  $('#nav').innerHTML = [['home','Обзор'],['feed','Лента активности'],['archive','Архив публикаций'],['history','История изменений']].map(([k,t]) => `<a href="#/${k}" class="${pg===k?'on':''}">${t}</a>`).join('');
  $('#profileList').innerHTML = S.profiles.map(p => `<a class="pitem ${pg==='p'&&a===p.id?'on':''}" href="#/p/${p.id}">${esc(p.name)}<span class="muted small" style="margin-left:auto">${S.posts.filter(x=>x.pid===p.id).length}</span></a>`).join('') || '<div class="muted small">Пока нет профилей</div>';
  renderStorage(); renderAlerts();
  const v = $('#view');
  if(pg==='feed') v.innerHTML = pageFeed(); else if(pg==='archive') v.innerHTML = pageArchive(); else if(pg==='history') v.innerHTML = pageHistory(); else if(pg==='p') v.innerHTML = pageProfile(a, b); else v.innerHTML = pageHome();
  if(pg==='feed') listFeed(); if(pg==='archive') listArchive(); if(pg==='history') listHistory();
}
function renderStorage(){
  const s = S.stats || {}; if(!s.total_bytes && s.total_bytes!==0){ $('#storage').innerHTML=''; return; }
  $('#storage').innerHTML = `<div>Занято: <b>${bytes(s.total_bytes)}</b> из ${bytes(s.limit_bytes)}</div><div class="bar ${s.level}"><i style="width:${Math.min(100,s.percent)}%"></i></div><div>Медиафайлов: ${s.media_files ?? 0} · ${s.percent}%</div>${s.level!=='ok'?`<div style="color:var(--${s.level==='critical'?'bad':'warn'})">⚠ Мало места: уменьшите лимиты в data/settings.json или удалите ненужные профили</div>`:''}`;
}
function renderAlerts(){
  let h = '';
  for(const [k, t] of Object.entries(S.state.tasks||{})){
    if(!['captcha','awaiting_manual','awaiting_auth'].includes(t.status)) continue;
    const p = S.profiles.find(x=>x.id===t.profile_id); if(!p) continue;
    h += `<div class="alert"><b>${NET[t.network]} · ${esc(p.name)}</b><span>${STATUS[t.status]}. ${t.status==='awaiting_auth'?esc(t.last_error||''):'Требуется подтверждение пользователя. Пройдите проверку, чтобы продолжить мониторинг.'}</span>${t.action_url?`<a class="btn sm" target="_blank" rel="noopener" href="${esc(t.action_url)}">Открыть страницу платформы</a>`:''}<button class="btn sm ghost" data-act="confirm" data-p="${t.profile_id}" data-n="${t.network}">Я прошёл проверку</button></div>`;
  }
  if(S.stats.level && S.stats.level!=='ok') h += `<div class="alert ${S.stats.level==='critical'?'bad':''}">Хранилище заполнено на ${S.stats.percent}%. Новые большие файлы могут не сохраняться.</div>`;
  $('#alerts').innerHTML = h;
}
const dot = s => `<span class="dot ${s||''}"></span>`;

function pageHome(){
  const s = S.stats || {}; const del = S.posts.filter(p=>p.status==='deleted').length;
  let h = `<h1>Обзор</h1><div class="grid" style="margin-bottom:18px">
   <div class="card"><div class="muted small">Профилей</div><div style="font-size:26px">${S.profiles.length}</div></div>
   <div class="card"><div class="muted small">Публикаций в архиве</div><div style="font-size:26px">${S.posts.length}</div></div>
   <div class="card"><div class="muted small">Удалено в оригинале</div><div style="font-size:26px">${del}</div></div>
   <div class="card"><div class="muted small">Занято места</div><div style="font-size:26px">${bytes(s.total_bytes||0)}</div></div></div>`;
  if(!S.profiles.length) return h + `<div class="card empty">Профилей пока нет.<br><br><button class="btn" data-act="addProfile">＋ Создать первый профиль</button></div>`;
  h += `<div class="grid">` + S.profiles.map(p => {
    const nets = Object.keys(p.networks||{});
    return `<div class="card click" data-act="goto" data-h="#/p/${p.id}"><b style="font-size:16px">${esc(p.name)}</b><div class="muted small">${S.posts.filter(x=>x.pid===p.id).length} публикаций</div><div class="chips">${nets.map(n => { const t = S.state.tasks[p.id+'/'+n]||{}; return `<span class="chip">${dot(t.status)}${NET[n]}</span>`; }).join('') || '<span class="muted small">Соцсети не добавлены</span>'}</div></div>`;
  }).join('') + `</div>`;
  return h;
}

function pageProfile(pid, net){
  const p = S.profiles.find(x=>x.id===pid); if(!p) return '<div class="empty">Профиль не найден</div>';
  const nets = Object.keys(p.networks||{}); net = net || nets[0];
  let h = `<div class="row"><h1 style="margin:0">${esc(p.name)}</h1><span class="muted small">ID ${p.id}</span><span style="flex:1"></span><button class="btn ghost sm" data-act="rename" data-p="${pid}">Переименовать</button><button class="btn danger sm" data-act="delProfile" data-p="${pid}">Удалить</button></div>`;
  h += `<div class="tabs">${nets.map(n => `<a class="tab ${n===net?'on':''}" href="#/p/${pid}/${n}">${dot((S.state.tasks[pid+'/'+n]||{}).status)} ${NET[n]}</a>`).join('')}<a class="tab" data-act="netCfg" data-p="${pid}" data-n="">＋ Добавить соцсеть</a></div>`;
  if(!net) return h + '<div class="empty">В профиле пока нет соцсетей. Нажмите «＋ Добавить соцсеть».</div>';
  const cfg = p.networks[net], t = S.state.tasks[pid+'/'+net] || {}, d = S.data[pid+'/'+net] || {account:{}, posts:{}}, ac = d.account || {};
  const c = t.last_counts || {}, tot = t.totals || {};
  h += `<div class="grid"><div class="card"><div class="row"><b>${dot(t.status)} ${t.status?STATUS[t.status]:'Ещё не проверялось'}</b></div>
   <div class="kv small" style="margin-top:8px"><div>Адрес</div><div>${esc(cfg.target)}${net==='telegram'?(cfg.kind==='user'?' (личный аккаунт)':' (канал)'):''}</div>
   <div>Мониторинг</div><div>${cfg.enabled===false?'выключен':'включён'}</div><div>Интервал</div><div>${cfg.interval_hours? cfg.interval_hours+' ч':'по умолчанию'}</div>
   <div>Источник данных</div><div>${esc(t.source||'—')}</div><div>Последняя успешная</div><div>${fmt(t.last_success)}</div><div>Последняя попытка</div><div>${fmt(t.last_attempt)}</div>
   <div>Последняя ошибка</div><div style="color:var(--bad)">${esc(t.last_error||'—')}</div>
   <div>В последней проверке</div><div>новых ${c.new??0} · изменённых ${c.changed??0} · удалённых ${c.deleted??0}</div>
   <div>Всего найдено</div><div>новых ${tot.new??0} · изменённых ${tot.changed??0} · удалённых ${tot.deleted??0}</div></div>
   <div class="row" style="margin-top:10px"><button class="btn sm ghost" data-act="netCfg" data-p="${pid}" data-n="${net}">Настроить</button><button class="btn sm ghost" data-act="runNow" data-p="${pid}" data-n="${net}">Проверить сейчас</button><button class="btn sm danger" data-act="rmNet" data-p="${pid}" data-n="${net}">Убрать</button></div></div>
   <div class="card"><div class="row">${ac.avatar&&ac.avatar.path?`<img class="avatar" src="${esc(ac.avatar.path)}" data-act="img" data-src="${esc(ac.avatar.path)}">`:'<div class="avatar"></div>'}<div><b>${esc(ac.name||'—')}</b><div class="muted">${ac.username?'@'+esc(ac.username):''}</div>${ac.url?`<a href="${esc(ac.url)}" target="_blank" rel="noopener">Открыть оригинал</a>`:''}</div></div>
   <div class="small" style="margin-top:8px;white-space:pre-wrap">${esc(ac.bio||'')}</div>
   ${(ac.avatar_history||[]).length>1?`<div class="muted small" style="margin-top:8px">История аватарок:</div><div class="row">${ac.avatar_history.map(a=>`<img class="avatar" style="width:44px;height:44px" title="${fmt(a.at)}" src="${esc(a.path)}" data-act="img" data-src="${esc(a.path)}">`).join('')}</div>`:''}</div></div>`;
  S.f.archive = Object.assign({}, S.f.archive, {profile:pid, net});
  h += `<h2>Публикации</h2>` + filtersArchive(true) + `<div id="list"></div>`;
  setTimeout(listArchive, 0);
  return h;
}

// ---------- архив ----------
function sel(id, opts, cur, ph){ return `<select data-f="${id}"><option value="">${ph}</option>${opts.map(([v,l])=>`<option value="${v}" ${String(cur)===String(v)?'selected':''}>${esc(l)}</option>`).join('')}</select>`; }
function filtersArchive(inProfile){
  const f = S.f.archive;
  return `<div class="filters">${inProfile?'':sel('archive.profile', S.profiles.map(p=>[p.id,p.name]), f.profile, 'Все профили')}${inProfile?'':sel('archive.net', Object.entries(NET), f.net, 'Все сети')}${sel('archive.status', Object.entries(PST), f.status, 'Любой статус')}${sel('archive.arch', Object.entries(ARCH), f.arch, 'Любой архив')}<input type="text" data-f="archive.q" placeholder="Текст…" value="${esc(f.q||'')}"><input type="date" data-f="archive.from" value="${f.from||''}"><input type="date" data-f="archive.to" value="${f.to||''}"></div>`;
}
function pageArchive(){ return `<h1>Архив публикаций</h1>` + filtersArchive(false) + `<div id="list"></div>`; }
function matchQ(p, q){
  q = q.toLowerCase(); const ac = (S.data[p.pid+'/'+p.net]||{}).account || {};
  const hay = [p.text, p.pname, ac.name, ac.username, ...(p.versions||[]).map(v=>v.text), ...(p.media||[]).map(m=>m.name)].join('\n').toLowerCase();
  return hay.includes(q);
}
function filteredPosts(){
  const f = S.f.archive;
  return S.posts.filter(p => (!f.profile||p.pid===f.profile) && (!f.net||p.net===f.net) && (!f.status||p.status===f.status) && (!f.arch||p.archive===f.arch) && (!f.q||matchQ(p,f.q)) && (!f.from||(p.date||'')>=f.from) && (!f.to||(p.date||'').slice(0,10)<=f.to));
}
function thumb(p){ const m = (p.media||[]).find(m=>m.archive==='saved' && ['photo','thumb','gif'].includes(m.kind)); return m ? m.path : ''; }
function listArchive(){
  const el = $('#list'); if(!el) return; const all = filteredPosts(), lim = S.limit.archive;
  el.innerHTML = (all.length ? `<div class="muted small" style="margin-bottom:8px">Найдено: ${all.length}</div>` : '<div class="empty">Ничего не найдено</div>') + all.slice(0, lim).map(p => {
    const th = thumb(p);
    return `<div class="post" data-act="post" data-k="${esc(p._key)}">${th?`<img class="th" loading="lazy" src="${esc(th)}">`:'<div class="th"></div>'}<div style="min-width:0;flex:1"><div><span class="badge ${p.status}">${PST[p.status]||p.status}</span><span class="badge">${ARCH[p.archive]||''}</span><span class="badge">${NET[p.net]}</span><span class="muted small">${esc(p.pname)} · ${fmt(p.date)}</span></div><div class="txt">${esc(p.text||'(без текста)')}</div></div></div>`;
  }).join('') + (all.length > lim ? `<div style="text-align:center"><button class="btn ghost" data-act="more" data-w="archive">Показать ещё</button></div>` : '');
}

// ---------- лента ----------
function pageFeed(){
  const f = S.f.feed;
  return `<h1>Лента активности</h1><div class="filters">${sel('feed.profile', S.profiles.map(p=>[p.id,p.name]), f.profile, 'Все профили')}${sel('feed.net', Object.entries(NET), f.net, 'Все сети')}${sel('feed.type', Object.entries(EVT), f.type, 'Все события')}<input type="date" data-f="feed.from" value="${f.from||''}"><input type="date" data-f="feed.to" value="${f.to||''}"></div><div id="list"></div>`;
}
function listFeed(){
  const f = S.f.feed, el = $('#list');
  const all = S.activity.filter(e => (!f.profile||e.profile_id===f.profile) && (!f.net||e.network===f.net) && (!f.type||e.type===f.type) && (!f.from||e.ts.slice(0,10)>=f.from) && (!f.to||e.ts.slice(0,10)<=f.to)).reverse();
  el.innerHTML = (all.length ? '' : '<div class="empty">Событий пока нет. Они появятся после первой проверки.</div>') + all.slice(0, S.limit.feed).map(e => `<div class="feed ${e.type}"><div class="small muted">${fmt(e.ts)} · ${esc(e.profile_name||'')} · ${NET[e.network]||''}</div><div><b>${EVT[e.type]||e.type}</b>: ${e.post_id?`<a href="javascript:void 0" data-act="post" data-k="${esc(e.profile_id+'|'+e.network+'|'+e.post_id)}">${esc(e.title)}</a>`:esc(e.title)}</div></div>`).join('') + (all.length>S.limit.feed?`<button class="btn ghost" data-act="more" data-w="feed">Показать ещё</button>`:'');
}

// ---------- история ----------
function pageHistory(){
  const f = S.f.history;
  return `<h1>История изменений</h1><div class="filters">${sel('history.profile', S.profiles.map(p=>[p.id,p.name]), f.profile, 'Все профили')}${sel('history.net', Object.entries(NET), f.net, 'Все сети')}${sel('history.type', Object.entries(HTYPE), f.type, 'Все типы')}<input type="date" data-f="history.from" value="${f.from||''}"><input type="date" data-f="history.to" value="${f.to||''}"></div><div id="list"></div>`;
}
function oldNew(h){
  if(h.type==='profile_avatar') return `<div class="row"><img class="avatar" src="${esc(h.old)}"> → <img class="avatar" src="${esc(h.new)}"></div>`;
  if(typeof h.old==='string' && typeof h.new==='string') return `<div class="diff">${diffHtml(h.old, h.new)}</div>`;
  return `<div class="small">было: ${esc(h.old)} → стало: ${esc(h.new)}</div>`;
}
function listHistory(){
  const f = S.f.history, el = $('#list');
  const all = S.history.filter(e => (!f.profile||e.profile_id===f.profile) && (!f.net||e.network===f.net) && (!f.type||e.type===f.type) && (!f.from||e.ts.slice(0,10)>=f.from) && (!f.to||e.ts.slice(0,10)<=f.to)).reverse();
  el.innerHTML = (all.length ? '' : '<div class="empty">Изменений пока нет</div>') + all.slice(0, S.limit.history).map(h => `<div class="card" style="margin-bottom:10px"><div class="small muted">${fmt(h.ts)} · ${esc(h.profile_name)} · ${NET[h.network]} · ${HTYPE[h.type]||h.type}</div>${h.post_id?`<a href="javascript:void 0" class="small" data-act="post" data-k="${esc(h.profile_id+'|'+h.network+'|'+h.post_id)}">Открыть публикацию ${esc(h.post_id)}</a>`:''}${oldNew(h)}</div>`).join('') + (all.length>S.limit.history?`<button class="btn ghost" data-act="more" data-w="history">Показать ещё</button>`:'');
}

// ---------- сравнение текста ----------
function diffHtml(a, b){
  const x = (a||'').split(/(\s+)/), y = (b||'').split(/(\s+)/), n = x.length, m = y.length;
  if(n*m > 3e6) return `<span class="del">${esc(a)}</span>\n<span class="ins">${esc(b)}</span>`;
  const L = Array.from({length:n+1}, () => new Uint16Array(m+1));
  for(let i=n-1;i>=0;i--) for(let j=m-1;j>=0;j--) L[i][j] = x[i]===y[j] ? L[i+1][j+1]+1 : Math.max(L[i+1][j], L[i][j+1]);
  let i=0, j=0, out='';
  while(i<n && j<m){
    if(x[i]===y[j]){ out += esc(x[i]); i++; j++; }
    else if(L[i+1][j] >= L[i][j+1]){ out += `<span class="del">${esc(x[i])}</span>`; i++; }
    else { out += `<span class="ins">${esc(y[j])}</span>`; j++; }
  }
  while(i<n) out += `<span class="del">${esc(x[i++])}</span>`;
  while(j<m) out += `<span class="ins">${esc(y[j++])}</span>`;
  return out;
}

// ---------- окно публикации ----------
function openModal(html){ $('#mbody').innerHTML = html; $('#modal').classList.remove('hidden'); }
function closeModal(){ $('#modal').classList.add('hidden'); $('#mbody').innerHTML = ''; }
function openPost(key){
  const p = S.posts.find(x => x._key === key); if(!p){ toast('Публикация не найдена'); return; }
  const media = (p.media||[]).map(m => {
    if(m.archive==='saved'){
      const tag = (m.type||'').startsWith('video') || m.kind==='video' ? `<video controls preload="metadata" src="${esc(m.path)}"></video>` : (m.type||'').startsWith('image') ? `<img loading="lazy" src="${esc(m.path)}" data-act="img" data-src="${esc(m.path)}">` : `<a href="${esc(m.path)}" target="_blank">📎 ${esc(m.name||m.kind)}</a>`;
      return `<div>${tag}<div class="small muted">${m.removed?'⚠ удалено из оригинала · ':''}${m.kind} · ${bytes(m.size)} · ${(m.sha256||'').slice(0,10)}…${m.dedup?' · дубликат (не сохранён повторно)':''}</div></div>`;
    }
    const link = m.url || m.link;
    return `<div class="card small">${esc(m.kind)} ${esc(m.name||'')}<br><span class="muted">${esc(m.reason||m.reason_hint||'не сохранено')}</span>${link?`<br><a href="${esc(link)}" target="_blank" rel="noopener">Открыть оригинал</a>`:''}</div>`;
  }).join('');
  const vers = (p.versions||[]);
  const vh = vers.length > 1 ? vers.slice(1).map((v,i) => `<div class="card" style="margin-bottom:8px"><div class="small muted">${fmt(vers[i].at)} → ${fmt(v.at)}</div><div class="diff">${diffHtml(vers[i].text, v.text)}</div></div>`).reverse().join('') : '<div class="muted small">Правок не обнаружено.</div>';
  const sh = (p.stats_history||[]).slice(-8).reverse().map(s => `<div class="small">${fmt(s.at)}: ${Object.entries(s.stats).map(([k,v])=>k+' '+(typeof v==='object'?Object.entries(v).map(([e,c])=>e+c).join(' '):v)).join(' · ')}</div>`).join('');
  openModal(`<div><span class="badge ${p.status}">${PST[p.status]}</span><span class="badge">${ARCH[p.archive]||''}</span><span class="badge">${NET[p.net]}</span></div>
   <h2 style="margin-top:10px">${esc(p.pname)} · ${fmt(p.date)}</h2>
   ${p.status==='deleted'?`<div class="alert bad">Удалена в оригинале. Обнаружено: ${fmt(p.deleted_at)}. Копия сохранена в архиве.</div>`:''}
   ${p.status==='unconfirmed'?`<div class="alert">Публикация не появилась в последней выборке, но удаление пока не подтверждено (проверок подряд: ${p.missing_count}).</div>`:''}
   <div style="white-space:pre-wrap;word-break:break-word">${esc(p.text||'(без текста)')}</div>
   <div class="gallery">${media}</div>
   <div class="kv small"><div>Ссылка на оригинал</div><div>${p.url?`<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.url)}</a>`:'—'}</div><div>ID</div><div>${esc(p.id)}</div><div>Первое обнаружение</div><div>${fmt(p.first_seen)}</div><div>Последняя проверка</div><div>${fmt(p.last_checked)}</div><div>Статистика</div><div>${esc(JSON.stringify(p.stats||{}))}</div></div>
   <h2>История изменений</h2>${vh}${sh?`<h2>Статистика во времени</h2>${sh}`:''}`);
}

// ---------- диалоги управления (через GitHub Issue Form) ----------
function dlg(title, body, makeUrl, note){
  openModal(`<h2 style="margin-top:0">${title}</h2>${body}<p class="muted small">${tokenGet()?'Изменение будет отправлено автоматически (включено «Быстрое управление»), применится за 1–2 минуты.':(note||'Откроется страница GitHub с уже заполненной формой. Нажмите зелёную кнопку <b>Submit new issue</b>. Чтобы убрать этот шаг, включите «Быстрое управление» (кнопка слева внизу).')}</p><button class="btn" id="dlgGo">Открыть GitHub и сохранить</button>`);
  if(tokenGet()) $('#dlgGo').textContent = 'Применить';
  $('#dlgGo').onclick = () => { const u = makeUrl(); if(!u) return; if(tokenGet()){ closeModal(); submitDirect(lastReq); } else { window.open(u, '_blank', 'noopener'); closeModal(); toast('Нажмите Submit new issue на открывшейся странице'); } };
}
const val = id => ($('#'+id)||{}).value || '';
function dAddProfile(){ dlg('Новый профиль', `<label class="f">Название</label><input type="text" id="fn" style="width:100%">`, () => val('fn').trim() ? issueUrl({action:'Создать профиль', name:val('fn').trim()}, 'Создать профиль') : (toast('Введите название'), null)); }
function dRename(pid){ const p = S.profiles.find(x=>x.id===pid); dlg('Переименовать', `<label class="f">Новое название</label><input type="text" id="fn" style="width:100%" value="${esc(p.name)}">`, () => issueUrl({action:'Переименовать профиль', profile_id:pid, name:val('fn')}, 'Переименовать '+pid)); }
function dDelProfile(pid){ const p = S.profiles.find(x=>x.id===pid); dlg('Удалить «'+esc(p.name)+'»?', `<label class="f">Что сделать с архивом</label><select id="fw"><option>Нет, оставить архив</option><option>Да, удалить архив профиля</option></select>`, () => issueUrl({action:'Удалить профиль', profile_id:pid, wipe:val('fw')}, 'Удалить '+pid)); }
function dNet(pid, net){
  const p = S.profiles.find(x=>x.id===pid), c = (p.networks||{})[net] || {};
  dlg('Соцсеть профиля «'+esc(p.name)+'»', `<label class="f">Соцсеть</label><select id="fnet">${Object.entries(NET).map(([k,v])=>`<option value="${k}" ${k===net?'selected':''}>${v}</option>`).join('')}</select>
   <label class="f">Адрес: username или ссылка (для Telegram — имя канала без @)</label><input type="text" id="ft" style="width:100%" value="${esc(c.target||'')}">
   <label class="f">Тип Telegram</label><select id="fk"><option ${c.kind!=='user'?'selected':''}>Канал</option><option ${c.kind==='user'?'selected':''}>Личный аккаунт</option></select>
   <label class="f">Интервал проверки, часов (пусто = по умолчанию)</label><input type="number" min="1" id="fi" value="${c.interval_hours||''}">
   <label class="f">Мониторинг</label><select id="fe"><option ${c.enabled===false?'':'selected'}>Да</option><option ${c.enabled===false?'selected':''}>Нет</option></select>`,
   () => val('ft').trim() ? issueUrl({action:'Добавить или изменить соцсеть', profile_id:pid, network:NET[val('fnet')], target:val('ft').trim(), interval:val('fi'), enabled:val('fe'), kind:val('fk')}, 'Соцсеть '+pid) : (toast('Введите адрес'), null));
}
function dRmNet(pid, net){ dlg('Убрать '+NET[net]+'?', '<p>Архив уже сохранённых публикаций останется в репозитории.</p>', () => issueUrl({action:'Убрать соцсеть', profile_id:pid, network:NET[net]}, 'Убрать '+net+' '+pid)); }
function dConfirm(pid, net){ dlg('Подтверждение проверки', `<p>1. Откройте страницу платформы и пройдите проверку самостоятельно.<br>2. Затем нажмите кнопку ниже: проверка этой соцсети будет запущена повторно <b>один раз</b>.</p><p class="muted small">Важно: проверка, пройденная в вашем браузере, не передаётся серверу GitHub. Если платформа снова откажет, задача получит статус «Недоступно по ограничениям платформы» — обойти это нельзя и мы не пытаемся.</p>`, () => issueUrl({action:'Я прошёл проверку (CAPTCHA) — продолжить', profile_id:pid, network:NET[net]}, 'Подтверждение '+pid+' '+net), 'Откроется форма GitHub — нажмите Submit new issue.'); }
function dRun(pid, net){
  if(tokenGet()){ dispatchRun(pid, net); return; }
  openModal(`<h2 style="margin-top:0">Проверить сейчас</h2><ol><li>Нажмите кнопку ниже — откроется страница запуска.</li><li>Справа нажмите <b>Run workflow</b>.</li><li>В поле «Только этот ID профиля» впишите <b>${pid}</b>, в поле «Только эта соцсеть» — <b>${net}</b> (или оставьте пустыми, чтобы проверить всё).</li><li>Нажмите зелёную кнопку <b>Run workflow</b>. Через 1–3 минуты нажмите «Обновить» здесь.</li></ol><a class="btn" target="_blank" rel="noopener" href="${repoUrl()}/actions/workflows/monitor.yml">Открыть страницу запуска</a>`); }

// ---------- события ----------
document.addEventListener('click', e => {
  const t = e.target.closest('[data-act]'); if(!t) return; const d = t.dataset;
  switch(d.act){
    case 'goto': location.hash = d.h; break;
    case 'post': openPost(d.k); break;
    case 'addProfile': dAddProfile(); break;
    case 'rename': dRename(d.p); break;
    case 'delProfile': dDelProfile(d.p); break;
    case 'netCfg': dNet(d.p, d.n); break;
    case 'rmNet': dRmNet(d.p, d.n); break;
    case 'confirm': dConfirm(d.p, d.n); break;
    case 'runNow': dRun(d.p, d.n); break;
    case 'img': openModal(`<img src="${esc(d.src)}" style="max-width:100%;border-radius:8px">`); break;
    case 'more': S.limit[d.w] += 60; ({archive:listArchive, feed:listFeed, history:listHistory})[d.w](); break;
  }
});
function onFilter(e){
  const t = e.target.closest('[data-f]'); if(!t) return; const [sec, key] = t.dataset.f.split('.');
  S.f[sec][key] = t.value; S.limit[sec] = sec==='archive'?60:100;
  ({archive:listArchive, feed:listFeed, history:listHistory})[sec]();
}
document.addEventListener('input', e => { if(e.target.type==='text'||e.target.type==='date') onFilter(e); });
document.addEventListener('change', e => { if(e.target.tagName==='SELECT') onFilter(e); });
$('#mclose').onclick = closeModal;
$('#modal').addEventListener('click', e => { if(e.target.id==='modal') closeModal(); });
document.addEventListener('keydown', e => { if(e.key==='Escape') closeModal(); });
$('#addProfile').onclick = dAddProfile;
$('#runAll').addEventListener('click', e => { if(tokenGet()){ e.preventDefault(); dispatchRun('', ''); } });
function dOwner(){
  const on = !!tokenGet();
  openModal(`<h2 style="margin-top:0">Быстрое управление</h2><p>${on?'<b>Включено.</b> Кнопки создают изменения и запускают проверки сразу, без перехода на GitHub.':'Выключено: для каждого изменения открывается страница GitHub, где нужно нажать Submit new issue.'}</p>
  <p class="muted small">Как включить: создайте отдельный токен (GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token), Repository access: <b>Only select repositories</b> → только этот репозиторий. Права: <b>Issues — Read and write</b> и <b>Actions — Read and write</b> (больше ничего). Токен хранится только в этом браузере на этом компьютере и отправляется только на api.github.com. Он не может менять код и файлы — только создавать обращения и запускать проверки.</p>
  <label class="f">Токен (github_pat_…)</label><input type="text" id="ftok" style="width:100%" autocomplete="off" placeholder="${on?'токен сохранён':''}">
  <div class="row" style="margin-top:12px"><button class="btn" id="tokSave">Сохранить</button>${on?'<button class="btn danger" id="tokDel">Удалить токен из браузера</button>':''}</div>`);
  $('#tokSave').onclick = () => { const v = val('ftok').trim(); if(!v){ toast('Вставьте токен'); return; } localStorage.setItem('gh_owner_token', v); closeModal(); toast('Быстрое управление включено'); };
  if(on) $('#tokDel').onclick = () => { localStorage.removeItem('gh_owner_token'); closeModal(); toast('Токен удалён из браузера'); };
}
$('#ownerBtn').onclick = dOwner;
$('#reload').onclick = () => loadAll().then(() => toast('Данные обновлены'));
$('#search').addEventListener('keydown', e => { if(e.key==='Enter'){ S.f.archive = {q:e.target.value}; if(location.hash==='#/archive') render(); else location.hash = '#/archive'; } });
window.addEventListener('hashchange', render);
loadAll();
