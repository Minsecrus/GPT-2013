"""Build a local listening log with short excerpts from the speech tracks."""
import argparse
import csv
import html
import json
from pathlib import Path
import wave

from release import OUT, SCENES, read

REV = OUT/'review'
ORIG = OUT/'首版'


def timecode(t):
    return f'{int(t//60):02}:{t%60:04.1f}'


def coverage(data, seconds):
    edge = 0
    for start, end in sorted(data['listened']+data.get('silence', [])):
        if not (0 <= start < end <= seconds+.05 and start <= edge+.002):
            raise ValueError((data['scene'], 'gap or invalid range', edge, start, end, seconds))
        edge = max(edge, end)
    if abs(seconds-edge) > .05:
        raise ValueError((data['scene'], 'missing ending', edge, seconds))


def excerpt(folder, name, time):
    src = folder/'voice.wav'
    dest = REV/'clips'/f'{folder.name}-{name}.wav'
    if not dest.exists() or dest.stat().st_mtime_ns < src.stat().st_mtime_ns:
        with wave.open(str(src)) as a, wave.open(str(dest), 'wb') as b:
            rate = a.getframerate()
            a.setpos(max(0, round((time-2.5)*rate)))
            b.setparams(a.getparams())
            b.writeframes(a.readframes(rate*6))
    return dest.relative_to(OUT).as_posix()


def lines(timeline):
    return {x['id']: x for x in timeline['lines']}


def corresponding(old, new, t):
    # Retakes have different pacing. Locate the same original character on both timelines.
    before, after = old['words'], new['words']
    word = min(before,key=lambda w:abs(w['t']-t))
    target = min(after,key=lambda w:abs(w['a']-word['a']))
    return max(new['t0'],min(new['t1'],target['t']+t-word['t']))


def collect(partial):
    base = ORIG if (ORIG/'验收.json').exists() else OUT
    results = read(REV/'results.json') if (REV/'results.json').exists() else {}
    rows, duration, scenes = [], 0, []
    (REV/'clips').mkdir(exist_ok=True)
    for scene in SCENES:
        path = REV/f'{scene}.json'
        if partial and not path.is_file():
            continue
        data = read(path)
        if data['scene'] != scene:
            raise ValueError(path)
        tl = read(base/scene/'timeline.js')
        coverage(data, tl['dur'])
        scenes.append(scene)
        duration += tl['dur']
        old = lines(tl)
        changed = base != OUT and not (base/'final'/f'{scene}.mp4').samefile(OUT/'final'/f'{scene}.mp4')
        new = lines(read(OUT/scene/'timeline.js')) if changed else old
        for x in sorted(data['issues'], key=lambda y:y['time']):
            idx, t = x['id'], x['time']
            if idx not in old or not 0 <= t <= tl['dur']:
                raise ValueError((scene,x))
            if not old[idx]['t0']-1 <= t <= old[idx]['t1']+1:
                print('Check timestamp',scene,idx,t,old[idx]['t0'],old[idx]['t1'])
            key = f'{scene}/{idx}/{t}'
            result = results.get(key, x.get('decision','待复核' if x['confidence']=='medium' else '待处理'))
            status, _, comment = result.partition('，')
            clip = excerpt(base/scene, f'{round(t*1000)}-a', t)
            current = corresponding(old[idx],new[idx],t) if changed else t
            after = excerpt(OUT/scene, f'{round(t*1000)}-b', current) if changed else ''
            rows.append(dict(集号=scene,首版位置=timecode(t),台词=idx,原词=x['word'],首版听感=x['got'],
                             目标=x['want'],把握='较高' if x['confidence']=='high' else '待核',
                             处理=status,复核说明=comment,备注=x['note'],首版秒=t,当前秒=round(current,3),首版片段=clip,
                             当前片段=after,编号=key))
    return rows, duration, scenes, base


HEAD = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GPT-2013 · 逐集听审</title><style>
*{box-sizing:border-box}body{margin:auto;max-width:960px;padding:24px;background:#101722;color:#f5f1e6;font:16px/1.65 system-ui,sans-serif}
h1{font-size:27px;letter-spacing:.03em}h2{font-size:18px;color:#ffd39a}article{padding:12px 0 20px;border-bottom:1px solid #344255}
p{margin:5px 0;overflow-wrap:anywhere}.sub{color:#b3c3d6;font-size:14px}a{color:#8ed6c9}
audio{width:100%;height:40px;margin-top:4px}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:12px}
nav{display:flex;gap:8px;flex-wrap:wrap;position:sticky;top:0;background:#101722;padding:10px 0;align-items:center}
select,input{background:#1b293a;color:#fff;padding:10px;border:1px solid #45566b;border-radius:5px;font:inherit;max-width:100%}
</style><h1>GPT-2013 · 逐集听审</h1>"""
END = """<script>
let [ep,state]=document.querySelectorAll('select'),search=document.querySelector('input');
function refresh(){let n=0;for(let a of document.querySelectorAll('article')){
a.hidden=!!((ep.value&&a.dataset.ep!==ep.value)||(state.value&&a.dataset.s!==state.value)||
!a.textContent.toLowerCase().includes(search.value.trim().toLowerCase()));
if(!a.hidden)n++}document.querySelector('output').textContent=n+' 项'}
document.addEventListener('input',refresh);refresh();
document.addEventListener('play',e=>{for(let a of document.querySelectorAll('audio'))if(a!==e.target&&!a.paused)a.pause()},true);
</script></html>"""


def build(partial):
    rows, seconds, scenes, base = collect(partial)
    if not rows:
        raise ValueError('No listening entries')
    if not partial and (REV/'results.json').is_file():
        keys = {r['编号'] for r in rows}
        if len(keys) != len(rows) or set(read(REV/'results.json')) != keys:
            raise ValueError('Inconsistent listening log')
    with (OUT/'听审清单.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    esc = html.escape
    pieces = [HEAD, f'<p>已核对 {len(scenes)} / 41 集首版人声轨，覆盖 {int(seconds//3600)} 小时 {int(seconds%3600//60)} 分。'
              '下列为听到的疑点，含复核后排除的记录。音频为附近 6 秒的人声，点击成片可听带音效的版本。</p>']
    states = sorted(set(r['处理'] for r in rows))
    pieces.append('<p class="sub">'+'　'.join(f"{esc(s)} {sum(r['处理']==s for r in rows)} 处" for s in states)+'</p><nav>')
    for default, values in [('全部集数',scenes),('全部状态',sorted(set(r['处理'] for r in rows)))]:
        pieces.append(f'<select aria-label="{default}"><option value="">{default}</option>')
        pieces.extend(f'<option>{esc(s)}</option>' for s in values)
        pieces.append('</select>')
    pieces.append('<input type="search" aria-label="搜索" placeholder="搜索字词、读音或台词编号"><output></output></nav>')
    for r in rows:
        scene = r['集号']
        pieces.append(f"""<article data-ep="{scene}" data-s="{esc(r['处理'])}">
<h2>第 {int(scene[2:])} 集　{r['首版位置']}　{esc(r['原词'])}　·　{esc(r['处理'])}</h2>
<p>{esc(r['首版听感'])}　→　{esc(r['目标'])}</p>
<p class="sub">{esc(r['台词'])}　{esc(r['备注'])}</p>""")
        if r['复核说明']:
            pieces.append(f"<p>{esc(r['复核说明'])}</p>")
        pieces.append('<section>')
        for title, src, root, time in [('首版',r['首版片段'],base,r['首版秒']),('当前版',r['当前片段'],OUT,r['当前秒'])]:
            if src:
                film=(root/'final'/f'{scene}.mp4').relative_to(OUT).as_posix()
                pieces.append(f'<div><a href="{film}#t={max(0,time-3):.2f},{time+4:.2f}" target="_blank" rel="noopener">'
                              f'{title}成片 {timecode(time)} ↗</a><audio controls preload="none" src="{src}"></audio></div>')
        pieces.append('</section></article>')
    (OUT/'听审.html').write_text('\n'.join(pieces+[END]),'utf8')
    print(len(scenes), 'episodes', round(seconds,2), 'seconds', len(rows), 'entries')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--partial',action='store_true')
    build(cli.parse_args().partial)
