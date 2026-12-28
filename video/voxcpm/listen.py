"""Create an offline, line-synchronized comparison for the Chapter 37 recordings."""
import json
import os
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / 'out'
DEST = OUT / 'ch37v'
TRIAL = OUT / 'tts-trial'
BATCH = TRIAL / 'batch/ep37/b8'
CAST = dict(n='旁白', tang='唐川', gu='顾宁', lin='林微', zhao='赵磊', li='李航',
            teacher='评委老师', liang='梁教授', wang='王教授', zhou='周序', xu='许嘉言')


def timeline(folder):
    return json.loads((folder / 'timeline.js').read_text('utf8').removeprefix('window.TL='))['lines']


lines = timeline(DEST)
actors = {line['id']: [] for line in lines}
for group in json.loads((TRIAL / 'ch37/plan.json').read_text('utf8')):
    for part in group:
        actors[part['id']].append(CAST[part['who']])
tracks = []
for name, folder, audio in [('批量 · 8 条', BATCH, 'voice.mp3'), ('逐条 · 原配音', DEST, 'voice.mp3'),
                            ('逐条 · 含音效', DEST, 'mix.mp3'), ('旧版 · Edge', DEST, 'old.mp3')]:
    tl = timeline(OUT / 'ch37' if audio == 'old.mp3' else folder)
    assert [(l['id'], l['text']) for l in tl] == [(l['id'], l['text']) for l in lines]
    assert (folder / audio).is_file()
    tracks.append(dict(name=name, src=Path(os.path.relpath(folder/audio, DEST)).as_posix(),
                       times=[l['t0'] for l in tl]))
data = dict(tracks=tracks, lines=[dict(id=l['id'], text=l['text'], who=' · '.join(actors[l['id']])) for l in lines])
page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>第 37 集 · 配音对听</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f5f3ed;color:#182e2a;font:16px/1.65 "Microsoft YaHei",sans-serif}
main{max-width:900px;margin:auto;padding:22px 20px 90px}small,time{font:14px/1.7 Consolas,monospace;letter-spacing:.04em;color:#36675d}
h1{font:700 clamp(22px,4vw,32px)/1.5 "SimSun",serif;margin:3px 0 16px}button,input{font:inherit;color:inherit}
button{cursor:pointer;background:transparent;border:1px solid #b7c7bc;border-radius:7px;padding:7px 12px}button:hover{background:#e4ede5}
button[aria-pressed=true]{background:#184c42;border-color:#184c42;color:white}
nav,aside{display:flex;flex-wrap:wrap;gap:6px}nav button{flex:auto;font-weight:bold}aside button{border:0;color:#245e52;background:#e2ebe2;font-size:14px}
section{position:sticky;top:0;background:#f5f3ed;z-index:2;padding:10px 0 12px;border-bottom:1px solid #99afa6}
audio{width:100%;height:40px;margin:12px 0 4px}p{margin:6px 0 14px;font-size:14px;color:#48615c}
input{width:100%;background:#fffefa;border:1px solid #b7c7bc;border-radius:7px;padding:8px 12px;margin-top:14px}
article button{display:grid;width:100%;align-items:start;grid-template-columns:65px minmax(85px,17%) 1fr;gap:10px;padding:14px 5px;text-align:left;border:0;border-bottom:1px solid #d2dcd3;border-radius:0}
article button.active{background:#f8e7bd}article b{font-size:14px;color:#275c50}#now{font-size:14px;color:#2e6056;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media(max-width:580px){article button{grid-template-columns:58px 1fr;gap:4px}article span{grid-column:1/-1}nav button{flex-basis:45%;font-size:14px}main{padding:12px}}
</style><main><small>GPT–2013　 /　 第 37 集　 /　 配音对听</small><h1>收官的棋盘，最后一场答辩</h1>
<section><nav></nav><audio controls preload="metadata"></audio><div id="now"></div></section>
<p>点台词直接播放。切换版本后从当前句开头重听。前三轨使用 VoxCPM2，第四轨是原先的单人配音。</p>
<aside></aside>
<input type="search" placeholder="搜索角色、台词或编号" aria-label="搜索角色或台词"><article></article>
<script>
const {tracks,lines}=DATA;
const el=q=>document.querySelector(q),audio=el('audio'),article=el('article'),nav=el('nav');
const fmt=t=>[Math.floor(t/60),Math.floor(t%60)].map(x=>String(x).padStart(2,'0')).join(':' );
let track=0,current=0;
const btn=(text,action)=>{const b=document.createElement('button');b.textContent=text;b.onclick=action;return b};
const items=lines.map((l,i)=>{
 const b=btn('',()=>jump(i));for(const [tag,s] of [['time',''],['b',l.who],['span',l.text]]){const a=document.createElement(tag);a.textContent=s;b.append(a)}
 article.append(b);return b});
function mark(i){items[current].classList.remove('active');current=i;items[i].classList.add('active');
 el('#now').textContent=lines[i].id+'　'+lines[i].who+'　'+lines[i].text}
function jump(i,play=true){mark(i);audio.currentTime=tracks[track].times[i];if(play)audio.play().catch(e=>{if(e.name!=='AbortError')el('#now').textContent=e.message})}
function choose(k,init=false){
 const play=!audio.paused,rate=audio.playbackRate;track=k;
 [...nav.children].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===k)));
 items.forEach((b,i)=>b.firstChild.textContent=fmt(tracks[k].times[i]));
 audio.src=tracks[k].src;audio.playbackRate=rate;if(!init)jump(current,play);else mark(0)
}
tracks.forEach((t,k)=>nav.append(btn(t.name,()=>choose(k))));
for(const [id,s] of [['p02.1','TX1'],['p07.0','唐川与顾宁'],['p17.1','棋笥 ①'],['p24','棋笥 ②'],['p37.1','一行落款'],['p50','答辩问答'],['p70.0','王教授与周序'],['p75.0','许嘉言'],['p80.0','林微'],['p80.1','一块儿'],['p91','片尾年份']]){
 const i=lines.findIndex(l=>l.id===id);el('aside').append(btn(s,()=>jump(i)))}
audio.ontimeupdate=()=>{const idx=tracks[track].times.findLastIndex(t=>t<=audio.currentTime+.005);if(idx>=0&&idx!==current)mark(idx)};
el('input').oninput=e=>{const q=e.target.value.trim().toLowerCase();items.forEach((b,i)=>b.style.display=(lines[i].id+lines[i].text+lines[i].who).toLowerCase().includes(q)?'':'none')};
choose(0,true)
</script></main></html>"""
(DEST / '试听.html').write_text(page.replace('DATA', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')), 'utf8')
