(() => {
  const $ = id => document.getElementById(id);
  const tabs = [...$('tabs').children], author = $('author'), query = $('query');
  const people = [...$('people').children], feed = [...$('feed').children];
  let mode = '';
  people.forEach(p => author.add(new Option(p.querySelector('strong').textContent,p.dataset.id)));
  function filter(write) {
    const directory = mode === 'people', term = query.value.trim().toLowerCase();
    tabs.forEach(t => t.setAttribute('aria-pressed', t.value === mode));
    author.hidden = directory;
    query.placeholder = directory ? '搜索作者或简介' : '搜索标题、日期或作者';
    $('people').hidden = !directory;
    $('feed').hidden = directory;
    let count = 0;
    for (const item of directory ? people : feed) {
      const d = item.dataset;
      item.hidden = directory ? d.id === '_unsigned' : Boolean((mode && mode !== d.kind) || (author.value && author.value !== d.author));
      if (![item.textContent,item.title,d.date,d.id || d.author].join(' ').toLowerCase().includes(term)) item.hidden = true;
      if (!item.hidden) count++;
    }
    $('empty').hidden = !!count;
    $('empty').querySelector('p').textContent = mode==='article' && !term && !author.value ? '还没有研究文章，欢迎投稿。' : '没有匹配的结果。';
    $('total').textContent = '共 '+count+(directory ? ' 位作者' : ' 篇');
    if (write) {
      const url = new URL(location.href);
      for (const [k,v] of Object.entries({type:mode,q:query.value,author:author.value}))
        v ? url.searchParams.set(k,v) : url.searchParams.delete(k);
      history.replaceState(history.state,'',url);
    }
  }
  function restore() {
    const p = new URLSearchParams(location.search);
    mode = tabs.find(t => t.value === p.get('type'))?.value || '';
    author.value = p.get('author') || '';
    if (author.selectedIndex < 0) author.value = '';
    query.value = p.get('q') || '';
    filter(false);
  }
  tabs.forEach(t => t.onclick = () => {
    if ([mode,t.value].includes('people')) author.value = query.value = '';
    mode = t.value; filter(true);
  });
  author.onchange = query.oninput = () => filter(true);
  $('reset').onclick = () => { mode = author.value = query.value = ''; filter(true); };
  addEventListener('popstate',restore);
  restore();
  if (author.value && !new URLSearchParams(location.search).has('report')) $('tools').scrollIntoView();
  const dialog = $('submit'), field = $('prompt'), template = field.value;
  function update() {
    field.value = template.replace('市场日报或研究文章',$('task').value);
    $('result').textContent = '';
  }
  $('task').onchange = update;
  function open() {
    $('task').selectedIndex = mode === 'article' ? 1 : 0;
    update(); dialog.showModal();
  }
  document.querySelectorAll('.join').forEach(b => b.onclick = open);
  if (location.hash === '#join') open();
  dialog.onclose = () => { if(location.hash === '#join') history.replaceState(history.state,'',location.pathname+location.search); };
  $('copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText(field.value);
      $('result').textContent = '已复制，可以粘贴给 Agent。';
    } catch {
      field.focus(); field.select(); $('result').textContent = '提示词已选中，请手动复制。';
    }
  };
})();
