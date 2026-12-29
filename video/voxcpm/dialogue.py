"""Build an offline dialogue index. Compare dry takes and jump to the released mix."""
from collections import Counter
import html
import json
import re
from release import OUT, SCENES, read

NAMES = dict(zhou='周序', lin='林微', mother='周母', xu='许嘉言', liu='老刘', zhao='赵磊',
             li='李航', gu='顾宁', tang='唐川', wang='王教授', liang='梁教授',
             teacher='女老师', chen='陈骁', sun='孙浩', meng='孟瑶', song='宋驰',
             boss='老板或合伙人', man='其他成年男性', boy='其他男生', girl='其他女生',
             woman='其他成年女性', ai='智能助手', father='周父')


def collect():
    for scene in SCENES:
        path = OUT/scene
        first = OUT/'首版'/scene
        old = read(first/'plan.json')
        now = read(path/'plan.json')
        tl = {x['id']:x for x in read(path/'timeline.js')['lines']}
        before = {x['id']:x['text'] for x in read(first/'timeline.js')['lines']}
        if len(old) != len(now):
            raise ValueError(f'{scene} grouping changed')
        for i, group in enumerate(now):
            who = group[0]['who']
            if who == 'n':
                continue
            def spans(g):
                # Pacing edits can change the number of punctuation marks.
                return [(x['id'], x['a'], x['who'],
                         re.sub(r'\W+', '', tl[x['id']]['text'][x['a']:x['b']])) for x in g]
            # A line rewritten in the book since the first edition only has to keep its speaker.
            rewritten = any(before.get(x['id']) != tl[x['id']]['text'] for x in group)
            same = [(x['id'], x['who']) for x in group] == [(x['id'], x['who']) for x in old[i]]
            if not same or not rewritten and spans(group) != spans(old[i]):
                raise ValueError((scene, i, 'different lines'))
            voice = f'{scene}/seg/{i:03}.wav'
            for root in [OUT, OUT/'首版']:
                if not (root/voice).is_file():
                    raise FileNotFoundError(root/voice)
            words = [w['t'] for p in group for w in tl[p['id']]['words'] if p['a'] <= w['a'] < p['b']]
            start = min(words) if words else tl[group[0]['id']]['t0']
            text = ''.join(tl[p['id']]['text'][p['a']:p['b']] for p in group)
            yield dict(s=scene, i=i, who=NAMES[who], text=text, wav=voice,
                       start=round(max(0, start-.25), 2), time=f'{int(start//60):02}:{int(start%60):02}')


PAGE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GPT-2013 · 角色对白</title>
<style>
*{box-sizing:border-box}body{max-width:990px;margin:auto;padding:26px 18px;color:#f4f1eb;background:#101722;font:16px/1.7 system-ui,sans-serif}
h1{font-size:28px;margin:10px 0 4px}p{margin:5px 0 14px}a{color:#9fdfce;text-underline-offset:4px}
small,label,output{color:#b5c5d5;font-size:14px}header,.line,nav,.tools{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header,.line{justify-content:space-between}.line strong{font-size:18px;color:#ffd39a}
nav{background:#101722;position:sticky;top:0;padding:10px 0;border-bottom:1px solid #405267;z-index:1}
input,select,button{padding:8px 12px;color:inherit;background:#1c2a3b;border:1px solid #435670;border-radius:7px;font:inherit;max-width:100%}
button{cursor:pointer}input{min-width:145px;flex:1}audio{width:100%;height:42px}article{border-bottom:1px solid #354558;padding:18px 4px}
article.playing{background:#152938}article p{white-space:pre-wrap;overflow-wrap:anywhere}.tools button:first-child{color:#102334;background:#a5e4d3}
button:hover,button:focus-visible{outline:2px solid #ffd39a}button:disabled{opacity:.45}#status{margin:2px 0}#now{width:100%}
</style>
<header><h1>角色对白</h1><div><a href="播放.html">播放全集</a>　<a href="听审.html">读音听审</a></div></header>
<p>同一句可分别听首版和新版的合成原声。点击时间可跳到新版视频，听它和前后台词、音效连起来的效果。</p>
<nav>
<select id="ep" aria-label="集数"><option value="">全部集数</option>__EP__</select>
<select id="who" aria-label="角色"><option value="">全部角色</option>__CAST__</select>
<input id="search" type="search" placeholder="搜索台词" aria-label="搜索台词">
<button id="phone">第 41 集母子通话</button><button id="reset">重置</button>
<div id="now"><div id="status"><output></output>　<small id="label"></small></div>
<audio controls preload="none"></audio></div></nav>
<main></main><button id="more">再显示 40 组</button>
<script>
const rows=__ROWS__, q=s=>document.querySelector(s), main=q('main'),player=q('audio');
let phone=false, found=[], shown=0, current=null;
function make(tag,parent,txt){let n=document.createElement(tag);parent.append(n);n.textContent=txt;return n}
function listen(r,a,first){
 if(current)current.classList.remove('playing');
 current=a;a.classList.add('playing');
 q('#label').textContent='第 '+Number(r.s.slice(2))+' 集 · '+r.time+' · '+r.who+' · '+(first?'首版':'新版');
 player.src=(first?'首版/':'')+r.wav;
 player.play().catch(e=>{if(e.name!=='AbortError')q('#label').textContent='请检查原声文件或点击播放键'});
}
function more(){
 for(const r of found.slice(shown,shown+40)){
  const el=make('article',main,''), line=make('div',el,'');line.className='line';
  make('strong',line,r.who);make('small',line,'第 '+Number(r.s.slice(2))+' 集　·　第 '+r.i+' 组');
  make('p',el,r.text);
  const bar=make('div',el,'');bar.className='tools';
  for(const f of [false,true])make('button',bar,f?'听首版':'听新版').onclick=()=>listen(r,el,f);
  const link=make('a',bar,'看成片 '+r.time+' ↗');
  link.href='final/'+r.s+'.mp4#t='+r.start;link.target='_blank';link.rel='noopener';link.onclick=()=>player.pause()
 }
 shown=main.children.length;q('#more').hidden=shown>=found.length;
}
function filter(){
 player.pause();player.removeAttribute('src');player.load();q('#label').textContent='';
 const s=q('#ep').value,who=q('#who').value,t=q('#search').value.trim().toLowerCase();
 found=rows.filter(r=>(!s||s===r.s)&&(!who||who===r.who)&&(!phone||r.s==='ch41'&&r.start>=630&&r.start<705)
 &&r.text.toLowerCase().includes(t));
 shown=0;main.replaceChildren();q('output').textContent=(phone?'母子通话 · ':'')+found.length+' 组对白';more();
 window.scrollTo(0,0)
}
function jump(on){
 q('#ep').value=on?'ch41':'';q('#who').value='';q('#search').value='';
 phone=on;filter()
}
for(let e of document.querySelectorAll('select,input'))e.oninput=()=>{phone=false;filter()};
q('#more').onclick=more;q('#phone').onclick=()=>jump(true);q('#reset').onclick=()=>jump(false);
jump(true);
</script></html>"""


if __name__=='__main__':
    data=list(collect())
    count=Counter(row['who'] for row in data)
    cast=''.join(f'<option value="{html.escape(name)}">{html.escape(name)}（{count[name]}）</option>'
                 for name in NAMES.values() if count[name])
    eps=''.join(f'<option value="{s}">第 {int(s[2:])} 集</option>' for s in SCENES)
    raw=json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')
    page=PAGE.replace('__CAST__',cast).replace('__EP__',eps).replace('__ROWS__',raw)
    (OUT/'角色对白.html').write_text(page,'utf8')
    print(len(data),'dialogue groups',len(count),'voice labels')
