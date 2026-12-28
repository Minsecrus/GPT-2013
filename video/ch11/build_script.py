import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from narration import build, root
import json
build(11,
  cut={'n2s(p, payload)': [('n2s(p, payload);', 1.8), ('——直接从客户端发来的不可信报文里，读出了那个 16 位无符号整数长度。', None)],
       '为了模拟': [('为了模拟真实场景，许嘉言先在浏览器里打开这台测试机挂着的模拟登录页，随手敲进了一组测试账号与密码——', None), ('xujiayan_408 和 Neu@2014_test，', 3.4),
                ('经由 HTTPS 加密提交了两次表单，确保数据早已躺进了测试服务器 Nginx 与 OpenSSL 进程的内存堆里。', None)]},
  mute={'tls1_process': 2.0, 'College of': 2.6, 'Thanks to': 4.0, 'memcpy(bp': 3.2, 'POST /login': 4.2, '附注': 8.5},
  pre={'第十一章': 5.0, '二〇一四年三月十八日': .4, '距离二〇一四年': .7, '为了模拟': .6, '这一夜': .8, '凌晨一点四十分': .5, '发出邮件后': .5, '二〇一四年四月七日': 1.0, '四月八日清晨': 1.0, '四月的春风': .6, '附注': 1.6},
  post={'第十一章': 1.2, '二〇一四年三月十八日': .8, '距离二〇一四年': 1.0, '许嘉言端着水杯': .9, 'tls1_process': 1.0, 'n2s(p, payload)': .8, '紧接着': .5, 'memcpy(bp': .8, '408 实验室里': 1.0, '他的脸色': .9,
        '回车按下': 1.3, '整个过程': .8, '突然': .9, '在那一堆': .5, 'POST /login': .7, '整间 408': 1.0, '可就在刚才': 1.1, '“所以今晚': 1.6, '周序和许嘉言没有': .7, 'Jiayan Xu': .5, 'College of': .9,
        '发出邮件后': .5, 'CVE-2014': 1.4, '之后的二十天': .7, '二〇一四年四月七日': .9, '全球互联网': .8, 'OpenSSL 正式': 1.0, '而就在': .5, 'Thanks to': 1.2, '赵磊僵在': .7, '咖啡永远': 1.1, '他忽然想起': .8, '周序迎着': .8,
        '从今天起': 2.0, '附注': 4.0})
f = root / 'ch11/script.json'; L = json.loads(f.read_text('utf-8'))           # 文件名不念，这一句后面多停一会儿，让人看清画面上的字
hit = [l for l in L if l['text'].endswith('resume_2013.pdf。')]; assert len(hit) == 1; hit[0]['post'] = 1.1
f.write_text(json.dumps(L, ensure_ascii=False, indent=1), 'utf-8')
