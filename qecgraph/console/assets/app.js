'use strict';
const root=document.documentElement;
function preference(name,value){
  try{
    if(value===undefined)return localStorage.getItem('qec-'+name);
    localStorage.setItem('qec-'+name,value);
  }catch{/* The console also works with browser storage disabled. */}
}
root.dataset.theme=preference('theme')==='light'?'light':'dark';
root.classList.toggle('compact',preference('rail')==='hidden');

document.addEventListener('DOMContentLoaded',()=>{
const $ = id => document.getElementById(id);
const icons = {
  rail:'M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM9 3v18',
  sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  moon:'M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z',
  info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 16v-4m0-4v.2',
  database:'M4 6c0-5 16-5 16 0S4 11 4 6v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0',
  folder:'M3 7V5q0-1 1-1h6l2 3h8q1 0 1 1v10q0 2-2 2H5q-2 0-2-2ZM3 10h18',
  cpu:'M6 6h12v12H6zM10 10h4v4h-4zM10 3v3m4-3v3m-4 12v3m4-3v3M3 10h3m-3 4h3m12-4h3m-3 4h3',
  grid:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  list:'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
  home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  search:'M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0Zm-2 5 6 6',
  refresh:'M4 11a8 8 0 0 1 13.8-4.5L21 10m0-6v6h-6m5 3a8 8 0 0 1-13.8 4.5L3 14m6 0H3v6',
  download:'M12 3v12m-5-5 5 5 5-5M4 14v5c0 1 1 2 2 2h12c1 0 2-1 2-2v-5',
  history:'M3 10a9 9 0 1 1 1 7M3 4v6h6M12 7v5l3 2',
  samples:'M3 7h18v14H3zM2 3h20v4H2zM9 11h6',
  papers:'M5 3h10l4 4v14H5zM14 3v6h5M8 13h8m-8 4h6',
  source:'m8 7-5 5 5 5m8-10 5 5-5 5M14 4l-4 16',
  data:'m12 3 10 5-10 5L2 8l10-5ZM2 12l10 5 10-5M2 16l10 5 10-5',
  lemma:'M4 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0M10 19a2 2 0 1 0 4 0 2 2 0 1 0-4 0M8 5h8M7 7l4 10M17 7l-4 10',
  algebra:'M3 6h3m4 0h11M3 12h10m4 0h4M3 18h6m4 0h8M6 4h4v4H6zM13 10h4v4h-4zM9 16h4v4H9z',
  thoughts:'M9 17h6M10 21h4M8 14c0-2-3-2-3-6a7 7 0 0 1 14 0c0 4-3 4-3 6',
  arrow:'M6 18 18 6M6 6h12v12',right:'m9 6 6 6-6 6', close:'M6 6l12 12M18 6 6 18',check:'m5 12 4 4L20 5',
  play:'M6 4v16l14-8Z',pause:'M8 5v14M16 5v14', calendar:'M4 5h16v15H4zM8 3v4m8-4v4M4 10h16'
};
const icon = key => '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[key]+'"/></svg>';
const pages={home:['home','总览'],search:['search','图谱检索'],arxiv:['download','arXiv 采集'],jobs:['history','任务记录'],samples:['samples','独立测试集']};
const graphs={papers:'论文',source:'SourceGraph',lemma:'LemmaGraph',data:'DataGraph',algebra:'AlgebraGraph',thoughts:'ThoughtsGraph'};
const descriptions={papers:'论文、摘要与作者',source:'原文节点与引用',lemma:'定理、引理、推论与猜想',data:'码实例、噪声模型与硬件',algebra:'码距、译码与电路优化',thoughts:'研究动机、思路与开放问题'};
const labels={qec:'量子纠错 · QEC','quant-ph':'量子物理 · quant-ph',all:'全站 · 所有学科',samples:'独立测试集'};
const states={queued:'排队中',running:'进行中',pausing:'正在暂停',paused:'已暂停',partial:'部分完成',complete:'已完成',failed:'失败',cancelled:'已取消',waiting:'等待处理',skipped:'已入库，跳过',imported:'已入库'};
const phases={starting:'正在启动',search:'检索元数据',download:'下载源包',publish:'归档并发布',reparse:'重新解析归档原件',ai:'运行 AI 提取'};
const reasons={
  archive_invalid:['归档包结构异常','检查原件的归档结构。修复工作区材料后继续任务以刷新结果。'],
  package_limit:['源包超出处理限制','查看原始诊断中的字节数、成员数或目录深度限制。'],
  no_tex_entry:['归档中没有可读的 TeX 入口','先查看归档内容。取得该版本的可读 TeX 源包后，再导入源码。'],
  encoding:['TeX 源码编码不受支持','确认原始编码。若工作区支持该编码，按归档 SHA-256 在 encodings 中声明，再继续任务。'],
  entrypoint:['需要指定 TeX 入口','检查可选 TeX 入口，在工作区明确选择后重新处理。'],
  withdrawn:['该版本已撤回','arXiv 已确认撤回，无法获取此版本的原包。任务保留书目信息，未自动改用其他版本。'],
  source_unavailable:['源包不可用或无可读 TeX','检查 arXiv 的该版本是否提供可用源码。原件预览可辅助核对。'],
  source_conflict:['来源版本冲突','核对版本身份和归档哈希，再决定采用哪份来源。'],
  integrity:['源包校验失败','核对来源版本和 SHA-256，确认字节完整后重试。'],
  postscript:['仅有 PostScript 排版文件','可预览提取的文字。生成结构图谱还需要该版本的 TeX 源码。'],
  pdf_only:['仅有 PDF 文件','原件已保留。生成结构图谱需要对应的 TeX 源码。'],
  parse_failed:['正文解析失败','在论文明细中核对报错位置和原文。获得修订版后可作为新版本导入。'],
  rate_limited:['arXiv 请求受限','等待 arXiv 限制解除后继续。'],
  network:['arXiv 连接异常','检查连接后继续，任务会尝试从断点恢复。'],
  search_incomplete:['arXiv 分页不完整','继续任务可重试当前窗口。反复失败时可改用更短的日期范围。'],
  search_failed:['元数据检索失败','按下方诊断处理，再继续当前时间窗口。'],
  download_failed:['下载源包失败','核对论文版本和下载错误，再决定是否重试。'],
  publish_failed:['归档或发布失败','核对任务涉及的论文和发布诊断，再继续。'],
  partial:['部分论文需要处理','按问题查看论文及原始诊断，处理后继续。'],
  batch_limit:['达到本批处理上限','可以设置下一批上限并继续。'],
  interrupted:['服务中断，进度已保留','继续任务可从已保存的断点恢复。'],
  paused:['任务已暂停','准备好后继续，或在保留已发布成果的情况下取消。'],
  ai:['AI 提取未完成','请从主库打开这篇论文，重新发起尚未完成的提取。'],
  unclassified:['其他处理问题','查看原始诊断，确认原因后再重试。']
};
const dataKinds={code:'纠错码实例',noise_model:'噪声模型',hardware:'硬件'};
const algebraKinds={distance:'码距算法',decoder:'译码算法',circuit_optimization:'电路优化算法'};
const lemmaKinds={theorem:'定理',lemma:'引理',corollary:'推论',conjecture:'猜想'};
const filtersByGraph={data:dataKinds,algebra:algebraKinds,lemma:lemmaKinds};
const kinds={...dataKinds,...algebraKinds,...lemmaKinds,proof:'证明',proposition:'命题',definition:'定义',equation:'方程'};
const $main=$('main'),dlg=$('dialog'), token=document.querySelector('[name=qec-token]').content;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=n=>n==null?'—':Number(n).toLocaleString('en-US');
const dt=s=>s?s.slice(0,16).replace('T',' '):'未更新';
const active=j=>['running','queued','pausing'].includes(j.state);
const stateTag=s=>'<span class="tag '+esc(s)+'">'+esc(states[s]||s)+'</span>';
const btn=(label,action,id='',cls='',ic='')=>'<button type="button" class="'+cls+'" data-action="'+action+'" data-id="'+esc(id)+'"'+
  (['dataset','view','tab'].includes(action)&&cls!=='link'?' aria-pressed="'+(cls==='active')+'"':'')+'>'+(ic?icon(ic):'')+esc(label)+'</button>';
const option=(v,t,sel)=>'<option value="'+esc(v)+'"'+(String(sel)===String(v)?' selected':'')+'>'+esc(t)+'</option>';
const loading='<div class="loading" role="status">正在读取数据…</div>';
let page, statusData, summary, samples=[], dataset, scope='qec', cap=10, graph='papers', query='', kind='', offset=0, view='evidence';
let loadID=0, searchID=0, modalID=0, modalJob, paperAI, itemQuery='', itemState='', itemPage=0, timer, busy=false;
const selected=new Set();
const mobile=matchMedia('(max-width: 800px)');
let layout=preference('layout')==='list'?'list':'grid';
const err=e=>'<p class="error" role="alert">'+esc(e.message)+'</p>';
const stamp=()=>statusData.releases[dataset]||'';
const dateNow=()=>statusData.now.slice(0,10);
const thisYear=()=>Number(dateNow().slice(0,4));
const reason=k=>Object.hasOwn(reasons,k)?reasons[k]:reasons.unclassified;
const releaseBadge=()=>summary?.release?' · 发布 '+esc(summary.release.slice(0,10)):'';
const filterTag=(g)=>g==='all'?'全部图谱':graphs[g];
const fields=()=>({dataset,release:summary?.release||''});
const graphName=g=>g==='papers'?'论文库':graphs[g];
const renderedLinks=new Map();
function updateLinks(id,html){
  const el=$(id);
  if(renderedLinks.get(id)===html)return;
  const href=el.contains(document.activeElement)?document.activeElement.getAttribute('href'):null;
  el.innerHTML=html;
  renderedLinks.set(id,html);
  if(href)Array.from(el.children).find(a=>a.getAttribute('href')===href)?.focus({preventScroll:true});
}
function navigation(){
  const count=n=>n==null?'':'<span class="navcount">'+fmt(n)+'</span>';
  const running=statusData.jobs.filter(active).length;
  const nav=(key,n)=>'<a href="#'+(key==='search'?'search/all':key)+'" '+
    (key===page&&(page!=='search'||graph==='all')?'aria-current="page"':'')+'>'+
    icon(pages[key][0])+pages[key][1]+count(n)+'</a>';
  updateLinks('nav',nav('home')+nav('search')+nav('arxiv')+nav('jobs',running||null)+nav('samples',samples.length));
  updateLinks('shortcuts','<h2>快速访问</h2>'+Object.keys(graphs).map(key=>
    '<a href="#search/'+key+'" data-key="'+key+'" '+(page==='search'&&graph===key?'aria-current="page"':'')+'>'+
    icon(key)+graphName(key)+count(summary?.counts[key])+'</a>').join(''));
  $('crumb').textContent=pages[page][1]; $('workname').textContent=statusData.workspace;
  $('context').textContent=['home','search'].includes(page)&&summary?
    (dataset==='reference'?'独立测试快照 · 只读':'主库')+'　·　'+fmt(summary.papers)+' 篇论文'+releaseBadge():'';
  $('today').textContent=new Intl.DateTimeFormat('zh-CN',{month:'long',day:'numeric',weekday:'long'}).format(new Date()).replace('星期',' 星期');
  $('jobsBtn').hidden=!running;
  $('jobsBtn').title=running+' 个进行中的任务';
  document.title=pages[page][1]+' · QEC Graph';
}
function applyTheme(name){
  root.dataset.theme=name;
  const dark=name==='dark';
  document.querySelector('[name=theme-color]').content=dark?'#111214':'#ffffff';
  $('themeBtn').title=dark?'切换至浅色模式':'切换至深色模式';
  $('themeBtn').setAttribute('aria-label',$('themeBtn').title);
}
function setRail(show,focus=false){
  const drawer=mobile.matches&&show;
  root.classList.toggle('drawer',drawer);
  if(!mobile.matches)root.classList.toggle('compact',!show);
  $('railBtn').setAttribute('aria-expanded',String(show));
  $('scrim').hidden=!drawer;
  $('side').inert=!show;
  $('shell').inert=drawer;
  document.querySelector('.skip').inert=drawer;
  if(focus)(drawer?$('closeSide'):$('railBtn')).focus({preventScroll:true});
}
function syncRail(){setRail(!mobile.matches&&!root.classList.contains('compact'))}
function focusSearch(){
  if($('side').inert)setRail(true);
  $('globalInput').focus();
}
function workspaceInfo(){
  const fact=(name,value)=>'<div class="fact"><span>'+name+'</span><span>'+esc(value||'—')+'</span></div>';
  modal('工作区信息',fact('主库路径',statusData.workspace_path)+fact('主库发布',statusData.releases.main)+
    fact('独立测试快照',statusData.releases.reference)+fact('单篇 AI 提取',aiModel(statusData.ai))+
    (statusData.ai?.reason?'<p>'+esc(statusData.ai.reason)+'</p>':''));
}
function toast(text){
  clearTimeout(timer);$('toast').textContent=text;$('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,4700);
}
async function api(path,params={},body){
  const opt={headers:{'X-QEC-Token':token}};
  if(body){opt.method='POST';opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body)}
  const response=await fetch('/api/'+path+'?'+new URLSearchParams(params),opt);
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||'请求未完成');
  return data;
}
function head(title,sub,buttons=''){
  return '<div class="head"><div><h1>'+title+'</h1><p>'+sub+'</p></div><div class="actions">'+buttons+'</div></div>';
}
function switcher(){
  if(!statusData.releases.reference)return '<span class="tag">主库</span>';
  return '<div class="segment" role="group" aria-label="选择检索数据集">'+['main','reference'].map(k=>btn(k==='main'?'主库':'独立测试快照','dataset',k,k===dataset?'active':'')).join('')+'</div>';
}
function empty(title,text,action=''){
  return '<div class="empty">'+icon('papers')+'<h3>'+title+'</h3><p>'+text+'</p>'+action+'</div>';
}
function scopePicker(){
  return '<label for="scope">范围</label><select aria-label="arXiv 检索范围" id="scope">'+Object.keys(statusData.scopes).map(k=>option(k,labels[k],scope)).join('')+'</select>';
}
function live(){
  const j=ongoing('live');
  return btn(j?'查看增量任务':page==='home'&&dataset==='reference'?'更新主库':'增量更新','live','','primary','refresh');
}
function ongoing(mode,year){
  return statusData.jobs.find(j=>j.scope===scope&&j.kind===mode&&!['complete','cancelled'].includes(j.state)&&(!year||Number(j.start.slice(0,4))===year));
}
function intervals(){
  const windows=[];
  for(const j of statusData.jobs){
    if(j.scope!==scope||!j.start)continue;
    let marked=false;
    for(const span of j.coverage||[j]){
      const a=Date.parse(span.start);
      if(span.state==='complete'){
        windows.push({a,b:Date.parse(span.end),s:'complete'});
      }else if(span.state==='issue'){
        windows.push({a,b:Date.parse(span.end),s:'bad'});
      }else if(!marked&&(active(j)||j.state==='failed'||j.state==='partial')){
        // Only the first unresolved minute marks the current frontier.
        windows.push({a,b:a+60000,s:active(j)?'working':'bad'});
        marked=true;
      }
    }
  }
  return windows.sort((x,y)=>x.a-y.a);
}
function months(year,windows){
  const now=Date.parse(statusData.now);
  return Array.from({length:12},(_,m)=>{
    const a=Date.UTC(year,m,1),b=Math.min(now,Date.UTC(year,m+1,1));
    if(a>=b)return 'future';
    let end=a, result='';
    for(const w of windows){
      if(w.b<=a||w.a>=b)continue;
      if(w.s==='complete'&&w.a<=end)end=Math.max(end,w.b);
      if(w.s==='working')result='working';
      else if(!result||result==='part')result=w.s==='bad'?'bad':'part';
    }
    return end>=b?'done':result;
  });
}
function calendar(){
  let full=0,tiles='';
  const windows=intervals();
  const names={done:'已覆盖',part:'部分覆盖',bad:'需处理',working:'进行中'};
  for(let y=statusData.first_year;y<=thisYear();y++){
    const ms=months(y,windows), done=ms.includes('done')&&ms.every(s=>s==='done'||s==='future');
    if(done)full++;
    const job=ongoing('year',y);
    const details=ms.map((s,i)=>names[s]?(i+1)+' 月'+names[s]:'').filter(Boolean);
    const label=(job?states[job.state]:done?'已覆盖':ms.includes('working')?'进行中':ms.includes('bad')?'需处理':details.length?'部分覆盖':'未采集')+
      (done||!details.length?'':' · '+details.join('，'));
    tiles+='<button class="year '+(y===thisYear()?'thisyear':'')+'" data-action="year" data-id="'+y+'" title="'+y+' 年 · '+label+'" aria-label="'+y+' 年，'+label+'"><span class="split">'+y+'<b>'+(done?'✓':job?'•••':y===thisYear()?'今年':'')+'</b></span><span class="strip">'+ms.map(v=>'<i class="'+v+'"></i>').join('')+'</span></button>';
  }
  return '<div class="split"><div><h2>'+icon('calendar')+'年度采集进度</h2><p class="small">选择年份写入主库，色块从左到右对应 1 至 12 月。</p></div><div class="filters">'+scopePicker()+btn('指定日期','range','','','calendar')+'</div></div><div class="years">'+tiles+'</div><div class="key">'+[['','未采集'],['working','进行中'],['part','部分覆盖'],['done','已覆盖'],['bad','需处理']].map(([k,t])=>'<span><i class="marker '+k+'"></i>'+t+'</span>').join('')+'<span class="last">已覆盖 '+full+' / '+(thisYear()-statusData.first_year+1)+' 年</span></div>';
}
// Diagram motifs are decorative. The only measurements are the release counts.
function motif(key){
  const path=(d,cls='')=>'<path class="'+cls+'" d="'+d+'"/>';
  const points=(xy,size=2.5,cls='node')=>xy.map(([x,y])=>'<circle class="'+cls+'" cx="'+x+'" cy="'+y+'" r="'+size+'"/>').join('');
  let drawing='';
  if(key==='papers'){
    for(const dy of [22,11,0]){
      drawing+='<g transform="translate(0 '+dy+')">'+path('M20 31 61 9 113 33 72 55Z','plate')+
        path('M20 31v5l52 24 41-22v-5M72 55v5','edge')+'</g>';
    }
    drawing+=path('m53 25 11-6 10 5-11 6Zm15 7 12-6m-7 9 12-6m-42 2 27 13m-21-16 27 13','trace');
  }else if(key==='source'){
    drawing+=path('M16 44H32Q37 44 37 39V22Q37 17 42 17H62M16 44H62M16 44H32Q37 44 37 49V67Q37 72 42 72H62M62 17H106M62 44H80Q85 44 85 39V35Q85 30 90 30H106M62 44H80Q85 44 85 49V52Q85 57 90 57H106M62 72H106');
    drawing+=points([[16,44],[62,17],[62,44],[62,72]],6,'plate')+points([[16,44],[62,17],[62,44],[62,72]])+
      points([[106,17],[106,30],[106,57],[106,72]],3.6)+points([[37,44],[85,44]],2);
  }else if(key==='lemma'){
    drawing+=path('M14 61 38 26 71 11 111 38 94 74 46 79Z M38 26 94 74 71 11 46 79 38 26 111 38 14 61 94 74','faint')+
      path('M38 26 65 48 111 38M94 74 65 48 46 79M65 48 71 11M14 61 65 48')+
      points([[14,61],[46,79],[94,74],[111,38],[71,11],[38,26]],3.5)+points([[65,48]],9,'plate')+points([[65,48]],4);
  }else if(key==='data'){
    for(const y of [58,43,28]){
      drawing+='<g transform="translate(0 '+y+')">'+path('M18 0 63-21 111 0 66 22Z','plate')+
        path('M34-7 81 15M49-14 96 7M34 7 79-14M50 15 95-7','faint')+
        points([[18,0],[66,22],[111,0],[63,-21]],1.9)+'</g>';
    }
    drawing+=points([[65,21],[81,28],[49,28],[65,35]],2.6);
  }else if(key==='algebra'){
    drawing+=path('M10 16H120M10 35H120M10 54H120M10 73H120M47 16V54M94 35V73M72 54V73','edge');
    for(const [x,y] of [[26,16],[26,73],[72,35],[110,54]]){
      drawing+=path('M'+(x-6)+' '+(y-6)+'h12v12h-12Z','plate')+path('M'+(x-3)+' '+(y+2)+'l6-4');
    }
    drawing+=points([[47,16],[94,35],[72,54]],3.1)+points([[47,54],[94,73],[72,73]],5.4,'plate')+
      path('M43 54h8m-4-4v8M90 73h8m-4-4v8M68 73h8m-4-4v8');
  }else{
    drawing+='<g transform="translate(65 45)">'+[0,60,120].map(a=>'<ellipse rx="50" ry="18" transform="rotate('+a+')"/>').join('')+'</g>'+
      points([[65,45]],10,'plate')+points([[65,45]],4)+points([[18,39],[100,58],[50,4],[86,39],[49,85],[86,70]],2.6);
  }
  return '<svg class="motif" aria-hidden="true" viewBox="0 0 130 90">'+drawing+'</svg>';
}
function stats(){
  const units={papers:'篇论文',source:'个节点',lemma:'条声明',data:'个实体',algebra:'条算法证据',thoughts:'条思路'};
  return '<div class="stats '+layout+'" id="stats">'+Object.entries(descriptions).map(([k,t])=>
    '<button class="stat" data-key="'+k+'" data-action="graph" data-id="'+k+'">'+
    '<span class="glyph">'+icon(k)+'</span><span class="statname"><b>'+graphName(k)+'</b><small>'+t+'</small></span>'+
    '<span class="arrow">'+icon('arrow')+'</span><span class="amount"><strong>'+fmt(summary?.counts[k])+'</strong>'+units[k]+'</span>'+
    motif(k)+'</button>').join('')+'</div>';
}
function displayMode(){
  return '<div class="segment displayMode" role="group" aria-label="图谱布局">'+['grid','list'].map(k=>{
    const name=k==='grid'?'卡片布局':'列表布局';
    return '<button data-action="layout" data-id="'+k+'" aria-pressed="'+(k===layout)+'" title="'+name+'" aria-label="'+name+'">'+icon(k)+'</button>';
  }).join('')+'</div>';
}
function panelHead(symbol,title,action){
  return '<div class="panelHead"><h2>'+icon(symbol)+title+'</h2>'+action+'</div>';
}
function paperLine(r){
  return '<div class="line"><span class="picon">'+icon('papers')+'</span><div class="fill"><button class="itemTitle" data-action="open" data-id="'+esc(r.id)+'" data-graph="papers">'+esc(r.title)+'</button><p>'+esc(r.subtitle)+'</p></div>'+icon('right')+'</div>';
}
function currentPanel(){
  const jobs=page==='arxiv'?statusData.jobs.filter(j=>j.kind!=='ai'):statusData.jobs;
  const job=jobs.find(active)||jobs[0];
  if(page==='home')return '<section class="panel recent">'+panelHead('history','最近任务',btn('全部记录','jobs','','link','right'))+taskSummary(job)+'</section>';
  return job?'<section class="panel"><div class="split"><h2>最近任务</h2>'+btn('全部记录','jobs','','link','history')+'</div>'+jobCard(job)+'</section>':'';
}
function aiModel(ai){
  return ai?.provider==='codex'&&ai.model==='gpt-6.2-sol'?'Codex · GPT-6.2 Sol':
    [ai?.provider,ai?.model].filter(Boolean).join(' · ')||'未配置';
}
function aiStatus(){
  const ai=statusData.ai;
  if(!ai)return '';
  return icon('cpu')+'<span>单篇 AI 提取</span><code>'+esc(aiModel(ai))+'</code>'+
    (ai.ready?'':'<span class="small muted">'+esc(ai.reason||'当前不可用')+'</span>');
}
function taskSummary(j){
  if(!j)return empty('暂无任务','按年份采集论文，或导入独立测试包。',btn('选择年份','arxiv','','','calendar'));
  if(j.kind==='ai')return jobCard(j);
  const max=j.expected??j.discovered;
  const rows=(j.issues||[]).map(group=>'<button class="issueLink" data-action="jobIssue" data-id="'+j.id+':'+esc(group.key)+'">'+
    icon('info')+'<span class="fill">'+esc(reason(group.key)[0])+'</span>'+fmt(group.count)+' 篇'+icon('right')+'</button>').join('');
  return '<div class="taskSummary"><div class="split"><h3>'+jobTitle(j)+'</h3>'+stateTag(j.state)+'</div>'+
    '<div class="split small"><span>'+esc(labels[j.scope])+'</span><span>已处理 '+fmt(j.processed)+' / '+(j.expected==null?'待统计':fmt(max))+'</span></div>'+
    '<progress aria-label="任务进度" max="'+(max||1)+'" '+(max||!active(j)?'value="'+(max?j.processed:j.state==='complete'?1:0)+'"':'')+'></progress>'+
    '<div class="tallies"><span>已入库 <b>'+fmt(j.imported||0)+'</b></span><span>部分完成 <b>'+fmt(j.partial||0)+'</b></span><span>失败 <b>'+fmt(j.failed||0)+'</b></span>'+
    (j.skipped?'<span>跳过 <b>'+fmt(j.skipped)+'</b></span>':'')+'</div>'+
    (rows|| (j.issue?'<p class="small">'+esc(reason(j.issue)[0])+'</p>':''))+
    '<div class="actions">'+actions(j)+btn('论文明细','items',j.id,'link','right')+'</div></div>';
}
function home(){
  const info=dataset==='reference'?'<span>独立测试快照 · 只读</span>':
    '<span title="主库路径">'+icon('folder')+'<code>'+esc(statusData.workspace_path||statusData.workspace||'未知')+'</code></span>'+
    (statusData.ai?'<span id="aiStatus">'+aiStatus()+'</span>':'');
  return head('工作区总览','<span class="workspacePath">'+info+'</span>',switcher()+displayMode()+live())+
    stats()+'<div class="overview"><section class="panel papersPanel">'+panelHead('papers','论文目录',btn('查看全部','graph','papers','link','right'))+
    '<div id="preview">'+loading+'</div></section><div id="currentTask">'+currentPanel()+'</div></div>'+
    '<section class="panel calendar" id="calendar">'+calendar()+'</section>';
}
function arxiv(){
  return head('arXiv 采集','按首次提交时间检索 · UTC · 数据写入主库',live())+
    '<section class="panel calendar" id="calendar">'+calendar()+'</section>'+
    '<section class="panel"><div class="split"><h2>增量更新</h2><span class="tag">'+labels[scope]+'</span></div><h3 class="after">上次完成时间　'+dt(statusData.checkpoint)+'</h3><p>'+(statusData.checkpoint?'从上次完成时间向前重查 3 天，按论文版本去重。':'首次增量更新检索最近 7 天，早期论文可从上方逐年补录。')+'</p><p>按年补录与增量更新分别记录进度。入库只解析原始来源，不调用模型。</p></section>'+
    '<div id="currentTask">'+currentPanel()+'</div><div class="small muted">当前检索范围 · '+esc(statusData.scopes[scope])+'　<a href="https://info.arxiv.org/help/api/tou.html" target="_blank" rel="noreferrer">arXiv API 使用条款 ↗</a></div>';
}
function jobTitle(j){
  const part=j.kind==='ai'?'单篇 AI 提取':j.kind==='samples'?'导入测试包副本':j.kind==='year'?j.start.slice(0,4)+' 年采集':j.kind==='live'?'增量更新':'指定日期采集';
  return '#'+j.id+'　'+part;
}
function actions(j){
  let buttons='';
  if(j.kind!=='ai'&&['running','queued'].includes(j.state))buttons+=btn('暂停','pause',j.id,'','pause');
  if(j.kind!=='ai'&&['paused','failed','partial'].includes(j.state))buttons+=btn(j.state==='paused'?'继续':'重试','resume',j.id,'','play');
  if(['paused','failed','partial','queued'].includes(j.state))buttons+=btn('取消','cancel',j.id,'ghost');
  return buttons;
}
function diagnostic(title,text){
  return text?'<details class="diagnostic"><summary>'+esc(title)+'</summary><pre>'+esc(text)+'</pre></details>':'';
}
function taskAvailability(j){
  const a=j.availability;
  if(!a||!(j.processed||a.archived))return '';
  return '<p class="small storageCounts">已归档 '+fmt(a.archived)+'　可检索 '+fmt(a.readable)+
    '　仅归档 '+fmt(a.archived_only)+(a.archive_unknown?'　归档状态未知 '+fmt(a.archive_unknown):'')+
    (a.readability_unknown?'　检索状态未知 '+fmt(a.readability_unknown):'')+'</p>';
}
function taskIssues(j){
  if(!j.issue&&!j.issues?.length)return '';
  const [title,advice]=reason(j.issue||'partial');
  const groups=(j.issues||[]).map(group=>'<div class="issueGroup"><div><strong>'+esc(reason(group.key)[0])+
    '</strong><p>'+esc(reason(group.key)[1])+'</p></div>'+
    btn('查看 '+fmt(group.count)+' 篇','jobIssue',j.id+':'+group.key,'link','right')+'</div>').join('');
  const pending=j.waiting?'<p class="small">还有 '+fmt(j.waiting)+' 篇待处理。</p>':'';
  const noRows=!j.discovered?'<p class="small">本任务尚无论文明细。</p>':'';
  return '<aside class="taskIssues" aria-label="任务诊断"><h4>'+esc(title)+'</h4><p>'+esc(advice)+
    '</p>'+pending+noRows+groups+diagnostic('任务原始诊断',j.message)+'</aside>';
}
function jobCard(j,inside=false){
  const max=j.expected??j.discovered;
  const stages=phases[j.phase]||'';
  const stageLine=stages?'<span class="muted">'+(active(j)?'当前阶段':'最近阶段')+'　'+esc(stages)+
    (j.current?' · '+esc(j.current):'')+'</span>':'';
  if(j.kind==='ai'){
    const retry=['paused','failed','partial'].includes(j.state);
    return '<div class="job"><div class="split"><div class="row"><h3>'+jobTitle(j)+'</h3>'+stateTag(j.state)+
      '</div><div class="actions">'+actions(j)+(inside?'':btn('论文明细','items',j.id,'link','right'))+'</div></div>'+
      (stageLine?'<p class="small">'+stageLine+'</p>':'')+
      (j.message?'<p class="small">'+esc(j.message)+'</p>':'')+
      (retry?'<p class="small muted">'+esc(reason('ai')[1])+'</p>':'')+'</div>';
  }
  if(inside&&j.issues?.length){
    return '<div class="split"><div>'+taskAvailability(j)+'<small>按状态或问题原因筛选下方论文</small></div>'+
      '<div class="actions">'+actions(j)+'</div></div>';
  }
  return '<div class="job" data-job="'+j.id+'"><div class="split"><div class="row"><h3>'+jobTitle(j)+'</h3>'+stateTag(j.state)+'<small>'+labels[j.scope]+'</small></div><div class="actions">'+actions(j)+ (inside?'':btn('论文明细','items',j.id,'link','right'))+'</div></div>'+
    '<p class="small">'+(j.start?dt(j.start)+' 至 '+dt(j.end)+' UTC　':'')+'每批 '+j.cap+' 篇</p>'+
    '<progress aria-label="任务进度" max="'+(max||1)+'" '+(max||!active(j)?'value="'+(max?j.processed:j.state==='complete'?1:0)+'"':'')+'></progress>'+
    '<div class="split small"><span>已处理 '+fmt(j.processed)+' / '+(j.expected==null?'待统计':fmt(j.expected))+'　已入库 '+fmt(j.imported||0)+'　跳过 '+fmt(j.skipped||0)+'　部分完成 '+fmt(j.partial||0)+'　失败 '+fmt(j.failed||0)+'</span>'+stageLine+'</div>'+
    taskAvailability(j)+taskIssues(j)+'</div>';
}
function jobs(){
  return head('任务记录','采集与单篇 AI 提取按创建时间排列。',btn('查找采集记录','items','all','','search')+btn('新建采集','arxiv','','primary','download'))+
    '<section class="panel" id="jobsList">'+jobsList()+'</section>';
}
function jobsList(){
  return statusData.jobs.map(j=>jobCard(j)).join('')||empty('还没有任务','采集记录、每篇论文的处理结果和重试入口会显示在这里。',btn('选择年份','arxiv','','primary'));
}
function sampleRows(q=''){
  const rows=samples.filter(r=>(r.title+' '+r.id).toLowerCase().includes(q.toLowerCase()));
  return rows.map(r=>'<label class="line"><input type="checkbox" data-paper="'+esc(r.id)+'" '+(selected.has(r.id)?'checked':'')+'><span class="fill"><span class="title2">'+esc(r.title)+'</span><br><small>'+esc(r.id)+' · '+esc(r.format)+' · '+fmt(Math.ceil(r.size_bytes/1024))+' KB</small></span>'+(r.imported?stateTag('imported'):'')+'</label>').join('')||empty('未找到测试包','检查筛选词或启动时指定的 manifest。');
}
function samplePage(){
  const pdf=samples.filter(r=>r.format==='pdf').length;
  return head('独立测试集',samples.length+' 个原始包 · '+(samples.length-pdf)+' 个源码包 · '+pdf+' 个 PDF',statusData.releases.reference?btn('检索测试快照','reference','','','search'):'')+
    '<div class="banner">原件保持独立。导入前会核对校验值，主库只接收副本。PDF 仅归档，按部分完成记录。导入只解析原始来源，不调用模型。</div>'+
    '<section class="panel"><div class="split"><label class="search">'+icon('search')+'<input id="sampleQ" placeholder="按论文标题或 arXiv ID 筛选" aria-label="筛选测试包"></label>'+
    '<div class="actions">'+btn('选择筛选结果','select','','link')+btn('清空','clear','','ghost')+'<button id="sampleImport" data-action="copy" class="primary"></button></div></div><div id="sampleRows">'+sampleRows()+'</div></section>';
}
function updateSelection(){
  $('sampleImport').disabled=!selected.size;
  $('sampleImport').textContent='导入副本 · '+selected.size;
}

function searchPage(){
  let selection='';
  const types=filtersByGraph[graph];
  const comparable=graph==='data'||graph==='algebra';
  if(types){
    selection='<select id="kind" aria-label="条目类型">'+option('','所有类型',kind)+Object.entries(types).map(([k,t])=>option(k,t,kind)).join('')+'</select>';
  }
  const title=graph==='all'?'图谱检索':graphName(graph);
  const subtitle=graph==='lemma'?'收录原文明示的定理、引理、推论与猜想，可查看原文和行号。':
    descriptions[graph]||'同时检索论文库和五张图谱';
  const placeholder={lemma:'搜索声明、编号或论文标题',papers:'搜索论文标题、作者或摘要',source:'搜索原文、标签或文件名',
    data:'搜纠错码、噪声模型或硬件',algebra:'搜索算法名称、简称或论文标题',thoughts:'搜索研究问题、思路或论文标题'};
  return '<div class="searchHead" data-key="'+graph+'">'+head('<span class="glyph">'+icon(graph==='all'?'search':graph)+'</span>'+title,subtitle,switcher())+'</div>'+
    '<section class="explorer"><div class="tabs" role="group" aria-label="图谱范围">'+
    ['all',...Object.keys(graphs)].map(g=>btn(filterTag(g),'tab',g,graph===g?'active':'')).join('')+'</div>'+
    '<div class="queryBar"><form id="find" class="filters"><label class="search">'+icon('search')+'<input maxlength="300" type="search" id="q" aria-label="搜索关键词" placeholder="'+(placeholder[graph]||'输入关键词或论文标题')+'" value="'+esc(query)+'"></label>'+selection+'<button class="primary">搜索</button></form>'+
    (comparable?'<div class="segment" role="group" aria-label="检索视图">'+btn(graph==='data'?'实体列表':'逐条证据','view','evidence',view==='evidence'?'active':'')+btn('统计对比','view','compare',view==='compare'?'active':'')+'</div>':'')+
    '</div><div id="results" class="results">'+loading+'</div></section>';
}
function pager(total,off,limit,action){
  if(total<=limit)return '';
  return '<div class="split after"><small>第 '+(1+off/limit)+' / '+Math.ceil(total/limit)+' 页</small><div class="actions">'+
    (off?btn('上一页',action,off-limit):'')+(off+limit<total?btn('下一页',action,off+limit):'')+'</div></div>';
}
function result(r){
  return '<article class="result" data-key="'+esc(r.graph)+'"><div class="row"><span class="tag">'+esc(kinds[r.kind]||r.kind)+'</span><button class="itemTitle fill" data-action="open" data-id="'+esc(r.id)+'" data-graph="'+esc(r.graph)+'">'+esc(r.title)+'</button>'+icon('right')+'</div>'+
    (r.snippet?'<p class="excerpt">'+esc(r.snippet)+'</p>':'')+
    (r.graph==='data'?'<p class="sub">'+[...entityFacts(r).map(([,value])=>esc(value)),evidenceCount(r)].join(' · ')+'</p>':
      '<p class="sub">'+esc(r.subtitle)+'</p>')+'</article>';
}
const implLabels={author_listing:'论文代码',author_reference:'作者链接',needs_attribution:'待归属',not_found:'未找到',independent_reproduction:'独立复现',agent_proposed:'AI 提议',insufficient_evidence:'证据不足'};
const codeList=items=>items?.length?esc(items.join('、')):'—';
const evidenceCount=r=>fmt(r.source_versions)+' 个论文版本 · '+fmt(r.occurrences)+' 条证据';
function entityFacts(r){
  const params=['n','k','d'].filter(k=>r[k]!=null).map(k=>k+' = '+r[k]);
  const value=r.value==null?'':[r.value,r.value_unit==='\\%'?'%':r.value_unit].filter(v=>v!=null&&v!=='').join(' ');
  const platform=['platform','device','hardware','apparatus','processor'].map(k=>r.conditions?.[k])
    .find(v=>typeof v==='string'&&v);
  return [['码参数',params.join(' · ')],['观测值',value],['硬件平台',platform]].filter(([,v])=>v);
}
function detailLink(graph,id,text,cls='',entity=''){
  return id?'<button type="button" class="'+cls+'" data-action="open" data-graph="'+graph+'" data-id="'+esc(id)+'" data-entity="'+esc(entity)+'">'+esc(text)+'</button>':'';
}
function comparison(g,limit){
  const entities=graph==='data';
  const headers=['名称','证据','论文版本',...(entities?['参数与观测值']:['声明适用','文中使用','实现来源（按版本）'])];
  const rows=g.results.map(r=>{
    const counts=Object.entries(r.implementations_by_paper_version||{}).map(([k,v])=>esc(implLabels[k]||k)+' '+fmt(v)).join(' · ');
    const cells=[detailLink(graph,r.example_id,r.name,'itemTitle')+'<br><small>'+esc(kinds[r.kind]||r.kind)+'</small>',
      fmt(r.occurrences),fmt(r.source_versions)];
    if(entities)cells.push(entityFacts(r).map(([key,value])=>esc(key)+' '+esc(value)).join('<br>')||'—');
    else cells.push(codeList(r.applicable_to),codeList(r.used_with),counts||'—');
    return '<tr>'+cells.map((cell,i)=>'<td data-label="'+headers[i]+'">'+cell+'</td>').join('')+'</tr>';
  }).join('');
  return '<h3>'+fmt(g.total)+(entities?' 个实体':' 个算法名称')+' · '+fmt(g.occurrences)+' 条证据</h3>'+
    '<p class="small">'+(entities?'点击实体名称查看所关联的论文和出处。':'按类型和名称分组。点击名称打开证据示例。适用性与性能仍需核实。')+'</p>'+
    '<div class="compare after'+(entities?' entities':'')+'" tabindex="0"><table><thead><tr>'+
    headers.map(label=>'<th scope="col">'+label+'</th>').join('')+'</tr></thead><tbody>'+
    rows+'</tbody></table></div>'+pager(g.total,offset,limit,'page');
}
function indexCoverage(result){
  const missing=[];
  if(result.unindexed_versions)missing.push(fmt(result.unindexed_versions)+' 个论文版本缺少图谱索引');
  if(result.outdated_versions)missing.push(fmt(result.outdated_versions)+' 个论文版本使用旧版索引');
  return missing.length?'<p class="small">'+missing.join(' · ')+'</p>':'';
}
async function find(){
  const id=++searchID;
  $('results').innerHTML=loading;
  const list=graph==='all'?Object.keys(graphs):[graph];
  const limit=list.length===1?15:3;
  try{
    const groups=await Promise.all(list.map(graph=>api('search',{...fields(),graph,q:query,offset,limit,kind,view})));
    if(id!==searchID||!$('results'))return;
    const rows=groups.map((g,i)=>{
      const coverage=graph==='all'?'':indexCoverage(g);
      if(!g.total)return '';
      if(view==='compare')return coverage+comparison(g,limit);
      return '<div class="split resultHead"><h3>'+filterTag(list[i])+' · '+fmt(g.total)+'</h3>'+
        (graph==='all'?btn('查看全部','tab',list[i],'link','arrow'):'')+'</div>'+coverage+'<div class="resultList">'+g.results.map(result).join('')+'</div>'+
        (graph==='all'?'':pager(g.total,offset,limit,'page'));
    }).join('');
    $('results').innerHTML=rows||((graph==='all'?'':indexCoverage(groups[0]))+
      empty(stamp()?'未找到匹配条目':'主库还没有可读论文',stamp()?'请尝试其他关键词、图谱或条目类型。':'可以从 arXiv 采集，或选择独立测试包的副本导入。',stamp()?'':btn('选择年份','arxiv','','primary')));
  }catch(e){if(id===searchID&&$('results'))$('results').innerHTML=err(e)}
}
function modal(title,html,wide=false){
  modalID++;
  dlg.className=wide?'wide':'';
  dlg.innerHTML='<div class="split"><h2 id="dialogTitle">'+esc(title)+'</h2><button aria-label="关闭" data-action="close" class="ghost square">'+icon('close')+'</button></div>'+html+'<div id="modalError" role="alert"></div>';
  if(!dlg.open)dlg.showModal();
  dlg.querySelector('[data-action=close]').focus({preventScroll:true});
  dlg.scrollTop=0;
}
function paperAISection(ai){
  const status=statusData.ai;
  const tasks={extract_theorems:'定理',extract_assumptions:'假设',extract_data:'数据',extract_thoughts:'研究思路'};
  const skills=Object.entries(tasks).map(([key,text])=>'<span class="tag '+(ai.skills.includes(key)?'ok">✓ ':'">')+text+'</span>').join('');
  let action='';
  if(!ai.complete){
    if(!status?.ready)action='<p class="small muted">'+esc(status?.reason||'AI 提取当前不可用。')+'</p>';
    else if(statusData.jobs.some(active))action='<p class="small">请在当前任务结束后重新打开论文。</p>';
    else action=btn(ai.completed?'继续 AI 提取':'运行 AI 提取','planAI','','primary','play');
  }
  return '<section class="summary after"><h3>单篇 AI 提取 · '+fmt(ai.completed)+' / '+fmt(ai.total)+' 项完成</h3>'+
    '<div class="row after">'+skills+'</div><div class="split after"><small>'+esc(aiModel(status))+'</small>'+action+'</div></section>';
}
function mentionRows(rows,entity){
  return rows.map(r=>'<details class="mention"><summary>'+esc(r.paper_title||r.source_version_id||'来源待确认')+
    (r.location?' <small>'+esc(r.location)+'</small>':'')+'</summary>'+
    (r.text?'<p class="excerpt">'+esc(r.text)+(r.text_truncated?'…':'')+'</p>':'')+
    (r.status?'<small>证据状态 · '+esc(r.status)+'</small>':'')+
    '<div class="row">'+detailLink('source',r.source_id,'查看出处','link',entity)+'</div>'+
    hardwareConditions(r)+
    (r.data?'<details><summary>记录字段</summary><pre>'+esc(JSON.stringify(r.data,null,2))+'</pre></details>':'')+'</details>').join('');
}
function referenceList(papers,entity){
  if(!papers?.length)return '';
  return '<details class="referenceList after"'+(papers.length<=5?' open':'')+'><summary>引用论文 · '+fmt(papers.length)+
    '</summary><ul>'+papers.map(paper=>'<li>'+detailLink('papers',paper.paper_id,paper.title,'itemTitle',entity)+'</li>').join('')+
    '</ul></details>';
}
function hardwareConditions(r){
  if(r.kind!=='hardware'||!Object.keys(r.conditions||{}).length)return '';
  return '<details><summary>测量条件</summary><pre>'+esc(JSON.stringify(r.conditions,null,2))+'</pre></details>';
}
function moreMentions(id,offset){
  return offset==null?'':'<button type="button" class="link" data-action="mentions" data-id="'+esc(id)+
    '" data-offset="'+esc(offset)+'">显示更多证据</button>';
}
async function loadMentions(button){
  const id=button.dataset.id, n=modalID;
  button.disabled=true;
  try{
    const {details:d}=await api('detail',{...fields(),graph:'data',id,mention_offset:button.dataset.offset});
    if(n!==modalID)return;
    $('mentions').insertAdjacentHTML('beforeend',mentionRows(d.mentions,id));
    const more=$('moreMentions');
    more.innerHTML=moreMentions(id,d.mention_continuation);
    (more.querySelector('button')||$('mentions').lastElementChild?.querySelector('summary'))?.focus();
  }catch(e){if(n===modalID){button.disabled=false;$('modalError').innerHTML=err(e)}}
}
async function detail(g,id,entity=''){
  paperAI=null;
  modal('读取条目',loading,true);
  const n=modalID;
  const request=fields();
  try{
    const row=await api('detail',{...request,graph:g,id});
    if(n!==modalID)return;
    const ai=request.dataset==='main'&&g==='papers'?row.ai:null;
    if(ai&&!ai.complete)paperAI={title:row.title,sha256:ai.sha256,release:request.release};
    const jump=(to,key,text)=>to!==g||key!==id?detailLink(to,key,text,'',entity):'';
    const d=row.details||{};
    const rel={applies_to:'声明适用',used_with:'文中使用'}[d.relation]||'相关码';
    const facts=[[rel,d.codes?.join('、')],['实现来源',implLabels[d.implementation?.status]],['记录状态',d.status||d.review_status],['验证状态',g==='lemma'?null:d.verification_status]];
    if(g==='papers'){
      facts.push(['arXiv 编号',d.arxiv_id],['arXiv 首次提交',d.arxiv_submitted_at]);
      if(d.arxiv_title!==d.title)facts.push(['arXiv 标题',d.arxiv_title]);
      if(d.arxiv_authors?.length)facts.push(['arXiv 作者',d.arxiv_authors.join('、')]);
    }
    const isEntity=g==='data';
    if(isEntity)facts.push(...entityFacts(d));
    const evidence=isEntity&&d.mentions?.length?'<section class="after"><h3>提及与出处</h3><div id="mentions">'+
      mentionRows(d.mentions,id)+'</div><div id="moreMentions">'+moreMentions(id,d.mention_continuation)+'</div></section>':'';
    const metadata=isEntity?{...row,details:{...d,papers:undefined,mentions:undefined}}:row;
    modal(row.title,(entity?detailLink('data',entity,'返回实体','link'):'')+
      '<div class="row after"><span class="tag">'+(g==='source'?'原文 · ':'')+esc(kinds[row.kind]||row.kind)+'</span><small>'+
      (isEntity?evidenceCount(row):esc(row.subtitle))+'</small></div>'+
      facts.filter(([,v])=>v).map(([k,v])=>'<div class="fact"><span>'+k+'</span><span>'+esc(v)+'</span></div>').join('')+
      (isEntity?hardwareConditions(d)+referenceList(d.papers,id)+evidence:
        '<div class="prose">'+esc(row.text||'此条目没有可显示的正文。')+'</div>')+
      (row.details?.text_truncated?'<p class="small">正文过长，当前仅显示前 16,000 个字符。</p>':'')+
      '<div class="row">'+(g==='source'&&id.startsWith('excerpt:')?'':jump('source',row.source_id,'查看原文'))+jump('papers',row.paper_id,'所属论文')+
      (g==='papers'&&row.source_version_id?btn('检索本篇图谱','within',row.source_version_id):'')+'</div>'+
      (ai?paperAISection(ai):'')+
      '<details class="after"><summary>来源、关系与发布信息</summary><pre>'+esc(JSON.stringify(metadata,null,2))+'</pre></details>',true);
  }catch(e){if(n===modalID)$('modalError').innerHTML=err(e)}
}
function capField(initial=cap){
  return '<label>本批处理上限（篇）<input id="cap" required type="number" min="1" max="100" value="'+initial+'"></label>';
}
function formHTML(body,text,cancel='返回'){
  return '<form id="confirm">'+body+'<div class="actions">'+btn(cancel,'close','','ghost')+'<button id="submit" class="primary">'+text+'</button></div></form>';
}
let operation;
function planAI(){
  if(!paperAI||dataset!=='main'||!statusData.ai?.ready)return;
  const {title,sha256,release}=paperAI;
  operation={path:'jobs',body:{kind:'ai',dataset:'main',sha256,release}};
  modal('确认运行单篇 AI 提取',formHTML('<div class="summary"><h3>'+esc(title)+'</h3>'+
    '<p>仅将这篇论文的原文发送到 Codex（GPT-6.2 Sol），会消耗模型配额。已完成的项目会跳过。</p>'+
    '<p>输出会保存为待审核的建议。</p></div>','确认并加入队列','取消'));
}
function plan(mode,year){
  const pending=ongoing(mode,year);
  if(pending&&['year','live'].includes(mode))return showItems(pending.id);
  const job={kind:mode,scope,year};
  let title,dates;
  if(mode==='range'){
    title='指定采集日期';
    dates='<div class="row after"><label>开始日期<input type="date" id="from" required min="'+statusData.first_year+'-01-01" max="'+dateNow()+'" value="'+dateNow()+'"></label><label>结束日期（含当日）<input required type="date" id="to" min="'+statusData.first_year+'-01-01" max="'+dateNow()+'" value="'+dateNow()+'"></label></div>';
  }else if(mode==='year'){
    title='采集 '+year+' 年论文';
    dates='<p>从 '+year+'-01-01 到 '+(year===thisYear()?'当前 UTC 时间':year+'-12-31')+'，已入库的版本会跳过。</p>';
  }else if(mode==='live'){
    title='增量更新';
    dates='<p>'+(statusData.checkpoint?'上次更新于 '+dt(statusData.checkpoint)+' UTC。向前重查 3 天并按版本去重。':'首次检索最近 7 天的新投稿，按论文版本去重。')+'</p>';
  }else{
    title='导入测试包副本';
    job.ids=[...selected];
    dates='<p>已选 '+selected.size+' 个包。原始文件保留在测试目录内。</p>';
  }
  operation={path:'jobs',body:job};
  const label=mode==='samples'?'独立测试集':labels[scope];
  modal(title,formHTML('<div class="summary"><h3>'+label+' → 主库</h3>'+dates+'</div>'+
    (scope==='all'&&mode!=='samples'?'<div class="banner warning">全站包含所有学科，单年数据量很大。每批完成后需手动继续。</div>':'')+
    capField(mode==='samples'?Math.min(cap,selected.size):cap)+'<p class="small">可选 1–100 篇。达到上限会暂停，可从任务记录继续。源包在本地解析，不调用 AI。</p>',mode==='samples'?'确认导入':'开始采集'));
}
function actionDialog(action,job){
  operation={path:'action',body:{job:job.id,action}};
  const description=job.kind==='ai'?'取消后将停止剩余提取。已保存的建议会保留。':
    action==='cancel'?'取消后将停止剩余工作。已经归档的原件和已发布数据会保留。':
    '继续处理剩余论文，保留已完成的进度。已有归档但尚未解析的论文会从原件重解析，下载失败的论文会重试下载。';
  modal(jobTitle(job),formHTML('<div class="summary">'+description+'</div>'+(action==='resume'?capField(job.cap):''),action==='cancel'?'取消任务':'继续处理'));
}
async function submit(op){
  if(busy)return;
  busy=true;
  if($('submit'))$('submit').disabled=true;
  try{
    if($('cap')&&dlg.open){
      op.body.cap=Number($('cap').value);
      if(op.body.kind!=='samples'&&!op.body.job)cap=op.body.cap;
    }
    if(op.body.kind==='range'){op.body.start=$('from').value;op.body.end=$('to').value}
    await api(op.path,{},op.body);
    if(op.body.kind==='samples')selected.clear();
    dlg.close();await refresh();
    go('jobs');toast(op.path==='jobs'?'任务已加入队列':'任务状态已更新');
  }catch(e){
    if(dlg.open)$('modalError').innerHTML=err(e);else toast(e.message);
  }finally{busy=false;if($('submit'))$('submit').disabled=false}
}
function itemFilters(job,state){
  const groups=job?job.issues||[]:statusData.jobs.filter(j=>j.kind!=='ai').flatMap(j=>j.issues||[]);
  const names=[...new Set(groups.map(group=>group.key))];
  if(state.startsWith('issue:')&&!names.includes(state.slice(6)))names.push(state.slice(6));
  const options=job?.kind==='ai'?['complete','failed','partial','waiting']:['imported','failed','partial','skipped','waiting'];
  return option('','所有状态和问题',state)+
    '<optgroup label="处理状态">'+options.map(s=>option(s,states[s],state)).join('')+'</optgroup>'+
    (names.length?'<optgroup label="问题原因">'+names.map(k=>option('issue:'+k,reason(k)[0],state)).join('')+'</optgroup>':'');
}
function showItems(id,filter=''){
  const alreadyOpen=dlg.open&&modalJob===id&&$('itemForm');
  modalJob=id;itemPage=0;itemQuery='';itemState=filter;
  const j=statusData.jobs.find(j=>j.id===id);
  if(alreadyOpen){
    $('itemQ').value='';
    $('itemState').innerHTML=itemFilters(j,filter);
    $('itemState').focus();
    $('itemForm').scrollIntoView({block:'nearest'});
    return itemResults();
  }
  const context=j?'<div id="insideJob">'+jobCard(j,true)+'</div>':'<p>包含所有采集和导入任务，同一篇论文可能有多次处理记录。</p>';
  modal(j?jobTitle(j):'查找采集记录',context+'<form id="itemForm" class="filters after"><label class="search">'+
    icon('search')+'<input id="itemQ" aria-label="查找论文" placeholder="标题、arXiv ID 或诊断原文"></label>'+
    '<select id="itemState" aria-label="处理状态或原因">'+itemFilters(j,filter)+'</select>'+
    '<button>查找</button></form><div id="items">'+loading+'</div>',true);
  if(filter){$('itemState').focus();$('itemForm').scrollIntoView({block:'nearest'})}
  itemResults();
}
function paperStorage(row){
  if(row.state==='waiting'&&row.registered==null&&row.readable==null)return '';
  const arch=row.registered===true?'已归档':row.registered===false?'未归档':'归档状态未知';
  const text=row.readable===true?'可检索':row.readable===false?'暂无可检索正文':'检索状态未知';
  return '<div class="row paperStorage"><span class="tag '+(row.registered?'ok':'')+'">'+arch+
    '</span><span class="tag '+(row.readable?'ok':'')+'">'+text+'</span></div>';
}
function paperDiagnostics(row){
  if(!row.issue)return '';
  const [title,advice]=reason(row.issue);
  const summary='<p class="small"><strong>'+esc(title)+'</strong> · '+esc(advice)+'</p>';
  const metadata=[row.processing_status&&'处理记录 '+row.processing_status,
    row.phase&&phases[row.phase]&&'阶段 '+phases[row.phase],row.receipt_id&&'回执 '+row.receipt_id].filter(Boolean);
  const notes=[row.message];
  if(row.archive_reason&&!row.message?.includes(row.archive_reason))notes.push(row.archive_reason);
  for(const value of row.diagnostics||[]){
    notes.push(typeof value==='string'?value:JSON.stringify(value,null,2));
  }
  if(row.diagnostics_omitted)notes.push('另有 '+fmt(row.diagnostics_omitted)+' 条诊断');
  const candidates=row.entrypoint_candidates?.length?
    '<p class="small">候选入口　'+esc(row.entrypoint_candidates.join(' · '))+'</p>':'';
  const failure=row.diagnostics?.find(d=>d?.severity==='error');
  const span=failure?.source;
  const location=span?.path?span.path+(span.line_start?' 第 '+span.line_start+' 行':''):'';
  const cause=/open brace\s*$/m.test(failure?.message||'')?'存在未闭合的左花括号。':
    (failure?.message||'').split('\n')[0];
  const why=cause?'<p class="small error">'+esc([location,cause].filter(Boolean).join(' · '))+'</p>':'';
  return summary+why+(metadata.length?'<p class="small muted">'+esc(metadata.join(' · '))+'</p>':'')+
    candidates+diagnostic('原始诊断',notes.filter(Boolean).join('\n\n'));
}
function paperRecord(row){
  const preview=row.state==='partial'&&row.registered===true&&/^[a-f0-9]{64}$/.test(row.sha256||'');
  return '<article class="paperRecord"><div class="line"><div class="fill">'+
    (modalJob==='all'?btn('任务 #'+row.job,'items',row.job,'link'):'')+'<div class="title2">'+esc(row.title||row.paper)+'</div>'+
    '<a class="mono" rel="noreferrer" target="_blank" href="https://arxiv.org/abs/'+esc(encodeURI(row.paper))+'">'+esc(row.paper)+' ↗</a>'+
    (row.published?'<small>　首次提交 '+esc(dt(row.published))+' UTC</small>':'')+
    '<div class="small muted">'+esc(row.authors)+'</div>'+paperStorage(row)+paperDiagnostics(row)+
    (row.release?'<small>发布 '+esc(row.release.slice(0,10))+'</small>':'')+'</div><div class="right">'+stateTag(row.state)+
    (row.readable===true&&row.source_version_id?'<div>'+btn('在主库查看','locate',row.source_version_id,'link')+'</div>':'')+
    (preview?'<div><button type="button" class="link" data-action="previewArchive" data-id="'+esc(row.sha256)+
      '" aria-expanded="false">预览原件</button></div>':'')+'</div></div>'+
    (preview?'<section class="archivePreview" aria-label="原件预览" hidden></section>':'')+'</article>';
}
function aiPaperRecord(row){
  return '<article class="paperRecord"><div class="line"><div class="fill"><div class="title2">'+esc(row.title||row.paper)+'</div>'+
    '<small>'+esc(row.paper)+'</small>'+(row.message?'<p class="small">'+esc(row.message)+'</p>':'')+
    '</div><div class="right">'+stateTag(row.state==='imported'?'complete':row.state)+
    (row.source_version_id?'<div>'+btn('在主库查看','locate',row.source_version_id,'link')+'</div>':'')+'</div></div></article>';
}
async function previewArchive(button){
  const panel=button.closest('.paperRecord').querySelector('.archivePreview');
  if(!panel.hidden){panel.hidden=true;button.setAttribute('aria-expanded','false');button.textContent='预览原件';return}
  panel.hidden=false;button.setAttribute('aria-expanded','true');
  button.textContent='收起原件';
  if(panel.dataset.loaded){panel.scrollIntoView({block:'nearest'});return}
  button.disabled=true;
  panel.textContent='正在读取已归档原件…';
  try{
    const result=await api('preview',{sha256:button.dataset.id});
    if(!['postscript','tex'].includes(result.format)||typeof result.text!=='string')throw new Error('预览服务返回了未知格式。');
    const note=document.createElement('p');
    note.textContent=result.format==='postscript'?'PostScript 近似文本可能有错，本次预览未生成图谱。':'已归档 TeX 原文预览。';
    if(result.truncated)note.textContent+=' 仅展示原件的一部分。';
    if(result.pages_previewed)note.textContent+=' 已提取 '+result.pages_previewed+' 页。';
    const raw=document.createElement('pre');
    raw.textContent=result.text;
    panel.replaceChildren(note,raw);
    if(result.error_context){
      const context=document.createElement('pre');
      context.textContent=result.path+' · 第 '+result.error_context.line+' 行\n'+result.error_context.text;
      panel.insertBefore(context,raw);
    }
    panel.removeAttribute('role');
    panel.dataset.loaded='true';
  }catch(e){
    panel.textContent='无法预览原件。'+e.message;
    panel.setAttribute('role','alert');
  }finally{
    button.disabled=false;
    if(dlg.open&&panel.isConnected)panel.scrollIntoView({block:'nearest'});
  }
}
async function itemResults(){
  const n=++modalID;
  try{
    const res=await api('items',{job:modalJob,offset:itemPage,state:itemState,q:itemQuery});
    if(n!==modalID||!$('items'))return;
    const caption=itemState.startsWith('issue:')?reason(itemState.slice(6))[0]:'论文明细';
    const ai=statusData.jobs.some(j=>j.id===modalJob&&j.kind==='ai');
    $('items').innerHTML='<p class="small resultCount" role="status">'+esc(caption)+' · '+fmt(res.total)+' 篇</p>'+
      (res.results.length?res.results.map(ai?aiPaperRecord:paperRecord).join('')+pager(res.total,itemPage,30,'itemPage'):
        empty('没有匹配的论文',itemState||itemQuery?'调整筛选查看其他处理结果。':'任务发现论文后会在这里显示处理结果。'));
  }catch(e){if($('items'))$('items').innerHTML=err(e)}
}
function go(name){
  if(dlg.open)dlg.close();
  if(mobile.matches&&root.classList.contains('drawer'))setRail(false,true);
  if(location.hash==='#'+name)return render();
  location.hash=name;
}
function graphRoute(){
  if(graph==='lemma'&&kind)return 'search/lemma/'+kind;
  return 'search/'+graph+(view==='compare'?'/compare':'');
}
function openGraph(g,q='',k=''){
  graph=g;query=q;kind=k;offset=0;view='evidence';go(graphRoute());
}
function handle(button){
  const {action:a,id,graph:g}=button.dataset;
  const n=Number(id);
  if(a==='close')return dlg.close();
  if(a==='layout'){
    layout=id;
    preference('layout',layout);
    $('stats').className='stats '+layout;
    button.parentElement.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
    return;
  }
  if(a==='open')return detail(g,id,button.dataset.entity);
  if(a==='mentions')return loadMentions(button);
  if(a==='planAI')return planAI();
  if(a==='within')return openGraph('all',id);
  if(a==='view'){view=id;offset=0;query=$('q').value.trim();return go(graphRoute())}
  if(a==='graph'||a==='tab')return openGraph(id,a==='tab'?($('q')?.value??query):'');
  if(a==='reference'){dataset='reference';summary=null;return openGraph('papers')}
  if(a==='locate'){dataset='main';summary=null;return openGraph('papers',id)}
  if(a==='dataset'){dataset=id;summary=null;offset=0;return render()}
  if(a==='page'){offset=n;find();return window.scrollTo(0,0)}
  if(a==='items')return showItems(id==='all'?id:n);
  if(a==='jobIssue'){const [job,key]=id.split(':',2);return showItems(Number(job),'issue:'+key)}
  if(a==='itemPage'){itemPage=n;$('itemForm').scrollIntoView({block:'nearest'});return itemResults()}
  if(a==='previewArchive')return previewArchive(button);
  if(a==='copy')return plan('samples');
  if(['live','year','range'].includes(a))return plan(a,n||undefined);
  if(a==='pause')return submit({path:'action',body:{job:n,action:a}});
  if(a==='resume'||a==='cancel')return actionDialog(a,statusData.jobs.find(j=>j.id===n));
  if(a==='clear'||a==='select'){
    if(a==='clear')selected.clear();
    document.querySelectorAll('[data-paper]').forEach(el=>{el.checked=a==='select';if(el.checked)selected.add(el.dataset.paper)});
    return updateSelection();
  }
  if(pages[a])go(a);
}
async function refresh(){
  const previousScope=scope, result=await api('status',{scope});
  if(scope!==previousScope)return;
  statusData=result;
  if(!dataset)dataset=result.releases.main?'main':result.releases.reference?'reference':'main';
  $('connection').textContent='本地服务已连接';$('dot').classList.remove('off');
}
async function render(){
  const version=++loadID;
  const route=location.hash.slice(1);
  const [target,g,mode]=route.split('/');
  if(target==='search'&&(g==='all'||Object.hasOwn(graphs,g))){
    page='search';
    const nextView=mode==='compare'&&(g==='data'||g==='algebra')?'compare':'evidence';
    if(g!==graph){graph=g;kind='';offset=0}
    if(g==='lemma'){
      const nextKind=Object.hasOwn(lemmaKinds,mode)?mode:'';
      if(kind!==nextKind){kind=nextKind;offset=0}
    }
    if(view!==nextView){view=nextView;offset=0}
  }else page=Object.hasOwn(pages,route)?route:'home';
  if(dlg.open)dlg.close();
  $main.dataset.page=page;
  navigation();window.scrollTo(0,0);
  try{
    if(['home','search'].includes(page)&&(!summary||summary.release!==statusData.releases[dataset])){
      $main.innerHTML=loading;
      const res=await api('summary',{dataset,release:stamp()});
      if(version!==loadID)return;
      summary=res;
    }
    if(page==='samples'){
      samples=await api('samples');
      if(version!==loadID)return;
    }
    navigation();
    $main.innerHTML=({home,arxiv,search:searchPage,jobs,samples:samplePage})[page]();
    if(page==='samples')updateSelection();
    if(page==='search')return find();
    if(page==='home'){
      const r=await api('search',{...fields(),graph:'papers',limit:5});
      if(version===loadID)$('preview').innerHTML=r.results.map(paperLine).join('')||empty('主库还没有可读论文','点击上方年份开始采集，或导入独立测试包的副本。',btn('打开独立测试集','samples'));
    }
  }catch(e){if(version===loadID)$main.innerHTML=err(e)+btn('重新读取','reload')}
}
// Keep the final update visible even while a keyboard user is inspecting a task.
function refreshPanel(id,content){
  const panel=$(id);
  if(!panel)return;
  const focus=panel.contains(document.activeElement)?document.activeElement:null;
  const key=el=>el.closest('[data-job]')?.dataset.job;
  const open=new Set(Array.from(panel.querySelectorAll('details[open]'),key));
  panel.innerHTML=content();
  for(const el of panel.querySelectorAll('details'))el.open=open.has(key(el));
  if(!focus)return;
  const match=Array.from(panel.querySelectorAll('button,select,summary')).find(el=>
    el.tagName===focus.tagName&&el.id===focus.id&&key(el)===key(focus)&&
    el.dataset.action===focus.dataset.action&&el.dataset.id===focus.dataset.id);
  match?.focus({preventScroll:true});
}
let polling=false;
async function poll(){
  if(polling||!statusData||busy)return;
  polling=true;
  try{
    const before=JSON.stringify(statusData.jobs);
    const beforeAI=JSON.stringify(statusData.ai);
    await refresh();
    if($('aiStatus')&&beforeAI!==JSON.stringify(statusData.ai))$('aiStatus').innerHTML=aiStatus();
    if(before!==JSON.stringify(statusData.jobs)){
      navigation();
      refreshPanel('jobsList',jobsList);
      refreshPanel('currentTask',currentPanel);
      refreshPanel('calendar',calendar);
      if(dlg.open&&$('insideJob')){
        refreshPanel('insideJob',()=>jobCard(statusData.jobs.find(j=>j.id===modalJob),true));
      }
      if(dlg.open&&$('items'))itemResults();
      if(page==='arxiv'&&!dlg.open&&!statusData.jobs.some(active))render();
    }
    if(!dlg.open&&['home','search'].includes(page)&&summary&&summary.release!==statusData.releases[dataset]){
      if(page==='search'&&$('q'))query=$('q').value.trim();
      offset=0;summary=null;render();
      if(page==='search')toast('主库已更新，正在读取新发布。');
    }
  }catch{
    $('connection').textContent='本地服务断开';$('dot').classList.add('off');
  }finally{polling=false}
}
document.addEventListener('click',ev=>{
  if(ev.target.closest('.skip')){ev.preventDefault();$main.focus();return}
  const button=ev.target.closest('[data-action]');
  if(!button)return;
  if(button.dataset.action==='reload')return location.reload();
  handle(button);
});
document.addEventListener('submit',ev=>{
  ev.preventDefault();
  if(ev.target.id==='global'){openGraph('all',$('globalInput').value.trim());$('globalInput').value=''}
  if(ev.target.id==='find'){query=$('q').value.trim();offset=0;find()}
  if(ev.target.id==='confirm')submit(operation);
  if(ev.target.id==='itemForm'){itemQuery=$('itemQ').value;itemState=$('itemState').value;itemPage=0;itemResults()}
});
document.addEventListener('input',ev=>{
  if(ev.target.id==='sampleQ')$('sampleRows').innerHTML=sampleRows(ev.target.value);
});
document.addEventListener('change',async ev=>{
  const el=ev.target;
  if(el.dataset.paper){if(el.checked)selected.add(el.dataset.paper);else selected.delete(el.dataset.paper);updateSelection()}
  if(el.id==='scope'){
    scope=el.value;
    try{await refresh();render()}catch(e){toast(e.message)}
  }
  if(el.id==='kind'){
    kind=el.value;query=$('q').value;offset=0;
    if(graph==='lemma')return go(graphRoute());
    find();
  }
  if(el.id==='itemState')$('itemForm').requestSubmit();
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!dlg.open&&root.classList.contains('drawer'))setRail(false,true);
  if(!dlg.open&&(e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){
    e.preventDefault();focusSearch();
  }
});
dlg.addEventListener('close',()=>{modalID++});
$('jobsBtn').addEventListener('click',()=>go('jobs'));
$('workspaceInfo').addEventListener('click',()=>{if(statusData)workspaceInfo()});
$('themeBtn').addEventListener('click',()=>{
  const next=root.dataset.theme==='dark'?'light':'dark';
  applyTheme(next);preference('theme',next);
});
$('railBtn').addEventListener('click',()=>{
  const show=$('side').inert;
  setRail(show,true);
  if(!mobile.matches)preference('rail',show?'shown':'hidden');
});
for(const id of ['closeSide','scrim'])$(id).addEventListener('click',()=>setRail(false,true));
mobile.addEventListener('change',syncRail);
$('searchBtn').addEventListener('click',focusSearch);
$('reload').addEventListener('click',async()=>{
  $('reload').disabled=true;
  try{
    await refresh();
    samples=await api('samples');
    if($('q'))query=$('q').value.trim();
    summary=null;
    await render();
  }catch(e){toast(e.message)}
  finally{$('reload').disabled=false}
});
$('side').addEventListener('click',ev=>{
  const link=ev.target.closest('a[href]');
  if(!link||ev.metaKey||ev.ctrlKey||ev.shiftKey||ev.altKey)return;
  if(mobile.matches)setRail(false,true);
  if(link.hash.startsWith('#search/')){
    ev.preventDefault();
    openGraph(link.hash.split('/')[1]);
  }
});
window.addEventListener('hashchange',()=>{if(statusData)render()});
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
if(!/Mac|iPhone|iPad/.test(navigator.platform))document.querySelector('#global kbd').textContent='Ctrl K';
applyTheme(root.dataset.theme);
syncRail();
async function init(){
  try{
    await refresh();
    samples=await api('samples');
    await render();
    setInterval(poll,2200);
  }catch(e){$main.innerHTML=err(e)+btn('重新连接','reload')}
}
init();
});
