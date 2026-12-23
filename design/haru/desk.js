/* 하루의 생활연구소 · 책상 콘셉트 (2026-12-23)
   질문은 크게, 답은 바로, 하루의 말은 손글씨로. 글 본문의 글자는 바꾸지 않는다.
   스킨에는 haru-desk.js로 올리고 본문 바로 뒤, desk-posts.js 다음에 부른다. 화면을 그리기 전에 끝나야 해서 defer를 쓰지 않는다. */
(() => {
  const POSTS = window.HARU_POSTS || {};                    // 글마다 [답 한 줄, 벽 색, 책상 색, 경계, 흰 글자]
  const SITE = 'https://won0322.tistory.com/';
  const SCENES = 'https://seung-won-yu.github.io/blog-writing/scenes.json';   // desk-posts.js에 없는 새 글. 원고를 만들 때 제목으로 적어 둔다
  const TITLES = 'https://cdn.jsdelivr.net/gh/Seung-Won-Yu/blog-writing@main/config/tistory_public_posts.json';
  const calm = matchMedia('(prefers-reduced-motion:reduce)'), mouse = matchMedia('(hover:hover) and (pointer:fine)');
  const OUT = 'cubic-bezier(.23,1,.32,1)';
  const make = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text) el.textContent = text; return el; };
  const link = (id, cls, text) => { const a = make('a', cls, text); a.href = SITE + id; return a; };
  const idOf = href => Number((href || '').match(/\/(\d+)(?:[?#].*)?$/)?.[1]);
  const seen = (el, run, need = .5) => {                    // 화면에 들어올 때 한 번만
    const io = new IntersectionObserver(rows => { if (rows.some(r => r.isIntersecting)) { io.disconnect(); run(); } }, { threshold: need });
    io.observe(el);
  };
  const tone = (el, id, rest = 59) => {                     // rest: 벽과 책상이 한 색일 때 제목이 앉는 높이
    const p = POSTS[id]; if (!p) return;
    el.style.setProperty('--wall', p[1]); el.style.setProperty('--top', p[2] || p[1]); el.style.setProperty('--cut', (p[3] || rest) + '%');
    el.classList.toggle('dk-dark', !!p[4]);
  };

  const plain = text => (text || '').replace(/\s+/g, '');
  const soft = el => {                                      // RNN·LSTM·Transformer처럼 붙은 이름은 가운뎃점 뒤에서 줄을 바꾼다. 글자는 그대로
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), found = [];
    while (walk.nextNode()) found.push(walk.currentNode);
    for (const n of found) {
      const parts = n.data.split(/(?<=[^\s·/]{3}[·/])(?=[^\s·/]{3})/);
      if (parts.length > 1) n.replaceWith(...parts.flatMap((t, i) => i ? [document.createElement('wbr'), t] : [t]));
    }
  };
  const later = [];                                         // 새 글의 색과 답을 받은 뒤 다시 칠할 곳
  const know = (id, title, paint) => { if (id && !POSTS[id]) later.push([id, plain(title), paint]); paint(); };

  /* 신문 보는 고양이: 마우스를 눈으로 따라온다 */
  const EYES = [[277, 146, 24.5, 20, 17, -1.5], [360, 137, 21.5, 20, 16, -4]];   // 눈 가운데, 반지름, 그림 속 눈동자 자리
  function makeCat(cls) {
    const box = make('span', 'dk-cat ' + cls); box.setAttribute('aria-hidden', 'true');
    box.innerHTML = '<svg viewBox="0 0 640 427"><defs>' + EYES.map((e, i) => `<clipPath id="${cls}-eye${i}"><ellipse cx="${e[0]}" cy="${e[1]}" rx="${e[2]}" ry="${e[3]}"/></clipPath>`).join('') + '</defs>'
      + EYES.map((e, i) => `<g clip-path="url(#${cls}-eye${i})"><ellipse class="dk-iris" cx="${e[0] + e[4]}" cy="${e[1] + e[5]}" rx="11" ry="13"/><g class="dk-pupil"><ellipse cx="${e[0]}" cy="${e[1]}" rx="6.8" ry="9"/></g></g>`).join('') + '</svg>';
    const pupils = [...box.querySelectorAll('.dk-pupil')], rest = EYES.map(e => [e[4], e[5]]);
    let now = rest.map(p => [...p]), goal = rest, frame = 0, near = false;
    const draw = () => pupils.forEach((p, i) => p.setAttribute('transform', `translate(${now[i][0].toFixed(2)} ${now[i][1].toFixed(2)})`));
    const step = () => {
      let left = 0;
      now = now.map((p, i) => p.map((v, j) => { const d = goal[i][j] - v; left = Math.max(left, Math.abs(d)); return v + d * .2; }));
      draw(); frame = left > .15 ? requestAnimationFrame(step) : 0;
    };
    const go = next => { goal = next; if (!frame) frame = requestAnimationFrame(step); };
    draw();
    if (mouse.matches && !calm.matches) {
      new IntersectionObserver(rows => { near = rows.at(-1).isIntersecting; }).observe(box);
      document.addEventListener('pointermove', e => {
        if (!near) return;
        const r = box.getBoundingClientRect(), x = e.clientX - (r.left + r.width / 2), y = e.clientY - (r.top + r.height * .33), far = Math.hypot(x, y) || 1, pull = Math.min(1, far / 160);
        go(EYES.map(() => [x / far * 16 * pull, y / far * 9 * pull]));
      }, { passive: true });
      document.documentElement.addEventListener('pointerleave', () => go(rest));
    }
    return box;
  }

  /* 목록: 질문과 그 글의 답 한 줄 */
  const list = [...document.querySelectorAll('#content .post-item')];
  document.querySelectorAll('.post-cover h1, #content .post-item .title, .related-articles .title').forEach(soft);
  list.forEach(item => {
    const a = item.querySelector('a'), id = idOf(a.getAttribute('href')), text = item.querySelector('.excerpt');
    const topic = item.querySelector('.haru-topic'), date = item.querySelector('.meta');
    if (topic && date) { const by = make('span', 'dk-by'); topic.before(by); by.append(topic, date); }
    know(id, item.querySelector('.title')?.textContent, () => { if (POSTS[id] && text) text.replaceChildren(make('span', 'dk-line', POSTS[id][0])); });
    a.addEventListener('click', () => { const img = item.querySelector('.thum'); if (img) img.style.viewTransitionName = 'dk-cover'; });   // 누른 그림이 글 머리 그림으로 이어진다
  });

  const home = document.getElementById('haru');
  if (home) {
    document.body.classList.add('dk-home');
    const tools = home.querySelector('.hr-utils'), drawer = document.querySelector('#header .util .menu');
    if (tools && drawer) {                                  // 휴대폰 홈에는 메뉴 단추가 없어 전체 분류를 볼 수 없었다. 다른 화면의 서랍을 그대로 연다
      const open = make('button', 'dk-menu'); open.type = 'button'; open.setAttribute('aria-label', '메뉴');
      open.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6.5h18M3 12h18M3 17.5h18"/></svg>';
      open.addEventListener('click', () => drawer.click()); tools.append(open);
    }
    const scene = home.querySelector('.hr-feature'), title = scene.querySelector('.hr-title'), intro = scene.querySelector('.hr-intro'), hero = scene.querySelector('.hr-hero');
    const paint = () => {
      const id = idOf(title.getAttribute('href')); tone(scene, id);
      scene.classList.toggle('dk-long', title.textContent.length > 40);
      if (!POSTS[id]) return;
      if (intro.textContent !== POSTS[id][0]) intro.textContent = POSTS[id][0];
      intro.hidden = false;                                 // 새 글은 요약이 없어 스킨이 이 자리를 숨겨 둔다
    };
    paint(); later.push([0, '', paint]);
    new MutationObserver(paint).observe(title, { attributes: true, attributeFilter: ['href'] });

    /* 장면 넘기기: 벽 색과 그림이 함께, 제목이 바로 뒤, 답은 제자리에서 나타난다 */
    const [prev, next] = [...scene.querySelectorAll('.hr-switch button')];
    const turn = (way, from = 0) => {
      if (calm.matches) return;
      const enter = (el, x, delay, time) => {
        if (!el) return; el.getAnimations().forEach(a => a.cancel());
        el.animate([{ opacity: 0, transform: `translateX(${x}px)` }, { opacity: 1, transform: 'none' }], { duration: time, delay, easing: OUT, fill: 'backwards' });
      };
      enter(hero.querySelector('img:last-child'), way * 44 + from, 0, 460); enter(title, way * 18 + from * .4, 50, 380); enter(intro, 0, 120, 320);
    };
    let old = null;
    scene.addEventListener('click', e => {
      const a = e.target.closest('a'), b = e.target.closest('.hr-switch button'); old = null;
      if (a) hero.style.viewTransitionName = 'dk-cover';                                  // 첫 장면이 글 머리 장면으로 이어진다
      if (b && (e.detail || scene.dkFrom) && !calm.matches) { old = hero.querySelector('img:last-child').cloneNode(); old.style.transform = scene.dkFrom?.at || ''; }   // 자판으로 넘길 때는 바로 바뀐다
    }, true);
    scene.addEventListener('click', e => {
      const b = e.target.closest('.hr-switch button'); if (!b || !old) return;
      const from = scene.dkFrom?.x || 0, gone = old; old = null; scene.dkFrom = null;
      hero.querySelectorAll('.dk-old').forEach(i => i.remove());
      gone.classList.add('dk-old'); hero.prepend(gone);
      gone.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, easing: 'ease', fill: 'forwards' }).finished.then(() => gone.remove(), () => gone.remove());
      turn(b === prev ? -1 : 1, from);
    });
    let start = null;
    const pull = x => { for (const [el, k] of [[hero.querySelector('img:last-child'), .5], [title, .22]]) if (el) el.style.transform = x ? `translateX(${x * k}px)` : ''; };
    scene.addEventListener('touchstart', e => { start = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY, t: e.timeStamp, side: null } : null; }, { passive: true });
    scene.addEventListener('touchmove', e => {
      if (!start) return; const x = e.touches[0].clientX - start.x, y = e.touches[0].clientY - start.y;
      if (start.side === null && Math.hypot(x, y) > 8) start.side = Math.abs(x) > Math.abs(y) * 1.3;
      if (start.side) { start.dx = x; if (!calm.matches) pull(x); }
    }, { passive: true });
    const drop = e => {
      if (!start?.side) { start = null; return; }
      const x = start.dx || 0, fast = Math.abs(x) / Math.max(1, e.timeStamp - start.t) > .35; start = null;
      const img = hero.querySelector('img:last-child');
      if (e.type === 'touchend' && (Math.abs(x) > 70 || fast && Math.abs(x) > 16)) { scene.dkFrom = { x: x * .2, at: img.style.transform }; pull(0); (x < 0 ? next : prev).click(); return; }
      for (const el of [img, title]) if (el?.style.transform) { const at = el.style.transform; el.style.transform = ''; el.animate([{ transform: at }, { transform: 'none' }], { duration: 260, easing: OUT }); }
    };
    scene.addEventListener('touchend', drop); scene.addEventListener('touchcancel', drop);

    const after = make('div', 'dk-after');
    after.append(logs(), asks()); document.getElementById('container').after(after);
  }

  /* 직접 재 본 기록: 막대 길이는 실제 비율, 줄과 이름은 글에 있는 값 그대로 */
  function logs() {
    const box = make('section', 'dk-log'); box.setAttribute('aria-labelledby', 'dk-log-title');
    const h = make('h2', '', '직접 재 본 기록'); h.id = 'dk-log-title';
    const all = make('a', 'dk-all', '실험 자료 모두 보기'); all.href = 'https://seung-won-yu.github.io/blog-writing/lab/';
    const head = make('div', 'dk-head'); head.append(h, all);
    const bars = (from, to, ratio) => `<span class="dk-bars" style="--r:${ratio}"><span><i></i><b>${from}</b></span><span><i></i><strong>${to}</strong></span></span>`;
    const rows = ['문의 답변 30분', '원고 교정 45분', '문의 답변 30분', '재고 확인 30분'].map((t, i) => `<span class="dk-row${i === 2 ? ' dk-same' : ''}">${t}${i === 2 ? '<svg viewBox="0 0 200 20" preserveAspectRatio="none" aria-hidden="true"><path pathLength="1" d="M2 12q48-9 97-3t99-3"/></svg>' : ''}</span>`).join('');
    const sheet = ['#fff3d6', '#ffc348', '#fff3d6', '#9db8dc', '#fff3d6', '#48c775'].map((c, i) => `<svg viewBox="0 0 46 58" style="--i:${i};--c:${c}" aria-hidden="true"><path d="M4 4h26l12 12v38H4z"/><path d="M30 4v12h12"/><path class="t" d="M11 27h22M11 35h24M11 43h15"/></svg>`).join('');
    const LOG = [
      [262, '스캔한 서류 26장을 PDF 하나로 묶고 사진 품질만 80%로 낮췄어요', bars('10.3MB', '4.78MB', 4.78 / 10.3)],
      [239, '같은 문장을 100번 적은 글 파일을 ZIP으로 압축했어요', bars('1,700바이트', '152바이트', 152 / 1700)],
      [188, '이틀 치 업무 CSV를 합치면서 겹친 기록 한 건을 걸러냈어요', `<span class="dk-merge"><span class="dk-rows">${rows}</span><span class="dk-sum"><b>4행</b><strong>3행</strong></span></span>`],
      [210, '다운로드 폴더의 파일을 옮겼다가 처음 자리로 되돌렸어요', `<span class="dk-files"><span class="dk-sheets">${sheet}</span><strong>6개 모두 제자리</strong></span>`]
    ];
    const ul = make('ul');
    for (const [id, what, art] of LOG) {
      const li = make('li'), a = link(id, ''), draw = make('span', 'dk-draw'); draw.innerHTML = art; draw.style.setProperty('--c', id === 188 ? '#e08a00' : POSTS[id]?.[1]);
      a.append(make('span', 'dk-what', what), draw); li.append(a); ul.append(li);
      seen(draw, () => draw.classList.add('is-on'), .7);
    }
    box.insertAdjacentHTML('afterbegin', '<svg class="dk-sr" aria-hidden="true"><filter id="dk-pencil" x="-2%" y="-10%" width="104%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".03 .4" numOctaves="3" seed="4" result="s"/><feDisplacementMap in="SourceGraphic" in2="s" scale="5" xChannelSelector="R" yChannelSelector="G" result="d"/><feTurbulence type="fractalNoise" baseFrequency=".05 .5" numOctaves="3" seed="9"/><feColorMatrix values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -4 3.5" result="g"/><feComposite in="d" in2="g" operator="in"/></filter><filter id="dk-wobble" x="-6%" y="-6%" width="112%" height="112%"><feTurbulence type="fractalNoise" baseFrequency=".05" numOctaves="2" seed="7" result="s"/><feDisplacementMap in="SourceGraphic" in2="s" scale="3" xChannelSelector="R" yChannelSelector="G"/></filter></svg>');
    box.append(head, ul); return box;
  }
  function asks() {
    const box = make('section', 'dk-ask'); box.setAttribute('aria-labelledby', 'dk-ask-title');
    const q = make('h2', '', '문득 궁금할 때'); q.id = 'dk-ask-title';
    const ul = make('ul');
    home.querySelectorAll('.hr-questions a').forEach(a => {
      const id = idOf(a.href), li = make('li'), to = link(id, ''); to.append(make('span', 'dk-q', a.textContent.trim()));
      if (POSTS[id]) { const say = make('span', 'dk-a'); say.append(make('span', 'dk-line', POSTS[id][0])); to.append(say); }
      li.append(to); ul.append(li);
    });
    box.append(q, ul); return box;
  }

  const here = document.querySelector('#gnb [aria-current]'); if (here) { const row = here.closest('ul'); row.scrollLeft = here.offsetLeft - 20; }

  /* 옆칸: 고양이, 시간에 맞춘 인사, 아무 글이나 한 편 */
  const card = document.querySelector('.dev-profile-card');
  if (card) {
    const hour = new Date().getHours(), hi = hour >= 5 && hour < 11 ? '좋은 아침이에요, 하루예요.' : hour >= 21 || hour < 5 ? '늦은 밤이네요, 하루예요.' : '안녕하세요, 하루예요.';
    if (!document.querySelector('.post-cover')) {
      card.prepend(makeCat('dk-cat-side'));
      const pick = make('button', 'dk-pick', '아무 글이나 한 편 골라 줘'); pick.type = 'button';
      const got = make('p', 'dk-got'); got.setAttribute('role', 'status');
      let pool = null, last = 0;
      pick.addEventListener('click', async () => {
        try { pool ||= (await (await fetch(TITLES)).json()).posts.filter(p => POSTS[p.id]); } catch { got.textContent = '목록을 못 불러왔어요. 잠시 뒤 다시 눌러 주세요.'; return; }
        let one; do one = pool[Math.floor(Math.random() * pool.length)]; while (one.id === last && pool.length > 1); last = one.id;
        got.replaceChildren(make('span', 'dk-hand', '이 글은 어때요?'), link(one.id, '', one.title)); pick.textContent = '다른 글로';
        if (!calm.matches) got.animate([{ opacity: 0, transform: 'translateY(-6px)' }, { opacity: 1, transform: 'none' }], { duration: 220, easing: OUT });
      });
      card.append(pick, got);
    }
    card.querySelector('h2')?.after(make('p', 'dk-hand', hi));
  }

  /* 카테고리 화면 머리 */
  const shelf = document.querySelector('#tt-body-category #content .post-header');
  if (shelf) {
    const name = shelf.querySelector('h1 span')?.textContent.trim() || '', count = shelf.querySelector('h1 em');
    document.body.classList.add('dk-shelf'); document.getElementById('container').dataset.shelf = name;
    if (count) count.textContent = '글 ' + count.textContent.trim() + '편';
  }

  /* 글 화면 */
  const cover = document.querySelector('.post-cover'), post = cover && document.getElementById('article-view');
  if (post) {
    const id = Number(location.pathname.match(/^\/(\d+)\/?$/)?.[1]), room = document.getElementById('container'), title = cover.querySelector('h1');
    document.body.classList.add('dk-post');
    const lead = post.querySelector('.digest-news-card'), tail = post.querySelector('.digest-closing, .digest-references, .digest-related-posts');
    if (lead && tail) for (const aid of post.querySelectorAll('.digest-project-aid')) {   // 옛 글의 요약은 본문을 다 읽은 뒤에 보여 준다. 짧은 용어 풀이는 앞에 둔다
      if (aid.querySelector('.digest-bullet-list') && aid.compareDocumentPosition(lead) & Node.DOCUMENT_POSITION_FOLLOWING) tail.before(aid);
      const name = aid.querySelector('.digest-project-glossary h3');
      if (name && lead.compareDocumentPosition(aid) & Node.DOCUMENT_POSITION_FOLLOWING) name.textContent = '이 글에 나온 말';
    }
    let art = post.querySelector('.digest-cover-figure');                       // 본문 첫 그림을 제목 옆 장면으로 올린다
    const thumb = cover.getAttribute('style')?.match(/url\((['"]?)(.*?)\1\)/)?.[2];
    if (!art && thumb) { art = make('figure'); const img = make('img'); img.src = thumb; img.alt = ''; art.append(img); cover.after(art); }   // 옛 형식 글은 대표 그림을 쓴다
    if (art) { art.classList.add('dk-art'); document.body.classList.add('dk-scene'); }
    if (title.textContent.trim().length > 40) cover.classList.add('dk-long');
    const facts = cover.querySelector('.meta'), size = letters(post), refs = post.querySelectorAll('.digest-reference-list li').length;
    facts?.append(make('span', 'dk-time', `읽는 데 ${Math.max(1, Math.round(size / 600))}분쯤`));
    if (refs) { const list = post.querySelector('.digest-references'), a = make('a', 'dk-refs', `참고 자료 ${refs}개`); list.id ||= 'haru-references'; a.href = '#' + list.id; facts?.append(a); }

    know(id, title.textContent, () => { tone(room, id, 66); marker(POSTS[id]?.[0]); });
    after(() => {                                                              // 따라오는 글 순서는 notes.js가 만든 뒤에 옮긴다
      const rail = document.querySelector('.hn-rail'), side = document.getElementById('aside');
      if (rail && side) { (side.querySelector('.sidebar-1') || side.firstElementChild).after(rail); dispatchEvent(new Event('resize')); }
    });
    const bye = post.querySelector('.digest-closing'); if (bye) { bye.classList.add('dk-bye'); bye.prepend(makeCat('dk-cat-bye')); }
  }
  function letters(box) {                                                      // 광고 코드와 예제 코드는 읽는 시간에서 뺀다
    const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); let n, sum = 0;
    while ((n = walk.nextNode())) if (!n.parentElement.closest('script, style, noscript, pre, .container_postbtn, .another_category')) sum += n.data.replace(/\s+/g, ' ').length;
    return sum;
  }
  function marker(line) {
    if (line) for (const p of post.querySelectorAll('p, li')) {
      const at = p.textContent.indexOf(line); if (at < 0) continue;
      const walk = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), range = document.createRange(); let n, past = 0, begun = false;
      while ((n = walk.nextNode())) {
        const end = past + n.length;
        if (!begun && at < end) { range.setStart(n, at - past); begun = true; }
        if (begun && at + line.length <= end) { range.setEnd(n, at + line.length - past); break; }
        past = end;
      }
      const mark = make('mark', 'dk-mark'); mark.append(range.extractContents()); range.insertNode(mark);
      seen(mark, () => mark.classList.add('is-on'), .9); break;
    }
  }

  after(() => { document.querySelector('.dk-home .tab-ui a[href="#popular"]')?.click(); });   // 왼쪽에 최근 글이 있으니 옆칸은 인기글부터 보여 준다
  function after(run) { document.addEventListener('DOMContentLoaded', () => setTimeout(run), { once: true }); }

  /* 스킨에 아직 없는 새 글: 답 한 줄과 표지 색을 제목으로 찾는다. 못 받으면 기본 색과 티스토리 요약이 그대로 남는다. */
  document.addEventListener('DOMContentLoaded', () => {
    const fresh = later.filter(x => x[0]);
    if (!fresh.length) return;
    fetch(SCENES).then(r => r.ok ? r.json() : {}).then(d => {
      const scenes = new Map(Object.entries(d.posts || {}).map(([t, scene]) => [plain(t), scene]));
      for (const [id, name] of fresh) if (!POSTS[id] && scenes.has(name)) POSTS[id] = scenes.get(name);
      later.forEach(x => x[2]());
    }).catch(() => {});
  }, { once: true });
})();
