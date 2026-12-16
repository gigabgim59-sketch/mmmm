/* Reading and translation correction. No credential is persisted. */
window.createTranslationEditor = function (api) {
  'use strict';
  const KEY = 'jr.translation-drafts.v1', FILE = 'translation-edits.json';
  const repo = 'gigabgim59-sketch/mmmm';
  let drafts = {}, published = {}, enabled = false, active = null, busy = false;
  const originals = new Map();
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
  const button = (text, fn) => { const n = el('button', text); n.type = 'button'; n.onclick = fn; return n; };
  const key = (book, id) => book + '/' + id;
  const plain = html => { const n = el('div'); n.innerHTML = html; return n.textContent; };
  function clean(html) {
    const n = el('div'); n.innerHTML = html;
    n.querySelectorAll('script,style,iframe,object,img,svg,.gut').forEach(x => x.remove());
    for (const x of [...n.querySelectorAll('*')].reverse()) {
      if (!['EM','STRONG','I','B','SUP','SUB','A','SPAN','BR','P','DIV'].includes(x.tagName)) { x.replaceWith(...x.childNodes); continue; }
      for (const a of [...x.attributes]) {
        if (['id','data-n'].includes(a.name) && (x.matches('sup.fn') || x.closest('sup.fn'))) continue;
        if (a.name === 'class' && x.matches('sup.fn')) { x.className = 'fn'; continue; }
        if (a.name === 'href' && /^#[\w-]+$/.test(a.value)) continue;
        x.removeAttribute(a.name);
      }
    }
    return n.innerHTML.trim();
  }
  function footnotes(html) { const n = el('div'); n.innerHTML = html; return [...n.querySelectorAll('sup.fn')].map(x => x.outerHTML).join(''); }
  function persist(next) {
    try { localStorage.setItem(KEY, JSON.stringify(next)); drafts = next; return true; }
    catch { alert('저장 공간을 사용할 수 없습니다. 창을 닫기 전에 수정문을 복사하거나 백업해 주세요.'); return false; }
  }
  function download(value) {
    const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], {type:'application/json'}));
    const a = el('a'); a.href = url; a.download = '번역수정_백업.json'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  function effective(book, bl) {
    const k = key(book, bl.id); if (!originals.has(k)) originals.set(k, bl.html);
    const pub = published[k]; const base = pub ? clean(pub.html) : originals.get(k);
    const d = drafts[k];
    if (d && clean(d.html) === clean(base)) { const next = {...drafts}; delete next[k]; persist(next); }
    const draft = drafts[k];
    if (draft) draft.conflict = clean(draft.base) !== clean(base);
    return draft && !draft.conflict ? clean(draft.html) : base;
  }
  function refresh() { api.refresh(); }
  function toolbar() {
    if (document.getElementById('translation-tools')) return;
    const bar = document.querySelector('#bar .bar-in'); if (!bar) return;
    const box = el('div', null, 'translation-tools'); box.id = 'translation-tools';
    const edit = button(enabled ? '편집 종료' : '번역 편집', () => {
      if (!leave()) return; enabled = !enabled; refresh();
    }); edit.textContent = enabled ? '편집 종료' : '번역 편집'; edit.setAttribute('aria-pressed', String(enabled));
    const help = el('a', '사용법'); help.href = 'help.html'; help.target = '_blank'; help.rel = 'noopener';
    box.append(edit, button('수정 목록 (' + Object.keys(drafts).length + ')', review), help); bar.append(box);
  }
  function decorate() {
    toolbar(); document.body.classList.toggle('translation-editing', enabled);
    document.querySelectorAll('#text .b').forEach(n => {
      const k = key(api.book(), n.id); if (drafts[k]) n.classList.add(drafts[k].conflict ? 'edit-conflict' : 'edit-draft');
      if (!enabled || n.classList.contains('fig')) return;
      const tools = el('span', null, 'translation-actions gut'); tools.contentEditable = 'false';
      tools.append(button('바로 수정', () => open(n.id, false)), button('원문과 교정', () => open(n.id, true))); n.append(tools);
    });
  }
  function leave() {
    if (!active) return true;
    if (clean(active.field.innerHTML) !== active.initial && !confirm('저장하지 않은 수정이 있습니다. 버리고 이동할까요?')) return false;
    active.original?.classList.remove('translation-original-hidden'); active.host.remove(); active = null; return true;
  }
  function protect(field) { field.querySelectorAll('sup.fn').forEach(n => { n.contentEditable = 'false'; n.title = '각주 연결은 유지됩니다'; }); }
  async function open(id, side) {
    if (!leave()) return;
    const book = api.book(), bl = api.block(book, id); if (!bl || bl.t === 'fig') return;
    const k = key(book, id), d = drafts[k];
    const base = published[k]?.html ?? originals.get(k) ?? bl.html;
    const initial = clean(d?.html ?? bl.html);
    const host = el('section', null, side ? 'translation-panel' : 'translation-inline');
    host.setAttribute('aria-label', side ? '원문과 번역 교정' : '본문 번역 편집');
    const field = el('div', null, 'translation-field'); field.innerHTML = initial;
    field.contentEditable = 'true'; field.setAttribute('role','textbox'); field.setAttribute('aria-multiline','true'); field.setAttribute('aria-label','수정할 번역'); protect(field);
    field.addEventListener('paste', e => { e.preventDefault(); document.execCommand('insertText', false, e.clipboardData.getData('text/plain')); });
    host.append(el('h3', side ? '원문과 번역 교정' : '본문 바로 수정'), el('p', '수정은 이 브라우저에 저장됩니다. 공개 반영은 수정 목록에서 진행하세요.', 'translation-help'));
    if (d?.conflict) host.append(el('p','공개 본문이 변경되었습니다. 아래 공개 번역과 비교하여 다시 저장하면 충돌을 해결합니다.','translation-warning'));
    if (side || d?.conflict) { const before = el('details'); before.append(el('summary','현재 공개 번역'), el('p',plain(base))); before.open = !!d?.conflict; host.append(before); }
    if (side) {
      const source = el('div', '원문을 불러오는 중…', 'translation-source'); host.append(source);
      api.source(book, bl).then(({text, warning}) => { if (!host.isConnected) return; source.replaceChildren(el('h4','연결된 원문'), el('p',text)); if(warning) source.prepend(el('p',warning,'translation-warning')); source.append(button('원전 PDF 열기', () => api.pdf(book, bl.o?.p?.[0]))); }).catch(() => { source.textContent = '원문을 불러오지 못했습니다.'; source.append(button('원전 PDF 열기', () => api.pdf(book, bl.o?.p?.[0]))); });
    }
    const controls = el('div', null, 'translation-controls');
    controls.append(button('임시 저장', () => {
      const html = clean(field.innerHTML);
      if (!plain(html).trim()) return alert('빈 문단으로 저장할 수 없습니다.');
      if (footnotes(html) !== footnotes(clean(base))) return alert('각주 연결이 달라졌습니다. 각주 표시를 유지해 주세요.');
      const next = {...drafts};
      if (html === clean(base)) delete next[k];
      else next[k] = {book, id, base, html, reviewed:false, at:new Date().toISOString()};
      if (!persist(next)) return;
      active?.original?.classList.remove('translation-original-hidden'); active = null; host.remove(); refresh(); api.toast('임시 저장했습니다. 수정 목록에서 검토하세요.');
    }), button('취소', () => { if (leave()) refresh(); }));
    if (!side) controls.append(button('원문과 함께 교정', () => {
      const html = field.innerHTML; active?.original?.classList.remove('translation-original-hidden'); active = null; host.remove(); open(id,true).then(() => { if(active) {active.field.innerHTML=html; protect(active.field);} });
    }));
    host.append(field, controls);
    const original = document.getElementById(id);
    if (side) document.body.append(host); else { original.after(host); original.classList.add('translation-original-hidden'); }
    active = {host, field, initial, book, id, original}; field.focus();
  }
  function review() {
    if (!leave()) return;
    document.querySelector('.translation-review')?.remove();
    const host = el('section', null, 'translation-panel translation-review'); host.setAttribute('role','dialog'); host.setAttribute('aria-label','번역 수정 목록');
      const top = el('div', null, 'translation-controls'); top.append(el('h3','번역 수정 목록'),button('닫기', () => { if(!busy) host.remove(); }));
    host.append(top, el('p','이 브라우저의 임시 수정입니다. 내용을 확인하고 ‘검토 완료’를 선택한 항목만 공개 반영됩니다. PDF는 별도로 갱신해야 합니다.','translation-help'));
    const items = Object.entries(drafts);
    if (!items.length) host.append(el('p','저장된 수정이 없습니다.'));
    for (const [k,d] of items) {
      const card = el('article', null, 'translation-review-item');
      card.append(el('h4',api.title(d.book) + ' · ' + d.id));
      if(d.conflict) card.append(el('p','공개 본문 변경으로 충돌: 교정 창에서 비교 후 다시 저장하세요.','translation-warning'));
      const before = el('div',null,'translation-before'); before.append(el('b','수정 전'),el('p',plain(d.base)));
      const after = el('div',null,'translation-after'); after.append(el('b','수정 후'),el('p',plain(d.html))); card.append(before,after);
      const label = el('label'), check = el('input'); check.type='checkbox'; check.checked=!!d.reviewed; check.disabled=!!d.conflict;
      check.onchange=()=>{ if(!persist({...drafts,[k]:{...drafts[k],reviewed:check.checked}})) check.checked=!check.checked; }; label.append(check,document.createTextNode(' 검토 완료'));
      card.append(label, button('본문에서 다시 교정', async () => { if(busy)return; host.remove(); await api.goto(d.book,d.id); open(d.id,true); }), button('수정 취소', () => { if(busy || !confirm('이 문단의 임시 수정을 취소할까요?')) return; const next={...drafts}; delete next[k]; if(persist(next)){refresh();review();} }));
      host.append(card);
    }
    const controls=el('div',null,'translation-controls');
    controls.append(button('전체 수정 백업',()=>download({version:1,drafts})),button('백업 가져오기',()=>{
      const f=el('input'); f.type='file'; f.accept='.json'; f.onchange=async()=>{try{const data=JSON.parse(await f.files[0].text()); if(data.version!==1 || !data.drafts) throw Error(); const next={...drafts}; for(const [k,d] of Object.entries(data.drafts)){const bl=api.block(d.book,d.id); if(!bl || k!==key(d.book,d.id) || typeof d.base!=='string' || typeof d.html!=='string' || footnotes(clean(d.html))!==footnotes(clean(bl.html))) throw Error(); if(next[k]&&!confirm(d.id+'의 기존 임시 수정을 덮어쓸까요?'))continue; next[k]={...d,html:clean(d.html),reviewed:false};} if(persist(next)){refresh();review();}}catch{alert('이 서재의 유효한 수정 백업 파일을 선택하세요.');}};f.click();
    }),button('검토한 수정 공개 반영',()=>publish(host)));
    host.append(controls); document.body.append(host);
  }
  async function publish(host) {
    if(busy)return;
    const selected=Object.entries(drafts).filter(([,d])=>d.reviewed&&!d.conflict);
    if(!selected.length)return alert('먼저 공개 반영할 항목을 검토 완료로 표시하세요.');
    if(host.querySelector('.translation-auth'))return;
    const auth=el('div',null,'translation-auth');
    auth.append(el('p',selected.length+'개 문단을 공개합니다. 저장소 쓰기 권한이 있는 GitHub 토큰을 입력하세요. 토큰은 저장하지 않으며 GitHub API에만 전송합니다. 필요한 권한: 이 저장소의 Contents 읽기·쓰기.'));
    const token=el('input');token.type='password';token.autocomplete='off';token.placeholder='GitHub 토큰';token.setAttribute('aria-label','GitHub 토큰');
    const status=el('p');status.setAttribute('role','status');
    const submit=button('확인하고 공개 반영',async()=>{
      if(busy||!token.value.trim())return;
      if(selected.some(([k,d])=>!drafts[k]?.reviewed || drafts[k].html!==d.html || drafts[k].base!==d.base)) {
        status.textContent='검토 상태가 변경되었습니다. 취소한 뒤 공개 반영할 항목을 다시 선택하세요.';return;
      }
      busy=true; submit.disabled=true;
      const credential=token.value.trim();token.value='';
      const request=async(path,method='GET',data)=>{
        const r=await fetch('https://api.github.com/repos/'+repo+'/'+path,{method,headers:{Accept:'application/vnd.github+json',Authorization:'Bearer '+credential,'Content-Type':'application/json'},...(data?{body:JSON.stringify(data)}:{})});
        if(!r.ok)throw Error(r.status===401||r.status===403?'GitHub 인증 또는 저장소 쓰기 권한을 확인하세요.':r.status===422?'다른 변경이 먼저 반영되었습니다. 새로고침하여 다시 검토하세요.':'GitHub 요청 실패 ('+r.status+')'); return r.json();
      };
      try{
        status.textContent='최신 공개 본문과 충돌을 확인하는 중…';
        const ref=await request('git/ref/heads/main'), head=await request('git/commits/'+ref.object.sha);
        const tree=await request('git/trees/'+head.tree.sha), file=tree.tree.find(x=>x.path===FILE);
        const decode=blob=>new TextDecoder().decode(Uint8Array.from(atob(blob.content.replace(/\s/g,'')),c=>c.charCodeAt(0)));
        let latest={version:1,edits:{}};
        if(file){const blob=await request('git/blobs/'+file.sha);latest=JSON.parse(decode(blob));}
        let currentOriginals;
        if(selected.some(([k])=>!latest.edits[k])) {
          const index=tree.tree.find(x=>x.path==='index.html');
          if(!index)throw Error('최신 서재 파일을 찾을 수 없습니다.');
          const html=decode(await request('git/blobs/'+index.sha));
          const start=html.indexOf('window.__DATA__=')+'window.__DATA__='.length;
          currentOriginals=JSON.parse(html.slice(start,html.indexOf(';</script>',start))).books;
        }
        for(const [k,d] of selected){
          const base=latest.edits[k]?.html??currentOriginals?.[d.book]?.chapters.flatMap(c=>c.blocks).find(b=>b.id===d.id)?.html;
          if(base==null || clean(base)!==clean(d.base))throw Error(d.id+'의 공개 번역이 변경되었습니다. 새로고침 후 다시 비교·검토하세요.');
          latest.edits[k]={book:d.book,id:d.id,html:clean(d.html),at:new Date().toISOString()};
        }
        status.textContent='검토한 문단을 저장소에 반영하는 중…';
        const blob=await request('git/blobs','POST',{content:JSON.stringify(latest,null,2)+'\n',encoding:'utf-8'});
        const newTree=await request('git/trees','POST',{base_tree:head.tree.sha,tree:[{path:FILE,mode:'100644',type:'blob',sha:blob.sha}]});
        const commit=await request('git/commits','POST',{message:'교정 검토 완료: 번역 '+selected.length+'개 문단 수정',tree:newTree.sha,parents:[ref.object.sha]});
        await request('git/refs/heads/main','PATCH',{sha:commit.sha,force:false});
        published=latest.edits; const next={...drafts}; for(const[k,d]of selected)if(next[k]?.html===d.html)delete next[k];persist(next);
        status.replaceChildren(el('span','저장소에 반영했습니다. 사이트 배포 후 다른 독자에게도 보입니다. ')); const a=el('a','반영 내역');a.href='https://github.com/'+repo+'/commit/'+commit.sha;a.target='_blank';a.rel='noopener';status.append(a); auth.querySelectorAll('input,button').forEach(x=>x.disabled=true); refresh();
      }catch(e){status.textContent=e.message;submit.disabled=false;}finally{busy=false;}
    });auth.append(token,submit,button('취소',()=>{if(!busy)auth.remove();}),status);host.append(auth);token.focus();
  }
  document.addEventListener('keydown',e=>{if(e.target.closest('[contenteditable="true"],.translation-panel,.translation-inline'))e.stopImmediatePropagation();},true);
  document.addEventListener('selectionchange',()=>{if(active&&active.field.contains(getSelection()?.anchorNode))document.querySelector('.pop.selbar')?.remove();});
  document.addEventListener('click',e=>{if(!active)return;if(e.target.closest('#btn-home,#btn-toc,.ch-nav,#toc')&&!leave()){e.preventDefault();e.stopImmediatePropagation();}},true);
  window.addEventListener('beforeunload',e=>{if(busy||(active&&clean(active.field.innerHTML)!==active.initial)){e.preventDefault();e.returnValue='';}});
  window.addEventListener('storage',e=>{if(e.key===KEY){api.toast('다른 탭에서 수정 목록이 바뀌었습니다. 백업 후 새로고침하세요.');}});
  return {effective,decorate,leave,isTyping:()=>!!active,clean,
    async init(){
      try{drafts=JSON.parse(localStorage.getItem(KEY)||'{}');}catch{alert('임시 수정 데이터를 읽지 못했습니다. 브라우저 저장소를 확인하세요.');}
      const r=await fetch(FILE+'?v='+Date.now(),{cache:'no-store'});if(!r.ok)throw Error('공개 교정 파일을 불러오지 못했습니다. 새로고침해 주세요.');
      const data=await r.json();if(data.version!==1||!data.edits)throw Error('공개 교정 파일 형식 오류');published=data.edits;
    }
  };
};
