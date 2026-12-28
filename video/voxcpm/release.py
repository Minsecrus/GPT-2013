"""Check the published files against the full book and build an offline listening checklist."""
import argparse
import csv
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess

VIDEO = Path(__file__).resolve().parents[1]
OUT = VIDEO/'out/vox'
SCENES = [f'ch{i:02d}' for i in range(1,42)]


def read(path):
    return json.loads(path.read_text('utf-8-sig').removeprefix('window.TL='))


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def check(scene, full):
    folder = OUT/scene
    path = OUT/'final'/f'{scene}.mp4'
    def expect(condition, context):
        if not condition:
            raise ValueError(f'{scene} {context}')
    src = read(VIDEO/scene/'script.json')
    tl = read(folder/'timeline.js')
    lines = {l['id']: l for l in tl['lines']}
    text = lambda a: [(l['id'], l['text']) for l in a]
    expect(text(src) == text(tl['lines']) and len(lines)==len(src), 'stale timeline')
    spoken = [l['id'] for l in src if 'silent' not in l]
    expect([c['id'] for c in read(folder/'voice/cues.json')] == spoken, 'voice cue IDs')
    expect(all(abs(lines[l['id']]['t1']-lines[l['id']]['t0']-l['silent'])<.0011
               for l in src if 'silent' in l), 'silent display duration')
    report, stage, check = [read(folder/name) for name in ('report.json','stage.json','check.json')]
    plan, records = read(folder/'plan.json'), read(folder/'seg.json')
    expect((folder/'synth.done').is_file() and set(records)==set(map(str,range(len(plan)))), 'incomplete synthesis')
    expect(not check['lost'] and not check['bad'], 'see check.json')
    expected = int(tl['dur']*30+.5)
    expect(abs(check['frames']-expected)<=1, 'frame check duration')
    expect(stage['seconds']==tl['dur'] and stage['events']==len(read(folder/'events.json')), 'mix inputs')
    src_mp4=folder/path.name
    checksum=digest(path) if full or not src_mp4.samefile(path) else ''
    expect(src_mp4.samefile(path) or checksum == digest(src_mp4), 'final copy differs')
    expect((folder/'verify.txt').stat().st_mtime_ns>=src_mp4.stat().st_mtime_ns, 'stale verification')
    log=(folder/'verify.txt').read_text('utf8').strip()
    expect(log.startswith('通过 '+scene+' |') and '解码错误 0 |' in log, log)
    offsets=json.loads(re.search(r'偏移 (\[.*?\]) ms',log)[1])
    loud,peak=map(float,re.search(r'([-\d.]+) LUFS 峰值 ([-\d.]+)',log).groups())
    black=re.search(r'近黑超过 3.5 秒 (\[.*?\]) \|',log)[1]
    expect(len(offsets)==3 and max(map(abs,offsets))<=40 and -20<loud<-15 and peak<=-.8, log)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-of','json','-show_streams',str(path)]))
    v,a=probe['streams']
    expect((v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']))==
           ('h264',1920,1080,'30/1',expected), 'unexpected video format or frame count')
    expect((a['codec_name'],int(a['sample_rate']),a['channels'])==('aac',48000,1), 'unexpected audio format')
    expect(all(abs(float(s['duration'])-tl['dur'])<=.05 for s in (v,a)), 'wrong duration')
    flagged=set(map(int,report['flagged']))
    expect(flagged=={i for i in range(len(plan)) if records[str(i)]['retry']},'stale ASR flags')
    review=[]
    for i, parts in enumerate(plan):
        rec=records[str(i)]
        expect(not rec['limit_hit'] and rec['align'], f'truncated or unaligned group {i}')
        if i not in flagged:
            continue
        ids=list(dict.fromkeys(p['id'] for p in parts))
        start=lines[ids[0]]['t0']
        end=lines[ids[-1]]['t1']
        diff='　'.join(label+'、'.join(rec[k]) for k,label in [('lost','少识别 '),('more','多识别 '),('sub','替换 ')] if rec[k])
        review.append(dict(scene=scene,group=i,ids=ids,who=parts[0]['who'],start=start,end=end,
                           say=''.join(rec['parts']),recognized=rec['got'],diff=diff))
    return dict(scene=scene,seconds=tl['dur'],frames=expected,bytes=path.stat().st_size,spoken=len(spoken),
                silent=len(src)-len(spoken),groups=len(plan),review=len(review),quick=len(check['quick']),
                twice=len(check['twice']),lost=len(check['lost']),bad=len(check['bad']),
                lufs=loud,peak_db=peak,max_offset_ms=max(map(abs,offsets)),black=black,
                attempts=report['attempts'],processing_s=round(report['total']+report['load'],2),
                rss_gib=round(report['rss_peak'],2),free_gib=round(report['min_available'],2),
                sha256=checksum),review


def listening(review):
    head="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GPT-2013 · 配音复听</title><style>
body{max-width:820px;margin:auto;padding:18px;background:#111722;color:#f3f0e7;font:16px/1.65 system-ui,sans-serif}
h1{font-size:26px}h2{font-size:18px;color:#ffe0ac}article{border-top:1px solid #3a4456;margin:24px 0}
p{margin:8px 0;overflow-wrap:anywhere}.dim{color:#aebfce}a{color:#ace4dc}audio{width:min(100%,480px)}
</style><h1>GPT-2013 · 配音复听</h1>"""
    rows=[head,f'<p>共 {len(review)} 组，按集号和播放时间排列。识别差异可能来自儿化、专名、英文或同音字。'
          '音频控件播放合成原段，成片链接跳到对应文稿行的开头。</p>']
    for x in review:
        s,i=x['scene'],x['group']
        t=int(x['start'])
        esc=html.escape
        rows.append(f"""<article id="{s}-{i}"><h2>第 {int(s[2:])} 集　{t//60:02d}:{t%60:02d}　·　{esc(' / '.join(x['ids']))}　·　{esc(x['who'])}</h2>
<p>{esc(x['say'])}</p><p class="dim">识别　{esc(x['recognized'])}</p><p>{esc(x['diff'])}</p>
<audio controls preload="none" src="{s}/seg/{i:03d}.wav"></audio>
<p><a href="final/{s}.mp4#t={x['start']},{x['end']}" target="_blank" rel="noopener">看成片片段 ↗</a></p></article>""")
    return '\n'.join(rows)+'\n</html>'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial',action='store_true',help='Only check finished episodes and skip hashing hard links')
    args=parser.parse_args()
    scenes=[s for s in SCENES if (OUT/'final'/f'{s}.mp4').is_file()]
    if not scenes or (not args.partial and scenes!=SCENES):
        raise SystemExit('Missing '+', '.join(s for s in SCENES if s not in scenes))
    rows,review=[],[]
    for s in scenes:
        row,flags=check(s, not args.partial)
        rows.append(row)
        review.extend(flags)
    totals={k:round(sum(x[k] for x in rows),3) for k in
            ['seconds','frames','bytes','spoken','silent','groups','review','quick','twice','lost','bad','attempts']}
    totals.update(episodes=len(rows),max_offset_ms=max(x['max_offset_ms'] for x in rows),
                  min_lufs=min(x['lufs'] for x in rows),max_lufs=max(x['lufs'] for x in rows),
                  peak_db=max(x['peak_db'] for x in rows),black=[x['scene'] for x in rows if x['black']!='[]'])
    out=OUT/'preview' if args.partial else OUT
    out.mkdir(exist_ok=True)
    with (out/'验收.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out/'验收.json').write_text(json.dumps(dict(totals=totals,episodes=rows,review=review),ensure_ascii=False,indent=2),'utf8')
    page=listening(review)
    if args.partial:
        page=page.replace('<title>', '<base href="../"><title>',1)
    (out/'复听.html').write_text(page,'utf8')
    print(totals)


if __name__=='__main__':
    main()
