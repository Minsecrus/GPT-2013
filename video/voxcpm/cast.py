"""Create the additional synthetic cast for the full book. Keep existing references."""
from pathlib import Path
import sys
import os
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1] / 'out/tts-trial'
sys.path.insert(0, str(ROOT/'ref'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', OPENVINO_TELEMETRY_DISABLED='1')
from voxcpm2_tts_helper import OVVoxCPM2Model

voices = {
    'ai': ('年轻女性的智能语音助手，清澈平稳，咬字清晰，语速适中','文件已归档，邮件尚未发送。需要我今晚在本地搭建一套独立的测试环境吗？'),
    'chen': ('二十一岁的男大学生，嗓音略粗有磁性，干练而热情','有空你来一趟活动室，我们把后端的接口一起理一理，正好给大家介绍一下。'),
    'sun': ('二十岁男生，嗓音明亮偏高，语速稍快，爱开玩笑','我盯着监控看了快半小时了，没想到你把这活儿做得这么漂亮。'),
    'meng': ('十九岁女大学生，声音清亮俏皮，开朗活泼，语速稍快','先把这个按钮给我放回去，界面上的字都挤在一块儿了，看得我眼睛疼。'),
    'song': ('二十岁男性大学生，口齿伶俐，温和爽快有自信，语速偏快','这笔账我算过，按现在的成本拿下第一批订单，咱们后面就好办多了。'),
    'mother': ('五十多岁中年女性，口语自然，嗓音温暖柔和，亲切关心','在外头别光顾着忙，天冷了多穿件衣服，记得好好吃饭，别让妈惦记。'),
    'father': ('五十多岁的中年父亲，低沉微哑，温和沉稳，语速偏慢','家里都挺好的，你把自己的事情安排好就行，等放假再回来看看。'),
    'liu': ('五十岁左右的男老板，轻微东北口音，嗓门大，爽朗厚实','这几台机器在我这儿转了这么多年了，你要真能解决问题，我肯定支持。'),
    'boss': ('四十多岁男性管理者，嗓音饱满，语速平稳有分寸','你们的方案我们已经仔细看过，今天想再听听你们对这个市场的判断。'),
    'man': ('三十多岁成年男性，标准普通话，语气平和自然，中低音','这个项目具体怎么推进，我们可以坐下来聊一聊，先看看你带来的材料。'),
    'boy': ('年轻男性大学生，声音朝气自然，清亮轻松','待会儿一起去食堂吃饭吧，听说今天下午的课换到了隔壁那间大教室。'),
    'girl': ('年轻女性大学生，声音甜美明快，普通话清晰自然','等我把手里的这点事情忙完，就去图书馆找你，记得给我留个位置。'),
    'woman': ('三十五岁左右成年女性，端庄自然，温柔中音','刚才的情况我已经了解了，咱们再把接下来的安排和时间确认一下。')
}

if __name__ == '__main__':
    model = None
    for num,(who,(desc,phrase)) in enumerate(voices.items()):
        file = ROOT / f'wav/cast-ref-{who}.wav'
        if file.is_file():
            continue
        if model is None:
            model=OVVoxCPM2Model(str(ROOT/'ov'), device='GPU', cache_dir=str(ROOT/'cache'))
        for seed in (2013 + num, 7, 42):
            np.random.seed(seed)
            x=np.concatenate(list(model.generate_streaming(f'({desc}){phrase}',max_len=200)))
            if 2*48000 < len(x) < 16*48000 and np.isfinite(x).all() and np.max(np.abs(x))>.05:
                tmp=file.with_suffix('.tmp.wav')
                sf.write(tmp, x*min(1,.9/np.abs(x).max()), 48000, 'PCM_16')
                tmp.replace(file)
                print(who,len(x)/48000,flush=True)
                break
        else:
            raise RuntimeError(who)
