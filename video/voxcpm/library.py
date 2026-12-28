"""Build 播放.html and 全集.m3u8 for the verified MP4s published by finish.py."""
import argparse
from html import unescape
import json
import math
from pathlib import Path
import re
import sys

VIDEO = Path(__file__).resolve().parents[1]
ROOT = VIDEO / 'out/vox'


def title(scene):
    number = int(scene[2:])
    html = (VIDEO / scene / 'index.html').read_text('utf8')
    match = re.search(r'<title>(.*?)</title>', html, re.I | re.S)
    candidate = unescape(match[1]).strip() if match else ''
    # Some chapters start with a volume heading. Compare the actual chapter heading.
    book = (VIDEO.parent / 'chapters' / f'{number}.md').read_text('utf8')
    heading = re.search(r'^#{1,6}\s+(第\S+章[ \t]+.+)$', book, re.M)
    if heading and candidate and candidate != heading[1].strip():
        raise ValueError(f'{scene} 分镜和原书章名不一致')
    name = candidate or (heading and heading[1].strip())
    if not name or '\n' in name:
        raise ValueError(f'{scene} 没有有效章名')
    return re.sub(r'^第\S+章\s+', '', name)


def episodes(root):
    # Only finish.verify publishes to final/. Do not pick up unverified working files.
    for movie in sorted((root / 'final').glob('ch[0-9][0-9].mp4')):
        if not movie.is_file() or not movie.stat().st_size:
            continue
        scene = movie.stem
        timeline = (root / scene / 'timeline.js').read_text('utf8')
        seconds = float(json.loads(timeline.removeprefix('window.TL='))['dur'])
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError(f'{scene} 时间轴时长异常')
        yield dict(no=scene[2:], name=title(scene), seconds=seconds,
                   src=movie.relative_to(root).as_posix())


def build(root):
    items = list(episodes(root))
    if not items:
        raise SystemExit(f'{root / "final"} 暂无已验收的成片')
    data = json.dumps(items, ensure_ascii=False).replace('<', r'\u003c')
    playlist = ['#EXTM3U']
    for item in items:
        playlist.extend([f'#EXTINF:{item["seconds"]:.3f},第 {item["no"]} 集 · {item["name"]}', item['src']])
    for name, text in [('全集.m3u8', '\n'.join(playlist) + '\n'), ('播放.html', PAGE.replace('__ITEMS__', data))]:
        dest = root / name
        tmp = dest.with_suffix(dest.suffix + '.tmp')
        tmp.write_text(text, encoding='utf8', newline='\n')
        tmp.replace(dest)
        print(dest)
    print(f'{len(items)} 集，共 {sum(row["seconds"] for row in items):.3f} 秒')


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GPT-2013 · 多人有声小说</title>
<style>
:root{color-scheme:dark;--ink:#f4f6f7;--dim:#a4b6c4;--edge:#2a3b4a;--accent:#9ae6da;--base:#0b131d}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;background:radial-gradient(ellipse at top left,#152837,transparent 68%) no-repeat,var(--base);
 min-height:100vh;color:var(--ink);font:16px/1.55 "Microsoft YaHei","PingFang SC",sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1480px,94%,max(1010px,145vh + 80px));margin:auto;padding:clamp(16px,3vh,42px) 0}
button,input,a{color:inherit;font:inherit}
button,a{display:inline-flex;gap:8px;align-items:center;justify-content:center;cursor:pointer;min-height:44px;
 background:transparent;border:1px solid var(--edge);padding:6px 14px;border-radius:9px;text-decoration:none}
button:disabled{opacity:.38;cursor:default}
:focus-visible{outline:3px solid #ffd589;outline-offset:2px}
button:enabled:hover,a:hover{background:#203646}
header,.brand,.tools,.nav,.section-head,.stats{display:flex;align-items:center;gap:12px}
header,.tools,.section-head{justify-content:space-between}
header{padding-bottom:clamp(16px,3vh,36px)}
.brand{font:700 25px/1.1 Georgia,serif;letter-spacing:.025em}
.brand svg{color:var(--accent)}
.brand small,.stats,.keymap,aside small{font:14px/1.5 "Microsoft YaHei","PingFang SC",sans-serif;color:var(--dim);letter-spacing:0}
.brand small{border-left:1px solid #415264;padding-left:12px}
.stats a{color:var(--ink);margin-left:8px}
.layout{display:grid;grid-template-columns:minmax(0,1fr) clamp(315px,28vw,396px);gap:clamp(18px,2vw,36px)}
section{min-width:0}
.screen{position:relative;overflow:hidden;aspect-ratio:16/9;background:#040811;border-radius:14px;box-shadow:0 16px 52px #02071038}
video,#cover,.art{display:block;width:100%;height:100%}
video:focus-visible,#cover:focus-visible{outline-offset:-4px}
#cover{position:absolute;inset:0;border:0;padding:0;border-radius:inherit;overflow:hidden}
.art{position:absolute;inset:0;pointer-events:none}
#start{display:flex;align-items:center;gap:10px;position:absolute;left:6%;bottom:11%;padding:12px 24px;
 border-radius:32px;background:#edfffbeF;color:#102b34;font-size:clamp(15px,1.35vw,19px);font-weight:bold;box-shadow:0 4px 24px #01091055}
#cover:hover #start{background:var(--accent)}
#start:before{content:"";border:7px solid transparent;border-width:7px 0 7px 11px;border-left-color:currentColor}
h1,h2,p{margin:0}
h1{margin:22px 0 16px;font:600 clamp(21px,2vw,30px)/1.4 "Noto Serif SC","Songti SC",SimSun,serif;
 display:flex;gap:14px;align-items:baseline}
#no{color:var(--accent);white-space:nowrap;font:600 15px/1.6 "Microsoft YaHei",sans-serif}
.tools{flex-wrap:wrap;border-top:1px solid var(--edge);padding-top:16px;gap:10px;font-size:15px}
.nav{gap:10px}
.tools svg,.stats svg{height:17px;width:17px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.switch{display:flex;align-items:center;gap:8px;cursor:pointer;min-height:44px}
.switch input{appearance:none;position:relative;margin:0;background:#526274;border:1px solid #89a0b2;width:36px;height:21px;border-radius:20px;cursor:pointer}
.switch input:before{content:"";position:absolute;left:3px;top:3px;width:13px;height:13px;border-radius:50%;background:white}
.switch input:checked{background:var(--accent);border-color:var(--accent)}
.switch input:checked:before{left:18px;background:#153542}
.keymap{display:flex;gap:18px;flex-wrap:wrap;margin-top:18px;font-size:13px}
kbd{font:13px/1.6 Consolas,monospace;border:1px solid var(--edge);border-bottom-width:2px;border-radius:5px;padding:2px 5px}
#notice{margin-top:12px;color:#ffda9e}
#notice a{border-color:#9b8055}
aside{display:flex;flex-direction:column;min-height:0;background:#111e2bbd;border:1px solid var(--edge);border-radius:14px;overflow:hidden}
.section-head{padding:18px 20px 13px}
h2{font-size:19px}
input[type=search]{border:1px solid #36495a;border-radius:8px;background:#0b1622;margin:0 16px 12px;padding:10px 12px;min-width:0}
input::placeholder{color:#95aabb}
#episodes{height:0;flex:auto;overflow:auto;scrollbar-color:#456074 transparent;scrollbar-width:thin;overscroll-behavior:contain}
.entry{position:relative;width:100%;border:0;border-top:1px solid #263744;border-radius:0;text-align:left;
 display:grid;gap:11px;grid-template-columns:24px 1fr auto;padding:14px 17px;min-height:62px;font-size:15px}
.entry:focus-visible{outline-offset:-3px}
.entry strong,.entry time{color:var(--dim);font:14px/1.5 Consolas,monospace}
.entry[aria-current]{background:#1d3942;box-shadow:inset 3px 0 var(--accent);color:#d2fff6}
.entry[aria-current] strong,.entry[aria-current] time{color:var(--accent)}
.entry i{position:absolute;bottom:0;left:0;height:2px;background:#75c0b5}
#empty{margin:12px 18px;color:var(--dim)}
@media(max-width:900px){
 main{max-width:780px;width:94%}
 .layout{display:block}
 aside{margin-top:22px}
 #episodes{height:auto;max-height:58vh;overscroll-behavior:auto}
 .keymap{display:none}
}
@media(max-width:600px){
 main{padding-top:12px}
 header{padding-bottom:12px;gap:8px}
 .brand{font-size:20px;gap:8px}
 .brand small,.stats a span{display:none}
 .stats{font-size:13px;gap:5px}
 .stats a{padding:0;width:44px;margin:0}
 h1{font-size:21px;display:block;margin:14px 0}
 #no{display:block;font-size:14px;margin-bottom:3px}
 #start{padding:8px 15px}
 .tools,.nav{font-size:14px;gap:6px}
 .tools{padding-top:10px}
 .nav button{padding:6px 9px;gap:3px}
 .switch{gap:6px}
 .entry{padding:13px;min-height:56px}
 aside{margin-top:14px}
}
@media(max-width:370px){#total{display:none}}
@media(forced-colors:active){.switch input{appearance:auto}.switch input:before{display:none}}
</style>
</head>
<body>
<main>
<header>
 <div class="brand">
  <svg width="33" height="32" viewBox="0 0 34 32" aria-hidden="true">
   <path d="M2 14v4m5-9v14m5-18v22m5-25v28m5-20v12m5-15v18m5-12v6" fill="none" stroke="currentColor" stroke-width="2.7" stroke-linecap="round"/>
  </svg>GPT-2013<small>多人有声小说</small>
 </div>
 <div class="stats"><span id="total"></span>
  <a href="全集.m3u8" download="全集.m3u8" aria-label="下载全集播放列表，M3U8 格式">
   <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 5h13M3 10h8M3 15h5M16 9v8m-3-3 3 3 3-3"/></svg><span>播放列表</span>
  </a>
 </div>
</header>
<div class="layout">
<section aria-labelledby="heading">
 <div class="screen">
  <video controls playsinline preload="metadata" aria-labelledby="heading" tabindex="-1"></video>
  <button type="button" id="cover">
   <svg class="art" viewBox="0 0 960 540" aria-hidden="true">
    <defs>
     <linearGradient id="sky" x2="0" y2="1">
      <stop stop-color="#08172b"/><stop offset=".48" stop-color="#28506d"/><stop offset=".72" stop-color="#739daa"/><stop offset="1" stop-color="#fdc797"/>
     </linearGradient>
     <radialGradient id="glow"><stop stop-color="#ffeed3" stop-opacity=".55"/><stop offset="1" stop-color="#a4d9e9" stop-opacity="0"/></radialGradient>
     <linearGradient id="shade" x2="0" y2="1"><stop stop-color="#0b1b31" stop-opacity="0"/><stop offset="1" stop-color="#051020"/></linearGradient>
     <pattern id="glass" patternUnits="userSpaceOnUse" width="66" height="54">
      <path d="M0 2h9v14H0zm22 27h9v14h-9zm22-27h9v14h-9z" fill="#497183"/>
      <path d="M0 29h9v14H0zm44 0h9v14h-9z" fill="#182c43"/>
      <path d="M22 2h9v14h-9z" fill="#ffc889"/>
     </pattern>
     <pattern id="snow" patternUnits="userSpaceOnUse" width="271" height="159" patternTransform="rotate(7)">
      <g fill="#d8f6ff"><circle cx="18" cy="8" r="1.7"/><circle cx="162" cy="55" r="1.1"/><circle cx="55" cy="114" r="1.2"/>
       <circle cx="46" cy="37" r=".7"/><circle cx="221" cy="124" r="2.1"/><circle cx="132" cy="91" r="1.3"/>
       <circle cx="88" cy="144" r=".8"/><circle cx="193" cy="20" r="1.6"/><circle cx="251" cy="68" r=".8"/></g>
     </pattern>
     <g id="pine" fill="#081a2d">
      <path d="M0 0l-12 38 6-3-15 33 9-4-20 37 14-6-21 40H39L18 95l14 6-20-37 9 4L6 35l6 3Z"/>
      <path fill="#89a7ba" opacity=".65" d="M0 0l-12 38 9-16-1 15-17 31 14-15 3 9-13 23 17-18-4-24 7-13Z"/>
     </g>
     <g id="wing">
      <path d="M0 5h253v140H0z" fill="#142b44"/>
      <path d="M6 8h243v125H6z" fill="url(#glass)"/>
      <path d="M-3 5h258v5H-3z" fill="#a3bed0"/>
      <path d="M0 10h254v6H0z" fill="#0b2034"/>
     </g>
    </defs>
    <rect width="960" height="540" fill="url(#sky)"/>
    <circle cx="698" cy="165" r="212" fill="url(#glow)"/>
    <circle cx="698" cy="165" r="57" fill="#fff6da"/>
    <path d="M554 191q79-14 153 0t253-9v6q-111 21-241 11zM0 175q82 6 172-1l102 3q-101 8-274 5z" fill="#a8dbe6" opacity=".18"/>
    <path fill="#3a5c77" d="M0 276h90v10h40v-21h46v20h80v28h55v-51h40v21h48v-16h14v-28h33v36h36v19h150v-40h140v13h85v-28h93v160H0z"/>
    <use href="#wing" x="-10" y="289"/><use href="#wing" x="265" y="310"/>
    <use href="#wing" x="416" y="285"/><use href="#wing" x="734" y="285"/>
    <path d="M605 420V261h36v-23h30v-99h3v99h30v23h44v159z" fill="#11263d"/>
    <path d="M672 141h30l-5 7 5 9h-30z" fill="#d38c79"/>
    <path d="M599 261h155v5H599zm38-22h72v4h-72z" fill="#d4e1e3"/>
    <circle cx="674" cy="285" r="13" fill="#ffe4b5"/><path d="M674 275v10l6 4" stroke="#152740" stroke-width="2" fill="none"/>
    <path fill="#f6c786" d="M628 318h95v60h-95z"/>
    <path d="M626 315v70m16-70v70m17-70v70m17-70v70m17-70v70m17-70v70m16-70v70" stroke="#182c44" stroke-width="9"/>
    <path d="M603 310h146M615 382h125" stroke="#456480" stroke-width="6"/>
    <path d="M0 401q133-16 327 2t362-5q161-15 271-2v144H0z" fill="#7595ae"/>
    <path d="M0 419q304 5 538-7t422 11q-253-13-388 19t388 55v43H0z" fill="#4e6d89"/>
    <path d="M628 403q145-8 146 4t-125 28q62-20-21-32z" fill="#ffdea4" opacity=".45"/>
    <use href="#pine" transform="translate(880 220) scale(1.45)"/><use href="#pine" transform="translate(820 303) scale(.85)"/>
    <use href="#pine" transform="translate(944 145) scale(2.2)"/>
    <use href="#pine" transform="translate(52 216) scale(1.6)"/><use href="#pine" transform="translate(144 294)"/>
    <use href="#pine" transform="translate(382 297) scale(.93)"/>
    <path fill="url(#shade)" d="M0 279h960v261H0z"/>
    <rect width="960" height="540" fill="url(#snow)" opacity=".77"/>
    <path d="M0 490q135-5 362 29t598-20v41H0z" fill="#071729"/>
   </svg>
   <span id="start">开始播放</span>
  </button>
 </div>
 <p id="notice" role="status" hidden><span></span> <a target="_blank" rel="noopener">打开本集视频</a></p>
 <h1 id="heading" aria-live="polite"><span id="no"></span><span id="name"></span></h1>
 <div class="tools">
  <div class="nav">
   <button type="button" id="prev" aria-keyshortcuts="P"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m13 4-6 6 6 6"/></svg>上一集</button>
   <button type="button" id="next" aria-keyshortcuts="N">下一集<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m7 4 6 6-6 6"/></svg></button>
  </div>
  <label class="switch"><input type="checkbox" id="auto" role="switch" checked>自动连播</label>
 </div>
 <div class="keymap"><span><kbd>空格</kbd> 播放 / 暂停</span><span><kbd>←</kbd> <kbd>→</kbd> 快退 / 快进 10 秒</span><span><kbd>P</kbd> <kbd>N</kbd> 上一集 / 下一集</span></div>
</section>
<aside aria-labelledby="listTitle">
 <div class="section-head"><h2 id="listTitle">选集</h2><small id="count" role="status"></small></div>
 <input id="filter" type="search" aria-label="按集数或标题搜索" placeholder="搜索集数或标题" autocomplete="off">
 <div id="episodes"></div>
 <p id="empty" hidden>没有匹配的分集</p>
</aside>
</div>
</main>
<script>
'use strict';
const rows=__ITEMS__;
const $=id=>document.getElementById(id), video=document.querySelector('video');
const storage='GPT-2013.vox.playback';
let prefs={}, active=-1, ready=false;
try { prefs=JSON.parse(localStorage.getItem(storage)) || {}; } catch {}
const times=prefs.times || {};
$('auto').checked=prefs.auto!==false;
function save(){
  try {localStorage.setItem(storage, JSON.stringify({last:rows[active].no,times,auto:$('auto').checked}))} catch {}
}
function fmt(t){
  const total=Math.floor(t);
  return Math.floor(total/60)+':'+String(total%60).padStart(2,'0');
}
const minutes=Math.round(rows.reduce((sum,r)=>sum+r.seconds,0)/60);
$('total').textContent=rows.length+' 集 · '+(minutes>=60 ? Math.floor(minutes/60)+' 小时 ' : '')+minutes%60+' 分钟';
const buttons=rows.map((row,i)=>{
  const button=document.createElement('button');
  button.className='entry';
  button.innerHTML='<strong></strong><span></span><time></time><i aria-hidden="true"></i>';
  button.children[0].textContent=row.no;
  button.children[1].textContent=row.name;
  button.children[2].textContent=fmt(Math.round(row.seconds));
  button.onclick=()=>{select(i,true); if(matchMedia('(max-width:900px)').matches)video.scrollIntoView({block:'nearest'})};
  $('episodes').append(button);
  return button;
});
function update(i){
  const {no,name,seconds}=rows[i], t=Number(times[no]) || 0;
  buttons[i].lastChild.style.width=Math.min(100,t*100/seconds)+'%';
  buttons[i].setAttribute('aria-label','第 '+no+' 集，'+name+'，时长 '+fmt(Math.round(seconds))+(t>0?'，已播至 '+fmt(t):''));
}
buttons.forEach((_,i)=>update(i));
function reveal(){
  const list=$('episodes'), b=buttons[active];
  const offset=b.getBoundingClientRect().top-list.getBoundingClientRect().top;
  if(offset<0 || offset+b.offsetHeight>list.clientHeight)list.scrollTop+=offset-(list.clientHeight-b.offsetHeight)/2;
}
function filter(){
  const q=$('filter').value.trim().toLowerCase();
  let found=0;
  buttons.forEach((button,i)=>{
    button.hidden=!(rows[i].no.includes(q)||rows[i].name.toLowerCase().includes(q));
    if(!button.hidden)found++;
  });
  $('empty').hidden=!!found;
  $('count').textContent=found+' 集';
  if(!q && active>=0)reveal();
}
$('filter').oninput=filter;
$('auto').onchange=save;
function remember(){
  if(!ready || video.error)return;
  times[rows[active].no]=video.ended?0:video.currentTime;
  if(!$('cover').hidden)startLabel(video.currentTime);
  update(active);
  save();
}
function startLabel(t){
  $('start').textContent=t>=1?'继续播放 '+fmt(t):'开始播放';
}
function notice(message){
  $('notice').firstElementChild.textContent=message;
  $('notice').hidden=false;
}
function play(){
  const index=active;
  video.play().catch(error=>{
    if(index!==active || error.name==='AbortError' || video.error)return;
    $('cover').hidden=false;
    notice('浏览器暂停了播放，点击画面继续。');
  });
}
function select(i,run){
  if(!rows[i])return;
  if(active===i){play();return}
  if(active>=0){
    remember();
    buttons[active].removeAttribute('aria-current');
  }
  ready=false;
  const rate=video.playbackRate, row=rows[i], t=Number(times[row.no]);
  const start=t>0 && t<row.seconds?t:0;
  active=i;
  buttons[i].setAttribute('aria-current','true');
  $('prev').disabled=i===0;
  $('next').disabled=i===rows.length-1;
  $('no').textContent='第 '+row.no+' 集';
  $('name').textContent=row.name;
  document.title=row.name+' · GPT-2013';
  $('notice').hidden=true;
  $('notice').lastElementChild.href=row.src;
  $('cover').hidden=false;
  startLabel(start);
  if($('filter').value && buttons[i].hidden)$('filter').value='';
  filter();
  video.tabIndex=-1;
  video.src=row.src;
  video.onloadedmetadata=()=>{
    if(start>0 && start<video.duration)video.currentTime=start;
    video.playbackRate=rate;
    ready=true;
  };
  save();
  if(run)play();
}
video.onplaying=()=>{
  if($('cover').contains(document.activeElement))video.focus({preventScroll:true});
  video.tabIndex=0;
  $('cover').hidden=true;
  $('notice').hidden=true;
};
video.onerror=()=>notice('无法播放本集，请检查视频文件或尝试其他播放器。');
video.ontimeupdate=()=>{
  if(ready && Math.abs(video.currentTime-(times[rows[active].no]||0))>2)remember();
};
video.onpause=video.onseeked=remember;
video.onended=()=>{
  remember();
  if($('auto').checked)select(active+1,true);
};
window.addEventListener('pagehide',remember);
document.addEventListener('visibilitychange',()=>{if(document.hidden)remember()});
$('cover').onclick=play;
$('prev').onclick=()=>select(active-1,true);
$('next').onclick=()=>select(active+1,true);
document.addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||e.defaultPrevented||e.target===$('filter'))return;
  const key=e.key.toLowerCase();
  if(key==='p'||key==='n'){
    e.preventDefault();
    if(!e.repeat)select(active+(key==='p'?-1:1),true);
  }else if(key===' ' && !e.target.closest('input,button,a,video')){
    e.preventDefault();
    if(!e.repeat)video.paused?play():video.pause();
  }else if((key==='arrowleft'||key==='arrowright') && ready && !e.target.closest('input')){
    e.preventDefault();
    video.currentTime=Math.max(0,Math.min(video.duration, video.currentTime+(key==='arrowleft'?-10:10)));
  }
});
select(Math.max(0,rows.findIndex(row=>row.no===prefs.last)),false);
</script>
</body>
</html>
"""


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, default=ROOT, help='Directory containing final/ and chNN/timeline.js')
    build(cli.parse_args().root)
