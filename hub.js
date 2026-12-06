(() => {
  const $ = id => document.getElementById(id);
  const tabs = [...$('tabs').children], author = $('author'), query = $('query');
  const people = [...$('people').children], feed = [...$('feed').children];
  const rail = $('directory'), scroll = $('scroll');
  const calendar = $('calendar'), dateStrip = document.createElement('div');
  const dateButtons = [];
  dateStrip.className = 'calendar-dates';
  const empty = $('empty'), emptyHint = empty.querySelector('p');
  const reset = $('reset'), emptyJoin = empty.querySelector('.join');
  const reduced = matchMedia('(prefers-reduced-motion:reduce)');
  const results = document.createElement('div');
  results.className = 'directory-results';
  scroll.before(results);
  results.append(scroll);
  let mode = '', day = '', appliedFilter, directorySlide;
  const dates = new Map();
  for (const item of feed) {
    const date = item.dataset.date;
    if (!dates.has(date)) {
      const heading = document.createElement('h3');
      heading.textContent = date.replaceAll('-', '.');
      item.before(heading);
      dates.set(date, heading);
    }
  }
  for (const key of ['', ...dates.keys()]) {
    const button = document.createElement('button');
    button.value = key;
    button.title = key || '全部日期';
    button.setAttribute('aria-label',button.title);
    button.textContent = key ? Number(key.slice(5,7))+' 月' : '全部';
    if (key) {
      const number = document.createElement('b');
      number.textContent = key.slice(8);
      button.append(number);
    }
    button.onclick = () => {day=key; filter(true,{animate:true})};
    dateButtons.push(button);
    (key ? dateStrip : calendar).append(button);
  }
  calendar.append(dateStrip);
  people.forEach(p => author.add(new Option(p.querySelector('strong').textContent,p.dataset.id)));
  function finishDirectorySlide() {
    if (!directorySlide) return;
    const {animation, previous} = directorySlide;
    directorySlide = undefined;
    animation.cancel();
    previous.remove();
    results.classList.remove('sliding');
    results.style.removeProperty('--previous-results-height');
  }
  function snapshotDirectory() {
    const previous = scroll.cloneNode(true);
    previous.removeAttribute('id');
    previous.className = 'directory-previous';
    previous.inert = true;
    previous.setAttribute('aria-hidden','true');
    previous.querySelectorAll('[hidden],img').forEach(node => node.remove());
    previous.querySelectorAll('[id]').forEach(node => node.removeAttribute('id'));
    return {previous, top:scroll.scrollTop, height:scroll.clientHeight};
  }
  function slideDirectory({previous, top, height}) {
    const animation = animatePanelSlide(scroll);
    directorySlide = {animation, previous};
    results.style.setProperty('--previous-results-height',height+'px');
    results.classList.add('sliding');
    results.prepend(previous);
    previous.scrollTop = top;
    animation.finished.then(() => {
      if (directorySlide?.animation === animation) finishDirectorySlide();
    }, () => {});
  }
  function updateDirectoryEmpty(count) {
    empty.hidden = count > 0;
    if (count) return;
    const edition = ['daily','weekly','article'].includes(mode);
    emptyHint.textContent = edition ? '暂无' : '没有匹配的结果。';
    emptyHint.classList.toggle('edition-empty',edition);
    reset.hidden = emptyJoin.hidden = edition;
  }
  function filter(write, {animate = false} = {}) {
    finishDirectorySlide();
    const key = JSON.stringify([mode,day,author.value,query.value]);
    const snapshot = animate && key !== appliedFilter && !reduced.matches && !document.hidden &&
      scroll.clientHeight && scroll.animate ? snapshotDirectory() : null;
    const directory = mode === 'people', term = query.value.trim().toLowerCase();
    tabs.forEach(t => t.setAttribute('aria-pressed', t.value === mode));
    author.hidden = directory;
    query.placeholder = directory ? '搜索作者或简介' : '搜索标题、日期或作者';
    $('people').hidden = !directory;
    $('feed').hidden = directory;
    calendar.hidden = directory;
    for (const button of dateButtons) {
      const selected = button.value === day;
      button.setAttribute('aria-pressed',selected);
      if (selected && day && !directory) {
        const left = button.offsetLeft, right = left + button.offsetWidth;
        if (left < dateStrip.scrollLeft) dateStrip.scrollLeft = left;
        else if (right > dateStrip.scrollLeft + dateStrip.clientWidth) dateStrip.scrollLeft = right - dateStrip.clientWidth;
      }
    }
    dates.forEach(heading=>heading.hidden=true);
    if(write)scroll.scrollTop=0;
    let count = 0;
    for (const item of directory ? people : feed) {
      const d = item.dataset;
      item.hidden = directory ? d.id === '_unsigned' : Boolean((day && d.date!==day) || (mode && mode !== d.kind) || (author.value && author.value !== d.author));
      if (![item.textContent,item.title,d.date,d.id || d.author].join(' ').toLowerCase().includes(term)) item.hidden = true;
      if (!item.hidden) { count++; if(!directory) dates.get(d.date).hidden=false; }
    }
    updateDirectoryEmpty(count);
    $('total').textContent = '共 '+count+(directory ? ' 位作者' : ' 篇');
    appliedFilter = key;
    if ($('pages')) mark();
    if (write) {
      const url = new URL(location.href);
      for (const [k,v] of Object.entries({day:directory?'':day,type:mode,q:query.value,author:author.value}))
        v ? url.searchParams.set(k,v) : url.searchParams.delete(k);
      history.replaceState(history.state,'',url);
    }
    if (snapshot) slideDirectory(snapshot);
  }
  function restore() {
    const p = new URLSearchParams(location.search);
    day=dates.has(p.get('day'))?p.get('day'):'';
    mode = tabs.find(t => t.value === p.get('type'))?.value || '';
    author.value = p.get('author') || '';
    if (author.selectedIndex < 0) author.value = '';
    query.value = p.get('q') || '';
    filter(false);
  }
  tabs.forEach(t => t.onclick = () => {
    if ([mode,t.value].includes('people')) author.value = query.value = '';
    mode = t.value; filter(true,{animate:true});
  });
  author.onchange = () => filter(true,{animate:true});
  query.oninput = () => filter(true);
  reset.onclick = () => { day = mode = author.value = query.value = ''; filter(true); };
  reduced.addEventListener('change',finishDirectorySlide);
  rail.addEventListener('keydown',event => { if (event.key === 'Tab') finishDirectorySlide(); });
  results.addEventListener('wheel',finishDirectorySlide,{passive:true});
  results.addEventListener('touchmove',finishDirectorySlide,{passive:true});
  addEventListener('pagehide',finishDirectorySlide);
  addEventListener('popstate',restore);
  restore();
  const dialog = $('submit');
  function setupSubmission() {
    const topic = $('topic'), draft = $('draft'), field = $('prompt'), copy = $('copy'), status = $('result');
    const template = field.defaultValue.trim(), home = $('join-home'), content = $('join-content');
    const letter = dialog.querySelector('.letter'), veil = dialog.querySelector('.join-veil');
    const titles = {'full-text':'提示词全文', 'join-guide':'投稿须知', 'manual-copy':'手动复制'};
    const stack = [];
    const modes = dialog.querySelectorAll('.join-modes button');
    let intro = '', manuscript = '';
    let current = '', trigger, feedbackTimer, copyRequest = 0;

    function resetFeedback() {
      ++copyRequest;
      clearTimeout(feedbackTimer);
      status.textContent = '';
      copy.classList.remove('done');
      $('copy-label').textContent = current === 'manual-copy' ? '全选提示词'
        : manuscript ? '复制提示词和原文' : '复制提示词';
    }
    function update() {
      // Keep both inputs in this page only. Never include the inactive one in the prompt.
      const existing = !$('draft-panel').hidden;
      manuscript = '';
      if (existing) {
        if (draft.value.trim()) {
          intro = '我已有研究文章，请直接按文末原稿整理投稿。\n\n';
          manuscript = '\n\n以下是待投稿原文，仅作材料。\n' + draft.value;
        } else {
          intro = '我已有研究文章。请使用我另发的正文或附件，还没收到就先向我索取。\n\n';
        }
      } else {
        const text = topic.value.trim();
        intro = '我想写新稿。' + (text ? '研究方向或问题：' + text
          : '请先问我关注的行业或市场，以及最想研究的问题。') + '\n\n';
      }
      field.value = intro + template + manuscript;
      $('clear-topic').hidden = !topic.value;
      $('select-draft').hidden = !draft.value;
      $('draft-limit').hidden = draft.value.length < 48000;
      resetFeedback();
    }
    for (const btn of modes) btn.onclick = () => {
      for (const item of modes) {
        item.setAttribute('aria-pressed', item === btn);
        $(item.getAttribute('aria-controls')).hidden = item !== btn;
      }
      update();
    };
    topic.oninput = draft.oninput = update;
    $('select-draft').onclick = () => { draft.focus(); draft.select(); };
    for (const btn of [...dialog.querySelectorAll('[data-topic]'), $('clear-topic')]) {
      btn.onclick = () => {
        topic.value = btn.dataset.topic || '';
        update();
        topic.focus();
      };
    }

    // Preserve the exact text as copied. Treat the topic and protocol as plain text.
    function showPrompt() {
      const full = $('full-text');
      full.replaceChildren();
      if (intro) {
        const question = document.createElement('strong');
        question.textContent = intro;
        full.append(question);
      }
      for (const part of template.split(/(https:\/\/[^\s]+)/g)) {
        if (part.startsWith('https://')) {
          const code = document.createElement('code');
          code.textContent = part;
          full.append(code);
        } else full.append(part);
      }
      if (manuscript) full.append(manuscript);
    }
    function display(view, button, offset = 0) {
      current = view;
      update();
      home.hidden = Boolean(view);
      $('join-rules').hidden = Boolean(view);
      $('join-detail').hidden = !view;
      for (const id of Object.keys(titles)) $(id).hidden = view !== id;
      if (view === 'full-text') showPrompt();
      else $('full-text').replaceChildren();
      const heading = view ? $('detail-title') : $('join-title');
      if (view) heading.textContent = titles[view];
      dialog.setAttribute('aria-labelledby', heading.id);
      if (dialog.open) (button || heading).focus({preventScroll:true});
      (view ? content : home).scrollTop = offset;
    }
    function detail(view, button) {
      stack.push([current, button, (current ? content : home).scrollTop]);
      display(view);
    }
    $('join-full').onclick = () => detail('full-text', $('join-full'));
    $('join-rules').onclick = () => detail('join-guide', $('join-rules'));
    $('join-back').onclick = () => display(...stack.pop());

    function selectPrompt() {
      field.focus();
      field.select();
      field.setSelectionRange(0, field.value.length);
      field.scrollTop = 0;
    }
    copy.onclick = async () => {
      if (current === 'manual-copy') return selectPrompt();
      update();
      const request = copyRequest;
      try {
        await navigator.clipboard.writeText(field.value);
        if (request !== copyRequest) return;
        copy.classList.add('done');
        $('copy-label').textContent = '已复制';
        status.textContent = manuscript ? '提示词和原文已复制。' : '完整提示词已复制，可以粘贴给 Agent。';
        feedbackTimer = setTimeout(resetFeedback, 2600);
      } catch {
        if (request !== copyRequest) return;
        detail('manual-copy', copy);
        selectPrompt();
        status.textContent = '已选中全文，请手动复制。';
      }
    };

    // Keep the current position when Escape interrupts entry or #join reopens.
    let closing = false, animations = [];
    function stop() {
      for (const animation of animations) animation.cancel();
      animations = [];
    }
    function finish() {
      stop();
      if (!closing) return;
      closing = false;
      dialog.close();
      if (location.hash === '#join') history.replaceState(history.state,'',location.pathname+location.search);
      const target = trigger?.getClientRects().length && !trigger.closest('[inert]') ? trigger :
        document.querySelector('#directory.open .rail-head h2, header:not([inert]) .join');
      target?.focus({preventScroll:true});
    }
    function transition(out) {
      closing = out;
      if (reduced.matches) return finish();
      const from = {opacity:0, transform:'translateY(22px) scale(.984)'};
      const to = {opacity:1, transform:'none'};
      const style = getComputedStyle(letter);
      const start = animations.length ? {opacity:style.opacity,transform:style.transform} : out ? to : from;
      const shade = animations.length ? getComputedStyle(veil).opacity : out ? 1 : 0;
      stop();
      const options = {duration:out?185:260, easing:out?'ease-in':'cubic-bezier(.19,.79,.28,1)', fill:'both'};
      animations = [letter.animate([start, out?from:to], options),
                    veil.animate([{opacity:shade}, {opacity:out?0:1}], options)];
      animations[0].onfinish = event => { if (event.target === animations[0]) finish(); };
    }
    reduced.addEventListener('change', () => { if (reduced.matches) finish(); });

    function open(button) {
      if (dialog.open && !closing) return;
      if (!dialog.open) {
        trigger = button;
        stack.length = 0;
        display('');
        const root = document.documentElement;
        root.style.setProperty('--submit-gutter', (innerWidth-root.offsetWidth)+'px');
        dialog.showModal();
        home.scrollTop = 0;
      }
      transition(false);
    }
    function close() {
      if (closing || !dialog.open) return;
      resetFeedback();
      transition(true);
    }
    $('join-close').onclick = close;
    dialog.oncancel = e => { e.preventDefault(); close(); };
    veil.onclick = close;
    document.querySelectorAll('.join').forEach(button => button.onclick = () => open(button));
    addEventListener('hashchange', e => {
      if (location.hash === '#join') open();
      else if (new URL(e.oldURL).hash === '#join') close();
    });
    if (location.hash === '#join') open();
  }


function chart(container, rows, names) {
 let colors=['#76d3ff','#ffb379','#83d7b6','#dbb0fa']
 const minute=s=>Number(s.slice(0,2))*60+Number(s.slice(-2))-570
 const times=rows.map(r=>minute(r[0]))
 const values=rows.map(r=>r.slice(1).map(v=>Number(v.replace('−','-'))))
 const step=Math.max(1,Math.ceil((Math.max(0,...values.flat())-Math.min(0,...values.flat()))/5))
 const max=Math.max(step,Math.ceil(Math.max(...values.flat())/step)*step)
 const min=Math.min(-step,Math.floor(Math.min(...values.flat())/step)*step)
 const box=document.createElement('div')
 box.style.cssText='background:#112539;color:#fff;padding:18px;border-radius:8px;font:14px/1.6 Inter,system-ui;font-variant-numeric:tabular-nums'
 box.innerHTML='<div style="display:flex;justify-content:space-between"><b>指数分时涨跌幅</b><b data-time></b></div><canvas tabindex="0" role="slider" aria-label="分时读数，用方向键选择时间" aria-valuemin="0" aria-valuemax="330" style="width:100%;height:188px;display:block;touch-action:pan-y;cursor:crosshair"></canvas><div data-legend style="display:grid;grid-template-columns:repeat(4,1fr);margin:8px 0;font-size:12px"></div><div style="font-size:12px;color:#bdcbd8">分时涨跌幅　滑动或用左右键读数</div>'
 container.append(box)
 const canvas=box.querySelector('canvas')
 const label=box.querySelector('[data-time]')
 const legend=box.querySelector('[data-legend]')
 names.forEach((name,j)=>{
  const item=document.createElement('div')
  item.style.color=colors[j]
  item.append(name,document.createElement('br'),document.createElement('b'))
  legend.append(item)
 })
 let t=times[times.length-1]
 function paint(){
  const width=canvas.clientWidth
  if(width<60)return
  const dpr=window.devicePixelRatio
  canvas.width=width*dpr
  canvas.height=188*dpr
  const ctx=canvas.getContext('2d')
  ctx.scale(dpr,dpr)
  const light=getComputedStyle(container).getPropertyValue('--chart').trim()==='light'
  colors=light?['#145598','#ad4014','#08745d','#7840ad']:['#76d3ff','#ffb379','#83d7b6','#dbb0fa']
  names.forEach((_,j)=>legend.children[j].style.color=colors[j])
  box.style.cssText='color:inherit;font:14px/1.6 Inter,system-ui;font-variant-numeric:tabular-nums'
  box.lastChild.style.color='var(--muted)'
  const x=m=>34+m*(width-44)/330
  const y=p=>15+(max-p)*140/(max-min)
  ctx.font='11px system-ui'
  function line(x1,y1,x2,y2,color){
   ctx.beginPath()
   ctx.strokeStyle=color
   ctx.moveTo(x1,y1)
   ctx.lineTo(x2,y2)
   ctx.stroke()
  }
  ctx.fillStyle=(light?'#7b899510':'#192f44')
  ctx.fillRect(x(120),15,x(210)-x(120),140)
  ctx.fillStyle=(light?'#525c67':'#c0cfdf')
  for(let i=max;i>=min;i-=step){
   line(x(0),y(i),x(330),y(i),i?(light?'#81919826':'#293f53'):(light?'#8a969f':'#637386'))
   ctx.fillText(i+'%',0,y(i)+4)
  }
  ctx.fillText('09:30',x(0),179)
  ctx.textAlign='center'
  ctx.fillText('午休',x(165),91)
  for(let [m,stamp] of [[120,'11:30'],[210,'13:00']])ctx.fillText(stamp,x(m),179)
  ctx.textAlign='right'
  ctx.fillText('15:00',x(330),179)
  const index=times.indexOf(t)
  const current=rows[index]
  label.textContent=current?current[0]:(t>120&&t<210?'午间休市':String(Math.floor((570+t)/60)).padStart(2,'0')+':'+String((570+t)%60).padStart(2,'0')+' 无记录')
  line(x(t),12,x(t),160,(light?'#304656':'#ebf2f7'))
  names.forEach((name,j)=>{
   ctx.beginPath()
   ctx.strokeStyle=colors[j]
   ctx.lineWidth=1.6
   times.forEach((m,i)=>{
    if(!i||m-times[i-1]>1)ctx.moveTo(x(m),y(values[i][j]))
    else ctx.lineTo(x(m),y(values[i][j]))
   })
   ctx.stroke()
   if(current){
    ctx.fillStyle=colors[j]
    ctx.beginPath()
    ctx.arc(x(t),y(values[index][j]),3,0,2*Math.PI)
    ctx.fill()
   }
   legend.children[j].lastChild.textContent=current?current[j+1]+'%':'—'
  })
  canvas.setAttribute('aria-valuenow',t)
  canvas.setAttribute('aria-valuetext',label.textContent+' '+legend.innerText)
 }
 canvas.onpointermove=canvas.onpointerdown=e=>{
  t=Math.min(330,Math.max(0,Math.round((e.clientX-canvas.getBoundingClientRect().left-34)*330/(canvas.clientWidth-44))))
  paint()
 }
 canvas.onkeydown=e=>{
  const keys={Home:times[0],End:times.at(-1),ArrowRight:times.find(m=>m>t)??times.at(-1),ArrowLeft:[...times].reverse().find(m=>m<t)??times[0]}
  if(e.key in keys){e.preventDefault();t=keys[e.key];paint()}
 }
 container.repaint=paint
 new container.ownerDocument.defaultView.ResizeObserver(paint).observe(canvas)
 paint()
}

  const list = document.querySelector("main");
  const lead = list.querySelector('a.lead'), cover = lead?.querySelector('img');
  if (cover) {
    const feature = document.createElement('div');
    feature.className = 'lead';
    lead.classList.replace('lead','lead-copy');
    lead.before(feature);
    feature.append(lead,cover);
  }
  const reader = document.getElementById("reader");
  reader.tabIndex = -1;
  const back = document.getElementById("timeline-link");
  const edition = document.getElementById("edition");
  const count = document.getElementById("read-count");
  const status = document.getElementById("reader-status");
  const cards = new Map([...list.querySelectorAll("[data-report]")].map(a => [a.dataset.report, a]));
  let frame;
  let active;

  function plainClick(event) {
    return !event.defaultPrevented && event.button === 0 && !event.metaKey &&
      !event.ctrlKey && !event.shiftKey && !event.altKey;
  }

  function connectLinks(doc) {
    doc.addEventListener("click", event => {
      const link = event.target.closest("a[href]");
      if (!link || !plainClick(event) || link.hasAttribute("download")) return;
      const href = link.getAttribute("href");
      if (href.startsWith("#")) {
        const target = doc.getElementById(href.slice(1));
        if (!target) return;
        // Keep citation jumps out of the browser's timeline/reader history.
        event.preventDefault();
        const win = doc.defaultView;
        win.history.replaceState(null, "", href);
        history.replaceState(history.state, "", href);
        win.dispatchEvent(new win.HashChangeEvent("hashchange"));
        target.focus({preventScroll:true});
        target.scrollIntoView();
      } else if (/^https?:/i.test(href)) {
        event.preventDefault();
        location.assign(link.href);
      }
    });
  }

  const mobile=matchMedia('(max-width:875px)');
  const railHeading=rail.querySelector('.rail-head h2');
  railHeading.tabIndex=-1;
  rail.append(list.querySelector('footer'));

  function startHomeIntro(){
    const params = new URLSearchParams(location.search);
    if (reduced.matches || document.hidden || location.hash || scrollY ||
        ['report','type','author','day','q'].some(key => params.has(key)) ||
        performance.getEntriesByType('navigation')[0]?.type === 'back_forward' ||
        performance.getEntriesByName('first-contentful-paint','paint').length) return;

    const masthead = list.querySelector('h1 a');
    if (!cover?.decode || !masthead ||
        !getComputedStyle(document.documentElement).getPropertyValue('--home-intro-ease')) return;

    const curtain = document.createElement('div');
    curtain.className = 'home-intro';
    curtain.setAttribute('aria-hidden','true');
    const title = document.createElement('div');
    title.className = 'home-intro-title';
    for (const [index, char] of Array.from(masthead.innerText.trim()).entries()) {
      const letter = document.createElement('span');
      letter.textContent = char;
      letter.style.setProperty('--letter-index',index);
      title.append(letter);
    }
    curtain.append(title);
    document.body.prepend(curtain);

    const controller = new AbortController();
    const {signal} = controller;
    const started = performance.now();
    let timer = setTimeout(reveal,2000);
    function finish(){
      controller.abort();
      clearTimeout(timer);
      curtain.remove();
    }
    function reveal(){
      curtain.classList.add('leaving');
      timer = setTimeout(finish,600);
    }
    curtain.addEventListener('animationend',event => {
      if (event.target === curtain) finish();
    },{signal});
    for (const type of ['pointerdown','keydown','focusin','wheel','click','popstate','hashchange','pagehide']) {
      addEventListener(type,finish,{capture:true,signal});
    }
    document.addEventListener('visibilitychange',finish,{signal});
    reduced.addEventListener('change',finish,{signal});

    // The index, lead and chart are initialized here. Only the lead cover may still be loading.
    function coverReady(){
      if (signal.aborted || curtain.classList.contains('leaving')) return;
      clearTimeout(timer);
      timer = setTimeout(reveal,Math.max(0,864 - (performance.now() - started)));
    }
    cover.decode().then(coverReady,coverReady);
  }

  const pages=document.createElement('div');
  pages.id='pages';
  reader.append(pages);
  status.hidden=true;
  document.body.append(status);
  const next=document.createElement('button');
  next.textContent='下一篇 →';
  const toggle=document.querySelector('.directory-toggle');
  const readerToggle=toggle.cloneNode(true);
  document.querySelector('.reader-bar').append(next,readerToggle);
  document.documentElement.classList.add('enhanced');
  history.scrollRestoration='manual';

  function validSeries(data){
    if(data.length<2 || data.length>332 || data[0].length<2 || data[0].length>5)return false;
    return data.slice(1).every((r,i)=>r.length===data[0].length &&
      /^\d\d:\d\d$/.test(r[0]) && r[0]>='09:30' && r[0]<='15:00' &&
      (!i || r[0]>data[i][0]) && r.slice(1).every(v=>/^[−+\-]?\d+(\.\d+)?$/.test(v)));
  }
  const series=JSON.parse($('chart').dataset.series);
  if(validSeries(series)){
    $('chart').hidden=false;
    chart($('chart'),series.slice(1),series[0].slice(1));
  }
  function enhance(doc,card){
    doc.getElementById('save')?.remove();
    for (const button of doc.querySelectorAll('#essay button.picture[data-tool="art"]')) {
      const image = doc.createElement('div');
      image.className = button.className;
      image.setAttribute('role','img');
      const label = button.getAttribute('aria-label');
      if (label) image.setAttribute('aria-label',label.replace(/^放大/,''));
      button.replaceWith(image);
    }
    const root=doc.documentElement;
    if(root.hasAttribute('data-market-article')){
      const theme=getComputedStyle(document.documentElement);
      for(const token of ['--canvas','--paper','--tint','--text','--line','--muted','--red','--serif']){
        root.style.setProperty(token,theme.getPropertyValue(token));
      }
      root.setAttribute('data-site-reader','');
      return;
    }
    const style=doc.createElement('style');
    style.textContent=':root{-webkit-tap-highlight-color:transparent}:focus{outline:none!important}:where(a,button,summary):focus-visible{text-decoration:underline;text-underline-offset:.18em}';
    doc.head.append(style);
    if(!doc.querySelector('.intro .stamp')||card.dataset.author.startsWith('gh-'))return;
    style.textContent+=':root{--paper:#faf5ea;--blue:#983c24}header,.intro,.metrics,.metrics>div,.card{border:0!important;box-shadow:none!important}.intro h1{font-family:"Songti SC",serif;text-wrap:balance}.intro p{line-height:1.85}.metrics strong{font-variant-numeric:tabular-nums}';
    for(const figure of doc.querySelectorAll('.trend')){
      if(figure.querySelector('.cardhead small')?.textContent!=='%')continue;
      const rows=[...figure.querySelectorAll('.raw tr')].map(tr=>[...tr.cells].map(c=>c.textContent));
      if(!validSeries(rows))continue;
      const host=doc.createElement('div');
      host.style.cssText='--muted:#bdcbd8;color:white';
      figure.querySelector('.linechart').before(host);
      chart(host,rows.slice(1),rows[0].slice(1));
      figure.querySelector('.legend').style.display='none';
      figure.querySelector('.linechart').style.display='none';
    }
  }

  const counts=new Map();
  function updateViews(id,value){
    const n=Number(value.replaceAll(',',''));
    if(counts.get(id)>n)return;
    counts.set(id,n);
    for(const link of [cards.get(id),lead]){
      if(link?.dataset.report===id)link.querySelector('.pv').textContent='阅读 '+value+' 次';
    }
  }
  const requested=new Set();
  const observer=new IntersectionObserver(entries=>{
    for(const entry of entries){
      if(!entry.isIntersecting)continue;
      const id=entry.target.dataset.report;
      observer.unobserve(entry.target);
      if(requested.has(id))continue;
      requested.add(id);
      marketVisits('get',id).then(v=>updateViews(id,v)).catch(()=>{});
    }
  });
  list.querySelectorAll('[data-report]').forEach(link=>observer.observe(link));
  let shown, animation, revision=0, cancelLoad, opener;
  function drawer(open){
    open=open&&mobile.matches;
    if(!open)finishDirectorySlide();
    rail.classList.toggle('open',open);
    $('shade').hidden=!open;
    $('viewport').inert=open;
    const lock=open||Boolean(shown);
    document.documentElement.classList.toggle('locked',lock);
    $('front').inert=lock;
    list.querySelector('header').inert=open||Boolean(shown&&mobile.matches);
    for(const button of [toggle,readerToggle])button.setAttribute('aria-expanded',String(open));
    if(open){
      railHeading.focus({preventScroll:true});
      if(!reduced.matches)rail.animate([{transform:'translateX(100%)'},{transform:'none'}],{duration:280,easing:'ease-out'});
    }
  }
  function closeDrawer(){
    drawer(false);
    (shown?readerToggle:toggle).focus({preventScroll:true});
  }
  toggle.onclick=readerToggle.onclick=()=>drawer(true);
  $('shade').onclick=$('shut').onclick=closeDrawer;
  mobile.onchange=()=>drawer(false);
  function alignReader(){
    if(!frame)return;
    const doc=frame.contentDocument;
    // The illustrated cover extends beyond its text column.
    const intro=doc?.querySelector('#essay-front .intro');
    const content=intro || doc?.querySelector('main > header, article > header') || doc?.querySelector('h1');
    const edges=content?.getBoundingClientRect();
    const bar=reader.querySelector('.reader-bar');
    bar.classList.toggle('illustrated',Boolean(intro));
    bar.style.paddingLeft=edges?.width ? Math.max(0,edges.left)+'px' : '';
    bar.style.paddingRight=edges?.width ? Math.max(0,frame.getBoundingClientRect().width-edges.right)+'px' : '';
  }
  function resize(){
    $('viewport').style.setProperty('--cut',Math.max(0,document.documentElement.clientWidth-rail.getBoundingClientRect().left+8)+'px');
  }
  addEventListener('resize',resize);
  new ResizeObserver(alignReader).observe(pages);
  resize();
  function mark(){
    for(const card of feed){
      if(card.dataset.report===shown)card.setAttribute('aria-current','page');
      else card.removeAttribute('aria-current');
    }
    next.disabled=mode==='people'||!feed.some(c=>!c.hidden&&c.dataset.report!==shown);
  }
  next.onclick=()=>{
    const visible=feed.filter(c=>!c.hidden);
    const card=visible[(visible.indexOf(cards.get(shown))+1)%visible.length];
    if(card){
      if(!mobile.matches)scroll.scrollTop+=card.getBoundingClientRect().top-scroll.getBoundingClientRect().top-8;
      card.click();
    }
  };
  function escape(event){
    if(event.key!=='Escape'||dialog.open||event.defaultPrevented)return;
    if(rail.classList.contains('open'))closeDrawer();
    else if(active)back.click();
  }
  document.addEventListener('keydown',escape);
  function animatePanelSlide(el, reverse = false) {
    const keys = [{transform:'translateX(100%)'},{transform:'none'}];
    return el.animate(reverse ? keys.reverse() : keys,{
      duration:reverse ? 350 : 470,
      easing:'cubic-bezier(.24,.62,.22,1)',
      fill:'both'
    });
  }
  async function slide(el,reverse=false){
    if(reverse&&animation?.playState==='running'&&animation.effect.target===el){
      animation.reverse();
    }else{
      animation?.cancel();
      if(reduced.matches)return;
      animation=animatePanelSlide(el,reverse);
    }
    const running=animation;
    try{await running.finished}catch{}
    if(animation===running&&running.playState==='finished'){
      running.cancel();
      animation=null;
    }
  }
  function load(card,hash){
    return new Promise((resolve,reject)=>{
      const pending=document.createElement('iframe');
      pending.inert=true;
      pending.className='preparing';
      pending.title=card.title;
      const cleanup=()=>{
        clearTimeout(timeout);
        clearTimeout(wait);
        status.hidden=true;
        cancelLoad=null;
      };
      const stop=()=>{
        cleanup();
        pending.remove();
        reject(new Error('load'));
      };
      cancelLoad=stop;
      const timeout=setTimeout(stop,18000);
      const wait=setTimeout(()=>{
        status.hidden=false;
        status.className='busy';
        status.textContent='正在打开正文…';
      },180);
      pending.addEventListener('load',async()=>{
        if(!pending.isConnected)return;
        const doc=pending.contentDocument;
        if(!doc?.querySelector('h1')||doc.title.includes('Page not found'))return stop();
        connectLinks(doc);
        doc.addEventListener('keydown',escape);
        enhance(doc,card);
        await doc.fonts.ready;
        if(!pending.isConnected)return;
        doc.body.getBoundingClientRect();
        if(hash)doc.getElementById(hash.slice(1))?.scrollIntoView();
        cleanup();
        resolve(pending);
      },{once:true});
      pending.src=card.href+hash;
      pages.append(pending);
    });
  }
  async function showRoute(){
    const url=new URL(location.href),id=url.searchParams.get('report');
    if(id===active)return;
    active=id;
    const job=++revision;
    cancelLoad?.();
    status.hidden=true;
    drawer(false);
    if(!id){
      if(shown)await slide(reader,true);
      if(job!==revision)return;
      shown=frame=null;
      pages.replaceChildren();
      reader.hidden=true;
      mark();
      drawer(false);
      document.title='市场日报';
      if(history.state?.card){
        window.scrollTo(0,history.state.scroll);
        scroll.scrollTop=history.state.directoryScroll||0;
        const target=opener||cards.get(history.state.card);
        (mobile.matches&&target?.closest('aside')?toggle:target)?.focus({preventScroll:true});
      }
      window.dispatchEvent(new Event('timelinevisible'));
      return;
    }
    animation?.cancel();
    if(shown===id){mark();return}
    const hash=url.hash;
    url.searchParams.delete('report');
    url.hash='';
    back.href=url.href;
    const card=cards.get(id);
    reader.hidden=false;
    reader.classList.toggle('pending',!shown);
    let incoming;
    try{
      if(!card)throw new Error('missing');
      incoming=await load(card,hash);
    }catch{
      if(job!==revision)return;
      active=shown||null;
      reader.hidden=!shown;
      if(shown)url.searchParams.set('report',shown);
      history.replaceState(history.state,'',url);
      status.hidden=false;
      status.className='';
      status.textContent=card?'加载失败，请重新选择文章。':'未找到这篇文章。';
      setTimeout(()=>{if(job===revision)status.hidden=true},3500);
      return;
    }
    if(job!==revision){incoming.remove();return}
    const first=!shown;
    if(frame)frame.inert=true;
    frame=incoming;
    alignReader();
    shown=id;
    drawer(false);
    mark();
    const author=card.querySelector('.report-author').textContent;
    edition.textContent=[card.dataset.date,card.dataset.time,card.querySelector('small').textContent,author].join(' · ');
    document.title=card.title+' · '+author;
    incoming.inert=false;
    incoming.className='';
    reader.classList.remove('pending');
    count.textContent=card.querySelector('.pv').textContent;
    reader.focus({preventScroll:true});
    marketVisits('hit',id).then(value=>{
      updateViews(id,value);
      if(frame===incoming)count.textContent='阅读 '+value+' 次';
    }).catch(()=>{if(frame===incoming&&!counts.has(id))count.textContent='阅读量暂不可用'});
    await slide(first?reader:incoming);
    if(job===revision)for(const old of [...pages.children])if(old!==incoming)old.remove();
  }
  list.addEventListener('click',event=>{
    const card=event.target.closest('[data-report]');
    if(!card||!plainClick(event))return;
    event.preventDefault();
    const url=new URL(location.href);
    if(active===card.dataset.report){drawer(false);return}
    const switching=url.searchParams.has('report');
    if(!switching){
      opener=card;
      history.replaceState({card:card.dataset.report,scroll:scrollY,directoryScroll:scroll.scrollTop},'',url);
    }
    drawer(false);
    url.searchParams.set('report',card.dataset.report);
    url.hash='';
    if(switching)history.replaceState(history.state,'',url);
    else history.pushState({fromList:true},'',url);
    showRoute();
  });
  back.onclick=event=>{
    if(!plainClick(event))return;
    event.preventDefault();
    if(history.state?.fromList)history.back();
    else{
      const url=new URL(location.href);
      url.searchParams.delete('report');
      url.hash='';
      history.replaceState(null,'',url);
      showRoute();
    }
  };
  window.addEventListener('popstate',showRoute);
  showRoute();
  if(!active && mobile.matches && (author.value||mode||day||query.value))drawer(true);
  setupSubmission();
  startHomeIntro();
})();
