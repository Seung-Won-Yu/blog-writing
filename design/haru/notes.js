/* 하루의 생활연구소 · 읽으면서 손이 가는 기능 (2026-12-23)
   티스토리 스킨에 haru-notes.js로 올리고 </body> 앞에서 defer로 부른다. notes.css와 함께 쓴다.
   글 본문은 고치지 않는다. 이 파일이 없어도 글은 그대로 읽힌다. */
(() => {
  // 티스토리 편집기가 용어와 설명의 구분을 지운 글. 새 글은 원고 틀에서 굵은 글씨로 나뉜다.
  const TERMS = {
    137:["id","해시","상태 파일"],
    188:["CSV","중복 키","누적 목록"],
    206:["스킬","읽기 전용","대조군"],
    213:["랭킹","종목 마스터","정밀 조회","스프레드","ETF"],
    218:["스프레드","거래대금","이동평균선","변동 폭","결측값"],
    219:["브라우저 캐시","Cache-Control","ETag","강력 새로고침"],
    221:["시크릿 모드","쿠키","브라우저 지문"],
    222:["컨텍스트","컨텍스트 설계","압축"],
    223:["거래비용","완료 표본","순기대값","다중검정","모의투자"],
    224:["시작 방식","fork","spawn","forkserver","직렬화"],
    225:["모듈","코드워드","오류 정정","위치 표시 무늬"],
    226:["PAT","GITHUB_TOKEN","packages: read","fallback"],
    227:["문자 조합 규칙","차단 목록","비밀번호 재사용","다중 인증"],
    228:["검증 신호","오라클","상태 검사","형식 검증"],
    229:["개별주","상장지수펀드","스윙","리밸런싱","모의계좌"],
    230:["Pages Router","App Router","basePath","웹뷰"],
    231:["GPS","GNSS","삼변측량","의사거리"],
    232:["Auto","우선순위","라우팅"],
    233:["쓰기 캐시","빠른 제거","꺼내기"],
    234:["모델 서빙","추론","게이트웨이","트레이스"],
    235:["운영 준비 검토","카나리 배포","변경 신호","관측 신호"],
    236:["가속도 센서","세 축"],
    238:["멱등성 키","비동기 큐","서킷 브레이커","다운스트림","정적 안정성"],
    239:["무손실 압축","뒤쪽 참조"],
    240:["JavaScript 액션","액션 런타임","배포 번들","ARC"],
    241:["바이트","GiB"],
    242:["무선망","공유기","이름 조회"],
    243:["유휴 제거","호환성 날짜","멱등성"],
    244:["RAM","메모리 압력","스왑"],
    245:["RAG","BM25","임베딩","재순위화"],
    246:["OOMKilled","request·limit","Evicted","cgroup"],
    247:["PR","Draft","CI"],
    248:["OCR","텍스트 레이어","sidecar"],
    249:["메타스토어","클라이언트 JAR","RPC"],
    250:["소스맵","오류 로그","커스텀 빌드"],
    251:["UTC","직렬화","날짜 전용 값"],
    252:["npm","잠금 파일","빌드 루트"],
    253:["SDK","Proxy","호환 API"],
    254:["논리 ID","물리 ID","변경 세트"],
    255:["타입 기반 린트","규칙 ID","npm 별칭"],
    256:["WinRM","CIM 세션","네임스페이스"],
    257:["검사 ID","체크포인트"],
    258:["API","텍스트 추출","OCR"],
    259:["인코딩","구분자","BOM"],
    260:["볼륨","할당되지 않은 공간","파일 시스템"],
    261:["동기화","저장 공간 최적화"],
    262:["dpi","JPEG 품질"],
    263:["일할 계산","데이터 초과요금"],
    264:["명시 호출","자동 선택","오호출","검사기"]
  };

  const make = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const press = (cls, text, label) => {
    const button = make('button', cls, text);
    button.type = 'button';
    if (label) button.setAttribute('aria-label', label);
    return button;
  };
  const store = {
    read() { try { return JSON.parse(localStorage.getItem('haru.steps.v1')) || {}; } catch { return {}; } },
    write(value) { try { localStorage.setItem('haru.steps.v1', JSON.stringify(value)); } catch {} },
  };

  /* 용어 풀이: 붙어 버린 용어를 나누고, 본문에 처음 나온 용어에서 바로 풀이를 연다. */
  function glossary(article, id) {
    const box = article.querySelector('.digest-project-glossary');
    if (!box) return;
    const known = (TERMS[id] || []).slice().sort((a, b) => b.length - a.length);
    const means = new Map();
    for (const row of box.querySelectorAll('div')) {
      const dt = row.querySelector('dt'), strong = row.querySelector('strong');
      const text = row.textContent.trim();
      const term = dt?.textContent.trim() || strong?.textContent.trim() || known.find(t => text.startsWith(t));
      if (!term) continue;
      const meaning = (dt ? row.querySelector('dd')?.textContent : text.slice(term.length))?.trim();
      if (!meaning) continue;
      means.set(term, meaning);
      if (!dt && !strong) row.replaceChildren(make('b', 'hn-word', term), document.createTextNode(meaning));
    }
    if (!means.size) return;

    const card = make('div', 'hn-card');
    card.id = 'hn-card';
    card.setAttribute('role', 'note');
    card.hidden = true;
    document.body.append(card);
    let open = null;
    const close = () => {
      if (!open) return;
      open.setAttribute('aria-expanded', 'false');
      open = null;
      card.hidden = true;
    };
    const show = link => {
      const term = link.dataset.term;
      close();
      card.replaceChildren(make('b', '', term), make('p', '', means.get(term)));
      card.hidden = false;
      const at = link.getClientRects()[0], width = card.offsetWidth, page = document.documentElement.clientWidth;
      const left = Math.max(16, Math.min(at.left, page - width - 16));
      const above = at.bottom + card.offsetHeight + 16 > innerHeight;
      card.style.left = left + 'px';
      card.style.top = (above ? at.top - card.offsetHeight - 8 : at.bottom + 8) + 'px';
      card.style.transformOrigin = Math.round(at.left - left + 12) + 'px ' + (above ? '100%' : '0');
      link.setAttribute('aria-expanded', 'true');
      open = link;
    };

    const waiting = new Set(means.keys());
    const spots = article.querySelectorAll('.digest-blurb, .digest-full-content p, .digest-full-content li');
    for (const spot of spots) {
      if (!waiting.size) break;
      const walker = document.createTreeWalker(spot, NodeFilter.SHOW_TEXT);
      const nodes = [];
      while (walker.nextNode()) if (!walker.currentNode.parentElement.closest('a, code, button, pre')) nodes.push(walker.currentNode);
      for (let node of nodes) {
        for (const term of [...waiting].sort((a, b) => b.length - a.length)) {
          const at = node.data.indexOf(term);
          // 다른 낱말의 일부는 건너뛴다. 뒤에 붙는 조사는 괜찮다.
          if (at < 0 || (at && /[\p{L}\p{N}]/u.test(node.data[at - 1]))) continue;
          if (/[A-Za-z0-9]$/.test(term) && /[A-Za-z0-9]/.test(node.data[at + term.length] || '')) continue;
          const link = make('a', 'hn-term', term);
          link.href = '#hn-glossary';
          link.dataset.term = term;
          link.setAttribute('role', 'button');
          link.setAttribute('aria-expanded', 'false');
          link.setAttribute('aria-describedby', card.id);
          const rest = node.splitText(at);
          rest.data = rest.data.slice(term.length);
          rest.before(link);
          waiting.delete(term);
          node = rest;
        }
      }
    }
    if (!box.id) box.id = 'hn-glossary';
    article.addEventListener('click', event => {
      const link = event.target.closest('.hn-term');
      if (!link) return;
      event.preventDefault();
      if (open === link) close(); else show(link);
    });
    article.addEventListener('keydown', event => {
      if (event.key === ' ' && event.target.matches('.hn-term')) { event.preventDefault(); event.target.click(); }
    });
    document.addEventListener('click', event => { if (open && !event.target.closest('.hn-term, .hn-card')) close(); });
    document.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });
    addEventListener('resize', close);
    document.addEventListener('scroll', close, {capture: true, passive: true});
  }

  /* 따라 할 순서: 끝낸 칸을 표시하고 이 브라우저에 기억한다. */
  function steps(article, id) {
    const lists = [...article.querySelectorAll('.digest-full-content ul, .digest-full-content ol')].filter(list => {
      if (list.closest('.digest-references, .digest-related-posts, .digest-project-aid')) return false;
      const items = [...list.children].map(li => li.textContent.trim());
      return items.length >= 2 && items.every(text => /(세요|십시오)[.]?$/.test(text)) && !list.querySelector('ul, ol');
    });
    lists.forEach((list, order) => {
      const key = id + ':' + order, items = [...list.children];
      const count = make('p', 'hn-count');
      count.setAttribute('role', 'status');
      const again = press('hn-again', '처음부터');
      const boxes = items.map((li, i) => {
        const box = press('hn-check', '', (i + 1) + '번째 할 일 끝냄');
        box.setAttribute('role', 'checkbox');
        li.prepend(box);
        return box;
      });
      const draw = done => {
        boxes.forEach((box, i) => {
          box.setAttribute('aria-checked', String(done.includes(i)));
          items[i].classList.toggle('hn-done', done.includes(i));
        });
        count.replaceChildren(done.length ? `${items.length}개 가운데 ${done.length}개 했어요` : `${items.length}개예요. 하나씩 표시하며 따라 해 보세요`);
        if (done.length) count.append(again);
      };
      const change = done => {
        const all = store.read();
        if (done.length) all[key] = done; else delete all[key];
        store.write(all);
        draw(done);
      };
      const current = () => boxes.flatMap((box, i) => box.getAttribute('aria-checked') === 'true' ? [i] : []);
      boxes.forEach((box, i) => {
        items[i].addEventListener('click', event => {
          if (!event.target.closest('a, button') && !String(getSelection())) box.click();
        });
        box.onclick = () => change(current().includes(i) ? current().filter(x => x !== i) : [...current(), i].sort());
      });
      again.onclick = () => { change([]); boxes[0].focus(); };
      list.classList.add('hn-steps');
      list.after(count);
      const saved = store.read()[key];
      draw(Array.isArray(saved) ? saved.filter(i => i >= 0 && i < items.length) : []);
    });
  }

  /* 코드 복사 */
  function code(article) {
    if (!navigator.clipboard) return;
    for (const pre of article.querySelectorAll('pre')) {
      if (pre.textContent.trim().length < 12) continue;
      const text = pre.textContent.trim(), single = !text.includes('\n') && text.length < 23;
      const row = make('div', single ? 'hn-copy hn-one' : 'hn-copy'), button = press('', '복사', '코드 복사');
      button.setAttribute('aria-live', 'polite');
      const say = text => { button.textContent = text; button.setAttribute('aria-label', text === '복사' ? '코드 복사' : text); };
      let timer;
      button.onclick = async () => {
        clearTimeout(timer);
        try { await navigator.clipboard.writeText(pre.textContent.replace(/\n$/, '')); say('복사했어요'); }
        catch { say('직접 선택해 주세요'); }
        timer = setTimeout(() => say('복사'), 1800);
      };
      row.append(button);
      // 옛 글 일부는 코드를 어두운 상자로 한 번 더 감싼다.
      const shell = pre.parentElement;
      const boxed = shell.matches('.code-wrap, div[class*="-code"]') && shell.children.length === 1;
      if (boxed) shell.classList.add('hn-shell');
      (boxed ? shell : pre).before(row);
    }
  }

  /* 그림 크게 보기: 휴대폰에서 그림 속 글자를 읽을 수 있게 한다. */
  function pictures(article) {
    const images = article.querySelectorAll('.digest-content-image');
    if (!images.length || !window.HTMLDialogElement) return;
    const dialog = make('dialog', 'hn-zoom'), pane = make('div', ''), big = make('img', ''), shut = press('', '닫기');
    pane.append(big);
    dialog.append(pane, shut);
    document.body.append(dialog);
    shut.onclick = () => dialog.close();
    pane.onclick = () => dialog.close();
    for (const img of images) {
      img.tabIndex = 0;
      img.setAttribute('role', 'button');
      img.setAttribute('aria-label', '그림 크게 보기: ' + (img.alt || '본문 그림'));
      const open = () => {
        big.src = img.currentSrc || img.src;
        big.alt = img.alt;
        dialog.setAttribute('aria-label', img.alt || '본문 그림');
        dialog.showModal();
        pane.scrollLeft = (pane.scrollWidth - pane.clientWidth) / 2;
      };
      img.addEventListener('click', open);
      img.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); open(); } });
    }
  }

  /* 지금 읽는 곳: PC는 옆 빈 자리, 휴대폰은 위로 올릴 때 나오는 줄에 보여 준다. */
  function place(article) {
    const nav = document.querySelector('.ed-reader nav');
    const links = nav ? [...nav.querySelectorAll('a')] : [];
    const heads = links.map(a => document.getElementById(decodeURIComponent(a.hash.slice(1))));
    if (heads.length < 3 || heads.some(h => !h)) return;
    const aside = document.getElementById('aside'), wrap = document.querySelector('#container .content-wrap');
    const list = () => {
      const copy = nav.cloneNode(true);
      copy.querySelectorAll('a').forEach((a, i) => a.addEventListener('click', event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        heads[i].focus({preventScroll: true});
      }));
      return copy;
    };

    const rail = make('div', 'hn-rail'), side = list();
    side.setAttribute('aria-label', '지금 읽는 곳');
    side.prepend(make('p', '', '글 순서'));
    rail.append(side);
    aside?.append(rail);
    const fit = () => { if (aside && wrap) rail.style.height = Math.max(0, article.getBoundingClientRect().bottom - rail.getBoundingClientRect().top) + 'px'; };

    const bar = make('div', 'hn-bar'), details = make('details'), summary = make('summary'), now = make('span'), line = make('i');
    const sheet = list();
    sheet.addEventListener('click', event => { if (event.target.closest('a')) details.open = false; });
    summary.append(now);
    details.append(summary, sheet);
    bar.append(details, line);
    document.body.append(bar);
    document.addEventListener('click', event => { if (details.open && !event.target.closest('.hn-bar')) details.open = false; });

    // 스킨에 따라 문서가 아니라 body가 스크롤된다.
    const offset = () => Math.max(scrollY, document.body.scrollTop);
    let last = offset(), active = -2, queued = false;
    const draw = () => {
      queued = false;
      const box = article.getBoundingClientRect(), edge = innerHeight * .3;
      const index = heads.reduce((found, h, i) => h.getBoundingClientRect().top < edge ? i : found, -1);
      const done = Math.min(1, Math.max(0, (innerHeight * .5 - box.top) / box.height));
      line.style.transform = 'scaleX(' + done.toFixed(4) + ')';
      if (index !== active) {
        active = index;
        now.textContent = index < 0 ? '글 순서' : links[index].textContent;
        for (const group of [side, sheet]) group.querySelectorAll('a').forEach((a, i) => {
          a.classList.toggle('hn-past', i < index);
          if (i === index) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current');
        });
      }
      const inside = heads[0].getBoundingClientRect().top < 0 && box.bottom > innerHeight * .5;
      const y = offset();
      if (Math.abs(y - last) > 6 || !inside) {
        if (!details.open) bar.toggleAttribute('data-on', inside && y < last);
        last = y;
      }
    };
    const ask = () => { if (!queued) { queued = true; requestAnimationFrame(draw); } };
    document.addEventListener('scroll', ask, {capture: true, passive: true});
    addEventListener('resize', () => { fit(); ask(); });
    if (window.ResizeObserver) new ResizeObserver(fit).observe(document.getElementById('container'));
    fit();
    draw();
  }

  /* 홈: 표지는 손가락으로 넘기고, 검색은 블로그 전체 글까지 찾는다. */
  function home(root) {
    const hero = root.querySelector('.hr-feature'), dialog = root.querySelector('dialog');
    const arrows = hero ? [...hero.querySelectorAll('button')] : [];
    const turn = to => arrows.find(b => (b.getAttribute('aria-label') || '').includes(to));
    if (hero && turn('다음') && turn('이전')) {
      hero.addEventListener('click', event => { if (event.target.closest('button')) root.classList.add('hn-live'); }, true);
      let from = null;
      hero.addEventListener('touchstart', event => { from = event.touches.length === 1 ? [event.touches[0].clientX, event.touches[0].clientY] : null; }, {passive: true});
      hero.addEventListener('touchend', event => {
        if (!from) return;
        const x = event.changedTouches[0].clientX - from[0], y = event.changedTouches[0].clientY - from[1];
        from = null;
        if (Math.abs(x) > 44 && Math.abs(x) > Math.abs(y) * 1.6) turn(x < 0 ? '다음' : '이전').click();
      }, {passive: true});
    }
    const field = dialog?.querySelector('input[type=search]'), results = dialog?.querySelector('.hr-results');
    if (!field || !results) return;
    const more = make('div', 'hn-more');
    results.after(more);
    // 화·목 글을 만들 때 맞추는 공개 글 목록을 처음 검색할 때 한 번만 받는다. 티스토리에는 요청하지 않는다.
    let posts;
    const load = () => posts ||= fetch('https://cdn.jsdelivr.net/gh/Seung-Won-Yu/blog-writing@main/config/tistory_public_posts.json')
      .then(r => r.ok ? r.json() : {posts: []}).then(d => d.posts.slice().reverse()).catch(() => []);
    const plain = text => text.toLowerCase().replace(/\s+/g, '');
    const find = async () => {
      const q = field.value.trim();
      const rows = q.length < 2 || field.closest('form').hidden ? [] : await load();
      if (q !== field.value.trim()) return;
      const shown = new Set([...results.querySelectorAll('a')].map(a => new URL(a.href).pathname));
      const words = q.split(/\s+/).map(plain);
      const found = rows.filter(p => !shown.has('/' + p.id) && words.every(w => plain(p.title).includes(w))).slice(0, 6);
      more.replaceChildren();
      if (!found.length) return;
      more.append(make('p', '', '다른 글에서도 찾았어요'));
      for (const p of found) { const a = make('a', '', p.title); a.href = '/' + p.id; more.append(a); }
    };
    field.addEventListener('input', find);
    dialog.addEventListener('close', () => more.replaceChildren());
  }

  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('haru');
    if (root) home(root);
    const article = document.getElementById('article-view');
    const id = location.pathname.match(/^\/(\d+)\/?$/)?.[1];
    if (!article || !id) return;
    // 하나가 실패해도 나머지는 붙인다.
    for (const part of [glossary, steps, code, pictures, place]) {
      try { part(article, id); } catch (error) { console.warn('haru-notes', part.name, error); }
    }
  }, {once: true});
})();
