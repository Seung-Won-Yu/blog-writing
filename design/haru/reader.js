(() => {
  function reader() {
    const foot = document.querySelector('#footer .footer-brand');
    const logo = document.querySelector('#header .haru-mark');
    if (logo && foot) foot.prepend(logo.cloneNode(true));
    const subjects = new Set(['생활비 절약','생활 정보','디지털 생활','똑똑한 소비','업무 효율']);
    const oldSeries = new Set(['IT 트렌드 해설','개발 가이드','궁금한 IT 원리','개발·AI 인사이트']);
    // One byline per article, one date per archive item. Leave source bodies alone.
    for (const e of document.querySelectorAll('#content .post-item .excerpt')) {
      const text = e.textContent.trim();
      const cleaned = text.replace(/^20\d\d\.\s*\d{1,2}\.\s*\d{1,2}\.\s*\([월화수목금토일]\)\s*·\s*약\s*\d+분\s*/, '');
      const topic = e.closest('.post-item')?.querySelector('.haru-topic')?.textContent.trim();
      if (subjects.has(topic) && !e.children.length) {
        e.textContent = cleaned.replace(/(IT 트렌드 해설|개발 가이드|궁금한 IT 원리|개발·AI 인사이트)\s*30초 요약/, '30초 요약');
      } else if (cleaned && cleaned!==text && !e.children.length) e.textContent = cleaned;
    }
    const content = document.querySelector('#article-view');
    const cover = document.querySelector('#content .post-cover .inner');
    const title = cover?.querySelector('h1')?.textContent.trim();
    const id=Number(location.pathname.match(/^\/(\d+)\/?$/)?.[1]);
    if (!content || !title || !Number.isSafeInteger(id) || id<=0 || cover.querySelector('.ed-reader')) return;
    // Only normalize editorial labels. Never replace words in prose, code, links or captions.
    const topic = cover.querySelector('.category a')?.textContent.trim();
    if (subjects.has(topic)) {
      for (const label of content.querySelectorAll('.digest-project-aid > .digest-section-label')) {
        if (!label.children.length && oldSeries.has(label.textContent.trim())) label.textContent = topic;
      }
      for (const heading of content.querySelectorAll('h2.digest-news-heading')) {
        if (!heading.children.length && heading.textContent.trim()==='개발·AI 인사이트') heading.textContent='활용 방법과 선택 기준';
      }
    }
    const make=(tag,cls,text)=>{
      const node=document.createElement(tag);
      if(cls) node.className=cls;
      if(text) node.textContent=text;
      return node;
    };
    const tools=make('div','ed-reader');
    const note=make('div','ed-message');
    note.setAttribute('role','status');
    let sections = [...content.querySelectorAll('.digest-full-content .digest-subheading')];
    if (sections.length < 3) sections = [...content.querySelectorAll('.digest-news-heading, .digest-full-content h4, .tt_article_useless_p_margin > h2')];
    sections=sections.filter(h=>h.textContent.trim() && !h.closest('[hidden], [aria-hidden="true"]'));
    if(sections.length >= 3 && sections.length <= 16 && !content.querySelector('nav[aria-label*="목차"],.book-toc,.toc,#toc')) {
      const panel=make('details');
      panel.append(make('summary','','글 순서'));
      const nav=make('nav');
      nav.setAttribute('aria-label','글 순서');
      sections.forEach((h,i)=>{
        if(!h.id) {
          let name='haru-chapter-'+(i+1);
          while(document.getElementById(name)) name+='-x';
          h.id=name;
        }
        h.classList.add('ed-chapter');
        if(!h.hasAttribute('tabindex')) h.tabIndex=-1;
        const link=make('a','',h.textContent.trim());
        link.href='#'+encodeURIComponent(h.id);
        link.addEventListener('click', e=>{
          if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey) return;
          panel.open=false;
          h.focus({preventScroll:true});
        });
        nav.append(link);
      });
      panel.append(nav); tools.append(panel);
      const width=()=>tools.style.setProperty('--ed-width',tools.clientWidth+'px');
      panel.ontoggle=width;
      if(window.ResizeObserver) new ResizeObserver(width).observe(tools);
      else window.addEventListener('resize',width);
    }
    const save=make('button');
    save.type='button';
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d','M6 3h12q1 0 1 1v17l-7-4.6L5 21V4q0-1 1-1Z');
    svg.append(path);
    const label=make('span');
    save.append(svg,label);
    const shelf=make('a','ed-shelf','저장한 글');
    shelf.href='/#saved';
    tools.append(save,shelf);
    cover.append(tools,note);
    const key='haru.picks.v1', labels='haru.picks.titles.v1';
    const ids=()=>new Set(JSON.parse(localStorage.getItem(key)||'[]'));
    const update=()=>{
      let pressed=false;
      try {pressed=ids().has(id)} catch {}
      save.setAttribute('aria-pressed',String(pressed));
      save.setAttribute('aria-label',pressed?'이 글 저장 취소':'이 글 저장');
      label.textContent=pressed?'저장됨':'저장';
    };
    let timer;
    save.onclick=()=>{
      clearTimeout(timer);
      try {
        const current=ids();
        const names=JSON.parse(localStorage.getItem(labels)||'{}');
        if (current.has(id)) {current.delete(id);delete names[id]}
        else {current.add(id);names[id]=title}
        localStorage.setItem(labels,JSON.stringify(names));
        localStorage.setItem(key,JSON.stringify([...current]));
        update();
        note.textContent=current.has(id)?'이 브라우저의 저장한 글에서 다시 읽을 수 있어요.':'저장 목록에서 뺐어요.';
      } catch {note.textContent='이 브라우저에서는 저장할 수 없어요. 브라우저의 책갈피를 이용해 주세요.'}
      timer=setTimeout(()=>{note.textContent=''},3800);
    };
    window.addEventListener('storage',update);
    window.addEventListener('pageshow',update);
    update();
  }
  document.addEventListener('DOMContentLoaded',reader,{once:true});
})();
