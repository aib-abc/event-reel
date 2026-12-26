(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const site = $('site'), dialog = document.querySelector('dialog'), content = $('dialog-content');
  const network = ['http:', 'https:'].includes(location.protocol);
  const platforms = {x:'X', bilibili:'B 站'};
  const kinds = {page:'页面截图', archive:'页面存档', user:'用户提供'};
  const domains = {x:['x.com','twitter.com'],bilibili:['bilibili.com','hdslb.com']};
  const videos = {story:'事件梳理', guide:'功能演示'};
  const stamp = iso => new Date(Date.parse(iso) + 8*3600000).toISOString().slice(0,16).replace('T',' ').replaceAll('-','.');
  const required = value => { if (!value) throw new Error('专题数据或截图未通过检查'); };
  const hasText = value => typeof value === 'string' && value.trim().length > 0;
  const date = value => hasText(value) && Number.isFinite(Date.parse(value)) && /(Z|[+-]\d\d:\d\d)$/i.test(value);
  const https = address => {
    required(hasText(address));
    const url = new URL(address);
    required(url.protocol === 'https:' && !url.username && !url.password && !url.port);
    return url;
  };

  // Only immutable local screenshots go into the page. Validate before swapping snapshots.
  function validate(data) {
    required(data && hasText(data.title) && hasText(data.summary) && date(data.checkedAt));
    required(Array.isArray(data.platforms) && data.platforms.length && data.platforms.every(k=>Object.hasOwn(platforms,k)));
    required(Array.isArray(data.timeline) && data.timeline.length);
    if (data.shareUrl) https(data.shareUrl);
    const ids = new Set(), seen = new Set(), files = new Set();
    for (const row of data.timeline) {
      required(hasText(row.id) && !ids.has(row.id) && date(row.at) && hasText(row.title) && hasText(row.summary));
      ids.add(row.id);
      required(['published','edited','checked'].includes(row.timeKind) && Array.isArray(row.shots) && row.shots.length);
      for (const shot of row.shots) {
        required(shot.reviewed === true && data.platforms.includes(shot.platform) && hasText(shot.caption));
        required(Object.hasOwn(kinds,shot.kind) && date(shot.capturedAt));
        required(/^evidence\/[-a-z0-9_.]+\.(jpg|jpeg|png|webp)$/i.test(shot.file));
        required(!files.has(shot.file));
        files.add(shot.file);
        const {hostname:domain,pathname}=https(shot.url);
        required(pathname.length>1);
        if (shot.platform==='x') required(/\/status(?:es)?\/\d+(?:\/|$)/.test(pathname));
        required(domains[shot.platform].some(d=>domain===d || domain.endsWith('.'+d)));
        seen.add(shot.platform);
      }
    }
    required(seen.size===data.platforms.length);
    for (const item of data.questions || []) required(hasText(item.q) && hasText(item.a) && ids.has(item.id));
    for (const [key,file] of Object.entries(data.videos || {})) required(Object.hasOwn(videos,key) && file===key+'.mp4');
  }

  function el(tag, style='', ...children) {
    const node = document.createElement(tag);
    if (style) node.className=style;
    node.append(...children.filter(v=>v!=null));
    return node;
  }
  function icon(key) {
    const ns='http://www.w3.org/2000/svg';
    const svg=document.createElementNS(ns,'svg'), use=document.createElementNS(ns,'use');
    svg.setAttribute('viewBox',key==='mark'?'0 0 35 30':'0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    use.setAttribute('href','#i-'+key);
    svg.append(use);
    return svg;
  }
  function button(cls, action, ...nodes) {
    const b=el('button',cls,...nodes);
    b.type='button';
    b.addEventListener('click',action);
    return b;
  }
  function link(url,...nodes) {
    const a=el('a','',...nodes);
    a.href=url;
    if (url.startsWith('https:')) {a.target='_blank'; a.rel='noopener noreferrer';}
    return a;
  }
  function download(path,name) {
    const a=link(path,icon('down'),name);
    a.download='';
    return a;
  }
  function brand() {
    const logo=link('#top',icon('mark'),'逐帧');
    logo.className='logo';
    return logo;
  }
  function label(platform) {
    return el('b',platform==='x'?'xx':'bb',platforms[platform]);
  }
  function caption(shot) {
    return shot.caption.replace(/^(?:B\s*站|X)\s*[·|｜]\s*/i,'').trim() || shot.caption;
  }
  function createImage(src, alt) {
    const img = new Image();
    img.alt=alt;
    img.src=src;
    return img;
  }
  let current=null, busy=false, selected='', oldest=false, navigate=null;
  const versioned=(file,data)=>network?file+'?v='+Date.parse(data.checkedAt):file;
  async function preflight(data) {
    const index=new Map();
    for (const row of data.timeline) for (const pic of row.shots) {
      const src=versioned(pic.file,data);
      if (!index.has(src)) index.set(src,createImage(src,pic.caption));
    }
    let timeout;
    try {
      await Promise.race([
        Promise.all([...index.values()].map(img=>img.decode().then(()=>required(img.naturalWidth && img.naturalHeight)))),
        new Promise((_,fail)=>{timeout=setTimeout(fail,45000);})
      ]);
    } finally {clearTimeout(timeout);}
    return index;
  }

  $('close').onclick=()=>dialog.close();
  dialog.onclick=e=>{if(e.target===dialog) dialog.close();};
  dialog.onclose=()=>{content.querySelector('video')?.pause(); content.replaceChildren(); navigate=null; document.body.style.overflow='';};
  dialog.onkeydown=e=>{
    if (navigate && (e.key==='ArrowLeft'||e.key==='ArrowRight')) {
      e.preventDefault(); navigate(e.key==='ArrowLeft'?-1:1);
    }
  };
  function show(cls,title,...parts) {
    dialog.className=cls;
    $('dialog-title').textContent=title;
    content.querySelector('video')?.pause();
    content.replaceChildren(...parts);
    if (!dialog.open) dialog.showModal();
    document.body.style.overflow='hidden';
    dialog.scrollTop=0;
  }
  function gallery(data,shots,start) {
    let position=shots.indexOf(start);
    const backwards=button('',()=>navigate(-1),icon('back')), forwards=button('',()=>navigate(1),icon('next'));
    backwards.setAttribute('aria-label','上一张');
    forwards.setAttribute('aria-label','下一张');
    navigate=step=>{
      position=(position+step+shots.length)%shots.length;
      const shot=shots[position], file=versioned(shot.file,data);
      const zoom=button('',()=>{
        const on=zoom.classList.toggle('zoomed');
        zoom.setAttribute('aria-label',on?'缩小':'放大');
      },createImage(file,shot.caption));
      zoom.setAttribute('aria-label','放大');
      const controls=el('div','albumNav',backwards,el('span','',(position+1)+' / '+shots.length),forwards);
      const foot=el('div','photoFoot',shots.length>1?controls:null,download(file,'保存截图'),link(shot.url,'原始链接',icon('arrow')));
      show('lightbox',platforms[shot.platform]+' · '+caption(shot),el('div','scan',zoom),
           el('p','capture',(shot.postedAt?stamp(shot.postedAt)+' 发布 · ':'')+kinds[shot.kind]+' · '+stamp(shot.capturedAt)+(shot.kind==='archive'?' 留存':' 采集')), foot);
      if (step) (step>0?forwards:backwards).focus({preventScroll:true});
    };
    navigate(0);
  }
  function playback(data,key) {
    const video=el('video'), file=versioned(data.videos[key],data);
    video.controls=true;
    video.playsInline=true;
    video.autoplay=true;
    video.src=file;
    video.setAttribute('aria-label',videos[key]);
    const bar=el('div','vidbar',download(file,'下载视频'));
    video.onerror=()=>video.replaceWith(el('p','sharebox','暂时无法播放，请下载视频查看。'));
    const other=key==='guide'?'story':'guide';
    if (data.videos[other]) bar.append(button('',()=>playback(data,other),'观看'+videos[other]));
    show('wide',data.title+' · '+videos[key],video,bar);
  }
  function share(url) {
    const input=el('input'), action=button('primary',async()=>{
      try {await navigator.clipboard.writeText(url); action.textContent='已复制';}
      catch {input.focus();input.select();action.textContent='请手动复制选中的链接';}
    },'复制链接');
    input.readOnly=true;
    input.value=url;
    input.setAttribute('aria-label','专题链接');
    input.onfocus=()=>input.select();
    show('','分享专题',el('div','sharebox',el('p','','用同一个链接查看后续进展。'),input,action));
  }


  function build(data,index) {
    const publication=document.createDocumentFragment();
    const chronology=[...data.timeline].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at));
    const shots=chronology.flatMap(row=>row.shots);
    const questions=data.questions || [];
    const shareUrl=data.shareUrl || (network?location.origin+location.pathname:'');
    const nav=el('nav','',link('#timeline','事件时间线'),questions.length?link('#questions','焦点问题'):null,link('#monitor','来源与更新'));
    const bar=el('div','wrap bar',brand(),nav);
    if (shareUrl) bar.append(button('share',()=>share(shareUrl),icon('share'),'分享专题'));
    publication.append(el('header','',bar));

    function picture(shot) {
      const origin=index.get(versioned(shot.file,data));
      const img=origin.cloneNode(false);
      img.width=origin.naturalWidth;
      img.height=origin.naturalHeight;
      return img;
    }
    const head=el('h1','',data.title);
    if (data.subtitle) head.append(el('em','',data.subtitle));
    const kicker=el('div','kicker',el('span','led on'),'事件追踪',el('i'),data.platforms.map(k=>platforms[k]).join(' × '));
    const actions=el('div','ctas');
    for (const key of ['story','guide']) if (data.videos?.[key]) {
      actions.append(button(actions.childElementCount?'secondary':'primary',()=>playback(data,key),
          icon(key==='story'?'play':'film'),key==='story'?'播放梳理':'功能演示'));
    }
    if (!actions.childElementCount) actions.append(button('primary',()=>gallery(data,shots,shots[0]),icon('zoom'),'浏览原帖截图'));
    const intro=el('div','intro',kicker,head,el('p','',data.summary),actions);
    const front=el('div','front');
    front.setAttribute('aria-label','原帖截图');
    const focus=chronology.filter(r=>r.feature).flatMap(r=>r.shots);
    const featured=data.platforms.map(k=>focus.find(p=>p.platform===k)||shots.find(p=>p.platform===k));
    if (featured.length===1 && shots.length>1) {
      const other=chronology.find(r=>!r.shots.includes(featured[0]));
      featured.push(other?.shots[0] || shots.find(p=>p!==featured[0]));
    }
    featured.sort((a,b)=>shots.indexOf(b)-shots.indexOf(a)).forEach((pic,i)=>{
      const name=el('span','clip-name',caption(pic));
      const tag=el('span','',label(pic.platform),name,el('small','',pic.postedAt?stamp(pic.postedAt).slice(5):pic.kind==='archive'?'存档 '+stamp(pic.capturedAt).slice(5,10):'采集 '+stamp(pic.capturedAt).slice(5,10)),icon('zoom'));
      const open=button(i?'clip two':'clip one',()=>gallery(data,shots,pic),tag,picture(pic));
      open.setAttribute('aria-label','查看截图 '+pic.caption);
      front.append(open);
    });
    const main=el('main','',el('section','mast',el('div','wrap grid',intro,front)));
    const timeline=el('section'), entries=el('div','entries'), filters=el('div','switch');
    timeline.id='timeline';
    const count=el('span');
    count.setAttribute('role','status');
    const sort=button('sort',()=>{oldest=!oldest;paint();});
    const galleryLinks=el('div','gallerylinks');
    const filterOptions=data.platforms.length>1?['',...data.platforms]:[];
    if (!data.platforms.includes(selected)) selected='';
    for (const p of filterOptions) {
      filters.append(button('',()=>{selected=p;paint();},platforms[p]||'全部'));
    }
    if (!filterOptions.length) filters.append(label(data.platforms[0]));
    timeline.append(el('div','titleline',el('h2','','事件时间线'),sort),el('div','filter',filters,count),galleryLinks,entries);
    function focusItem(id) {
      if (!document.getElementById('entry-'+id)) {selected='';paint();}
      const item=document.getElementById('entry-'+id);
      if (item) {item.focus({preventScroll:true});item.scrollIntoView({block:'start'});}
    }
    function paint() {
      sort.replaceChildren(icon('sort'),oldest?'最早在前':'最新在前');
      [...filters.querySelectorAll('button')].forEach((btn,i)=>btn.setAttribute('aria-pressed',String(selected===filterOptions[i])));
      const matches=p=>!selected||p.platform===selected;
      const rows=chronology.filter(row=>row.shots.some(matches));
      if (oldest) rows.reverse();
      const visible=rows.flatMap(row=>row.shots.filter(matches));
      count.textContent='共 '+rows.length+' 条 · 北京时间';
      galleryLinks.replaceChildren(button('',()=>gallery(data,visible,visible[0]),icon('zoom'),'浏览 '+visible.length+' 张截图'),
          download(versioned('screenshots.zip',data),'下载截图包'));
      const items=rows.map(row=>{
        const subset=row.shots.filter(matches);
        const meta=el('div','labels',...[...new Set(subset.map(p=>p.platform))].map(label),
                      el('span','',row.timeKind==='checked'?'页面核对时间':row.timeKind==='edited'?'原文编辑时间':'原文发布时间'));
        const prints=el('div','prints'),refs=el('div','refs'),sources=new Set();
        for(const pic of subset) {
          const title=platforms[pic.platform]+' · '+caption(pic);
          const tag=el('span',pic.platform==='x'?'lineX':'lineB',title,icon('zoom'));
          const print=button('print',()=>gallery(data,visible,pic),tag,picture(pic));
          print.setAttribute('aria-label','放大截图 '+title);
          prints.append(print);
          if (!sources.has(pic.url)) refs.append(link(pic.url,title,icon('arrow')));
          sources.add(pic.url);
        }
        const body=el('div','body',meta,el('h3','',row.title),el('div','note',el('p','',row.summary)),prints,refs);
        const when=stamp(row.at);
        const time=el('time','',when.slice(5,10),el('small','',' '+when.slice(-5)));
        time.dateTime=row.at;
        if (when.slice(0,4)!==stamp(data.checkedAt).slice(0,4)) time.prepend(el('small','',when.slice(0,4)+' '));
        const article=el('article','',time,el('div','node',el('i')),body);
        article.id='entry-'+row.id;
        article.tabIndex=-1;
        return article;
      });
      entries.replaceChildren(...items);
    }
    paint();
    const status=el('p','','资料核对至 '+stamp(data.checkedAt));
    const note=el('p','',network?'页面可见时，每分钟检查一次专题版本。':'本地存档 · 仅显示打包时的内容。');
    const live=el('p','check');
    live.id='check-result';
    live.setAttribute('role','status');
    const next=button('reload',()=>check(),icon('resync'),'刷新');
    next.id='check-now';
    const panel=el('section','panel monitor',el('div','',el('h3','',el('span','led '+(network?'on':'wait')),'来源与更新'),network?next:null),
                        status,note,live);
    panel.id='monitor';
    const aside=el('aside','',panel);
    if (questions.length) {
      const faq=el('section','panel q',el('h2','','焦点问题'),el('p','asof','根据已核对的原帖整理'));
      faq.id='questions';
      questions.forEach((question,index)=>{
        const details=el('details','',el('summary','',question.q,icon('plus')),el('p','',question.a),
             button('go',()=>focusItem(question.id),'查看对应截图',icon('arrow')));
        details.open=index===0;
        faq.append(details);
      });
      aside.append(faq);
    }
    const directory=el('section','panel directory',el('h2','','时间线索引'));
    for(const row of chronology) directory.append(button('',()=>focusItem(row.id),el('small','',stamp(row.at).slice(5,10)),row.title));
    aside.append(directory);
    main.append(el('div','wrap content',timeline,aside));
    publication.append(main,el('footer','',el('div','wrap',brand(),el('p','','截图反映采集时的页面状态 · 时间均为北京时间'),link('#top','回到顶部'))));
    return publication;
  }

  async function apply(data) {
    validate(data);
    if (current) {
      required(data.platforms.length===current.platforms.length && data.platforms.every(p=>current.platforms.includes(p)));
      if (Date.parse(data.checkedAt)<=Date.parse(current.checkedAt)) return false;
    }
    const index=await preflight(data);
    for(const row of data.timeline) for(const shot of row.shots) {
      const photo=index.get(versioned(shot.file,data));
      if (shot.width && shot.height) required(photo.naturalWidth===shot.width && photo.naturalHeight===shot.height);
    }
    const next=build(data,index);
    site.replaceChildren(next);
    current=data;
    document.title=data.title+' · 逐帧';
    return true;
  }

  async function check() {
    if (document.hidden || !network || busy) return;
    busy=true;
    const control=$('check-now');
    if (control) control.disabled=true;
    const abort=new AbortController(), timeout=setTimeout(()=>abort.abort(),15000);
    try {
      const response=await fetch('./data.json',{cache:'no-store',redirect:'error',signal:abort.signal});
      required(response.ok);
      const changed=await apply(await response.json());
      $('check-result').textContent=(changed?'已更新专题 · ':'已检查专题 · ')+stamp(new Date().toISOString()).slice(-5);
    } catch {
      if ($('check-result')) $('check-result').textContent='本次检查未完成，已保留最近核实的版本。';
    } finally {
      busy=false;
      clearTimeout(timeout);
      if (control) control.disabled=false;
    }
  }
  (async()=>{
    try {
      await apply(window.EVENT_DATA);
      if (location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
    } catch {
      if (!current) site.replaceChildren(el('p','failure','专题数据或截图未能完整加载。请刷新页面或重新获取完整专题。'));
    } finally {site.setAttribute('aria-busy','false');}
    if (network) {
      check();
      document.addEventListener('visibilitychange',check);
      setInterval(check,60000);
    }
  })();
})();
