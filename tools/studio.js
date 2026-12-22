// Build the Studio around the original controls so device and scene handlers
// retain their original elements. The headless encoder needs none of this UI.
function refreshStudio(){
 if(refreshStudio.render)refreshStudio.render()
}
function setupStudio(){
 if(renderOnly||refreshStudio.render)return;
 const body=document.body,header=document.querySelector('header'),player=document.querySelector('.panel');
 const nav=document.createElement('nav'),board=document.createElement('main'),shelf=document.createElement('aside'),stage=document.createElement('div');
 body.classList.add('vfdStudio');
 header.className='studioHeader';
 header.firstElementChild.innerHTML='<i class="pixelP" aria-hidden="true"></i><h1>Phosphor <small>4.0</small></h1>';
 nav.setAttribute('aria-label','Studio tools');
 nav.innerHTML='<button id="studioPacks"><svg viewBox="0 0 24 24"><path d="M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5"/></svg>Packs</button><button id="studioPlaylist"><svg viewBox="0 0 24 24"><path d="M3 6h17M3 12h10M3 18h10M17 11l5 4-5 4z"/></svg>Playlist</button><button id="studioDevice"><svg viewBox="0 0 24 24"><path d="M8 3v6m8-6v6M5 9h14v2a7 7 0 0 1-14 0ZM12 18v4"/></svg>Device</button><button id="studioDownload" title="Download Phosphor for offline use"><svg viewBox="0 0 24 24"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>Offline</button>';
 header.append(nav);
 board.className='studioBoard';shelf.className='studioShelf';stage.className='studioStage';
 header.after(board);board.append(shelf,stage);
 shelf.innerHTML='<div class="shelfTitle"><h2>Scenes</h2><span id="sceneCount"></span></div><input id="sceneSearch" type="search" aria-label="Search all scenes" placeholder="Find a scene or category" autocomplete="off"><div class="shelfFilters"><details id="groupMenu"><summary><span id="groupName"></span></summary><div class="groupList"><button id="showEverything">All scenes</button></div></details><button id="showSaved" aria-pressed="false" title="Show favorite scenes">★ Saved</button></div>';
 shelf.querySelector('.groupList').append($('categories'));
 shelf.append($('modes'));
 shelf.insertAdjacentHTML('beforeend','<div id="emptyLibrary" hidden></div><div class="shelfFooter"><button id="browsePacks">Browse packs <span aria-hidden="true">→</span></button></div>');
 $('studioPacks').onclick=$('browsePacks').onclick=()=>openPacks();
 $('studioDownload').onclick=()=>downloadStudio();
 function reveal(id){
  const target=$(id);
  if(target){
   target.open=true;
   target.scrollIntoView({block:'start'});
   target.querySelector('summary')?.focus({preventScroll:true})
  }
 }
 $('studioPlaylist').onclick=()=>reveal('playlistPanel');
 $('studioDevice').onclick=()=>reveal('displaySetup');
 $('badge').onclick=e=>{e.preventDefault();reveal('displaySetup')};
 if(!onBridge&&location.hash!=='#displaySetup')$('displaySetup').open=false;
 stage.append(player);
 const top=player.querySelector('section'),screen=document.createElement('div');
 screen.className='stickyScreen';
 stage.prepend(screen);screen.append(top,player.querySelector('article'));
 if(typeof ResizeObserver==='function')new ResizeObserver(()=>{
  stage.style.setProperty('--preview-height',Math.ceil(screen.getBoundingClientRect().height)+'px')
 }).observe(screen);
 top.className='studioTitle';
 top.insertAdjacentHTML('afterbegin','<div class="studioName"><div id="sceneLabel"></div><div class="sceneTitle"><button id="favorite" aria-pressed="false"></button></div></div>');
 top.querySelector('.sceneTitle').prepend($('now'));
 top.append($('badge'));
 const tune=$('tune');
 tune.insertAdjacentHTML('beforeend','<div class="tuneMore"><button id="toggleTune" aria-controls="extraTune" aria-expanded="false">Time &amp; brightness</button></div><div id="extraTune" hidden></div>');
 $('extraTune').append($('length').parentNode,$('limit').parentNode);
 tune.querySelector('.tuneMore').append($('resetTune'));
 $('toggleTune').onclick=()=>{
  $('extraTune').hidden=!$('extraTune').hidden;
  $('toggleTune').setAttribute('aria-expanded',!$('extraTune').hidden)
 };
 player.querySelector('.transport').insertAdjacentHTML('beforeend','<button id="toggleActive">Add to playlist</button>');
 const actions=document.querySelector('.actions');
 player.append($('desc'));
 const next=$('next');actions.append(next);
 stage.append(actions,$('stats'));
 const preferences=document.createElement('div');
 preferences.className='studioPreferences';
 for(const el of [...body.children])if(el.tagName==='DETAILS')preferences.append(el);
 stage.append(preferences);
 let filter='group';
 let saved;
 try{saved=new Set(JSON.parse(localStorage.getItem('phosphor4Favorites')||'[]'))}catch{saved=new Set()}
 const key=i=>i<72?String(i):'pack/'+packMap.get(i).spec.id;
 const menu=$('groupMenu'),search=$('sceneSearch');
 function selectFilter(value){
  search.value='';menu.open=false;filter=value;$('modes').scrollTop=0;refreshStudio()
 }
 refreshStudio.clear=()=>selectFilter('group');
 $('showEverything').onclick=()=>selectFilter('all');
 $('showSaved').onclick=()=>selectFilter(filter==='saved'?'group':'saved');
 $('categories').addEventListener('click',e=>{if(e.target.closest('button'))selectFilter('group')});
 document.addEventListener('click',e=>{
  if(menu.open&&!menu.contains(e.target))menu.open=false
 });
 menu.addEventListener('keydown',e=>{
  if(e.key==='Escape'){menu.open=false;menu.querySelector('summary').focus()}
 });
 search.oninput=()=>{$('modes').scrollTop=0;refreshStudio()};
 function syncAudioBadge(){
  $('audioBadge').hidden=mode!==6&&$('audioBadge').textContent!=='LIVE AUDIO'
 }
 new MutationObserver(syncAudioBadge).observe($('audioBadge'),{childList:true});
 $('favorite').onclick=()=>{
  const name=key(mode);if(saved.has(name))saved.delete(name);else saved.add(name);
  try{localStorage.setItem('phosphor4Favorites',JSON.stringify([...saved]))}catch{}
  refreshStudio()
 };
 $('modes').addEventListener('click',e=>{
  if(e.target.closest('button')&&matchMedia('(max-width:780px)').matches&&screen.getBoundingClientRect().top<0)screen.scrollIntoView({block:'start'})
 });
 let previous=-1;
 refreshStudio.render=()=>{
  syncAudioBadge();
  const q=search.value.trim().toLowerCase(),group=categories[category],favorite=saved.has(key(mode));
  $('groupName').textContent=filter==='all'||q?'All scenes':group[0];
  $('showSaved').setAttribute('aria-pressed',filter==='saved'&&!q);
  $('showEverything').classList.toggle('selected',filter==='all'||!!q);
  $('sceneLabel').textContent=mode>=72?'Animation pack':(group[1].includes(mode)&&group[0]!=='Premiere'?group:categories.find(([n,a])=>n!=='Premiere'&&a.includes(mode))||group)[0];
  $('favorite').setAttribute('aria-pressed',favorite);
  $('favorite').textContent=favorite?'★':'☆';
  $('favorite').title=favorite?'Remove from favorites':'Save to favorites';
  $('favorite').setAttribute('aria-label',$('favorite').title);
  let visible=0,active;
  [...$('modes').children].forEach((b,i)=>{
   const groups=categories.filter(g=>g[1].includes(i)).map(g=>g[0]).join(' ');
   const star=saved.has(key(i));
   const show=q?(names[i]+' '+groups+' '+(notes[i]||'')).toLowerCase().includes(q):filter==='saved'?star:filter==='all'||group[1].includes(i);
   b.hidden=!show;b.classList.toggle('starred',star);
   b.setAttribute('aria-current',i===mode);
   if(show)visible++;
   if(i===mode&&show)active=b
  });
  $('sceneCount').textContent=visible+' / '+names.length;
  $('reel').textContent='Play '+group[0];
  $('emptyLibrary').hidden=!!visible;
  $('emptyLibrary').textContent=q?'No matches. Try another search.':filter==='saved'?'Use the star beside a scene title to save it here.':'Browse packs to add scenes.';
  if(active&&previous!==mode){
   const box=$('modes'),r=active.getBoundingClientRect(),area=box.getBoundingClientRect();
   if(r.top<area.top||r.bottom>area.bottom)box.scrollTop+=r.top-area.top
  }
  previous=mode
 };
 refreshStudio()
}
