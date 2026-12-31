GPT-2013 全书重配与并行渲染

新版成片在 out/vox/final/ch01.mp4 至 ch41.mp4，旧版在 out/chNN/。
out/vox/播放.html 可离线选集，全集.m3u8 可交给本地播放器。
out/vox/首版/ 是第一次全书出片后的独立快照，含播放页、人声、台词和成片。
其中部分文件使用硬链接。补录和重渲必须先写临时文件再替换，不能原地覆盖。
out/vox/听审.html 与听审清单.csv 记录首版人声的听审结果，按原文字位定位到
当前版，可对比两版片段。页面依赖 review/clips、首版/final 和 final。
out/vox/角色对白.html 可按角色、集数与原文检索对白，默认定位到第 41 集通话。
依赖当前版和首版的各集 seg 文件夹以及新版 final。原声保留合成前后空白，
成片播放的是按时间轴裁剪、拼接和混音后的声音。
out/vox/验收.csv、验收.json 和复听.html 分别用于逐集核对、查看识别差异和听原段。
只有验收通过的 MP4 才会进入 final，默认使用同盘硬链接。复制到别处时请保留
播放页、播放列表与 final 的相对位置。复听页还需要各集目录下的 seg 文件夹。

在本机 video 目录用 PowerShell 运行

$py = '.\out\tts-trial\venv\Scripts\python.exe'
& $py voxcpm/cast.py
& $py voxcpm/plan.py
$scenes = 1..41 | ForEach-Object { 'ch{0:D2}' -f $_ }
& $py -X utf8 -u voxcpm/produce.py @scenes
# 仅复现这次听审选定的录音时，在后期开始前按下文说明运行 intonation.py
& $py -X utf8 -u voxcpm/finish.py
& $py -X utf8 voxcpm/release.py
& $py -X utf8 voxcpm/library.py

首次完成 41 集后，先检查验收报告和播放页。在修改任何台词或声音前，
仅在还没有首版快照时运行 & $py -X utf8 voxcpm/archive.py 保存首版。
本机已有首版，补录时跳过这一步。首版就绪后可以运行

& $py -X utf8 voxcpm/validate.py
& $py -X utf8 voxcpm/dialogue.py

全书人工听审记录 out/vox/review/ch01.json 至 ch41.json 齐备后再运行

& $py -X utf8 voxcpm/review.py

首次制作或该批待补录各集都已由 plan.py 清除旧的 synth.done 时，
可在 produce.py 已启动后，另开一个位于 video 的终端运行
.\out\tts-trial\venv\Scripts\python.exe -X utf8 -u voxcpm/finish.py --wait
完成后就可以直接运行 release.py 和 library.py。只开一套总调度器。
合成使用单份模型，批量 8，按旁白和角色分别按长度排序。为每组保留最佳可用
录音，最多试 3 个种子。参考音频、模型文件、说话人、文本、已有录音校验通过的
组可复用。合成阶段每批落盘，整集通过才写 synth.done。只改了参考音频或
提示词时，等 produce.py 完成再启动后期，防止误用上次的完成标记。
第 37 集沿用试验的分组与台词，试验之后改写过的句子列在 lines/ch37.json，第 2 版与全书一起合成。请保留本机
out/tts-trial 中的虚拟环境、模型、试验脚本、参考音频和 ep37/b8 原始结果。

voices.json 指定使用带逐字稿参考的角色。周序采用第 37 集原始试验的
034.wav 与“棋盘这一页，确实翻过去了。”。其他指定角色默认使用
wav/cast-ref-角色名.wav 和 prompts.json 对应的文字，个别角色有专用逐字稿。
这些角色不再向合成文字添加括号式风格指令，语气由原句标点和参考决定。
参考的内容摘要和逐字稿都进入缓存签名。readings.json 按集号和行号对
送入合成器的字词做局部调整，原文和画面不改。修改后先运行 plan.py。
takes.json 为听过的个别台词指定优先使用的随机种子。按角色和整组朗读文本
精确匹配。同一角色重复说同一句时共用选择。短答尤其容易变声，改动后应听
实际生成的声音。只改种子也应先运行 produce.py，再运行 finish.py。
validate.py 核验每组音频和生成设置、首版及当前成片摘要、后期输入与
第 5 集倒数。pitch.py 只给出基频统计，无法据此断定是否串音。
review.py 使用现有 out/vox/review/chNN.json 的听审记录和 results.json
中的复核结论，核对首版全程覆盖，不会自动听出错字或说话人变化。

本次听审的六处局部修音

第 5、20、28 集调了“着”的升调，第 31 集调了“卡壳”的声调。第 41 集的
“沁出”和“鬓发”使用同集同一位旁白读“印章”的前鼻韵尾，并调整“鬓发”的声调。
这些操作保留原采样数与字位。识别文字和对齐值仍来自修音前的合成。
intonation.py 绑定原始录音的 SHA-256，仅适用于这六条特定录音，换了录音
要重新听审。预览写入 seg/NNN.edit.wav，不进入正式混音。确认预览后再应用。
等待 produce.py 结束，确认后期队列未在处理这些集，再在 video 目录运行

& $py -X utf8 voxcpm/intonation.py
& $py -X utf8 voxcpm/intonation.py --apply
& $py -X utf8 -u voxcpm/finish.py ch05 ch20 ch28 ch31 ch41

原始录音保留在各集 original/。重复运行时只校验已经修好的录音。
后期完成后按前面的流程更新验收报告、播放页并运行 validate.py。

voxcpm/lines/ 按台词编号标注音色、风格和送入模型的文字。数字和英文读法在此
调整，个别代码和路径只展示或简读，分镜继续使用原文。临时配角可能共用音色。
plan.py 把朗读稿映回原文字位，拆分过长语段，合并同段同角色的相邻短句。
stage.py 按字级对齐和局部低音量位置切回台词，生成新版人声和时间轴，
按集抽取动画音效事件后分块混音。第 5 集按首字自动对齐两段倒数，第 30 集
长雨声音量跟随新版人声。每集的可视化入口为 out/vox/scenes/chNN/index.html。

finish.py 先准备混音并逐帧检查画面，再渲染、封装和完整解码检查。
合成未结束时默认同时渲染一集，全部合成结束后可同时渲染两集，每集三个
Chrome 进程。启动准备、渲染和验证任务前分别检查 5.2、6 和 3.8 GiB
可用内存。--single 可限制为逐集渲染。画面按 10 秒分块，--vox 按时间轴、
脚本、字体和浏览器版本做缓存。用 FFmpeg 合并后校验帧数、轨道时长、
开头附近/中部/结尾附近的三处音频相关偏移、响度、峰值、近黑和解码结果。
自检中的 lost 和 bad 阻断出片，quick 和 twice 则提示短暂显示或重复显示。

重试单集示例

& $py voxcpm/plan.py ch08
& $py -X utf8 -u voxcpm/produce.py ch08
& $py -X utf8 -u voxcpm/finish.py ch08

只有改过台词或声音时才需重新合成。单独修分镜时从 finish.py 开始即可。
合成与后期失败分别看单集目录中的 synth.error 和 finish.error，详细记录见
stage.log、check.json、final.log、verify.txt。总调度器用 out/vox/queue-status.json
记录运行状态。中途中断可重跑相同命令。--wait 会等未合成的集，单集补做时
只指定相应集号。临时查看进度可用 release.py --partial，报告写到 out/vox/preview/。
正式验收应运行不带 --partial 的 release.py，要求全部 41 集齐全，另算成片 SHA-256。
识别结果只能辅助听审，不能排除读音、声线或情绪问题。

现有制作流程

每集的 build_script.py 从 chapters/N.md 生成 chNN/script.json。第 1 集还引用
ch01-delete/script.json 和相应分镜。其余各集共用 narration.py。脚本保留 id、text、
pre、post、silent。分镜用 id 和 text 定位，换音色时只改交给模型的朗读文本。
旧 Edge 专用替换已归入 ../edge_archive/，只有旧工具按原文匹配后读回。

1. 合成有声台词。标准接口是 voice/<id>.wav（48 kHz 单声道 PCM16）和
   voice/cues.json（每句含 id、say 和 cues，每个时间点含 t、s、e、w）。
   silent 行只让画面停留，不生成语音。台词内部有些命令、路径和英文注解也只展示，
   需要在新模型朗读计划里处理。尤其检查年份里的“〇”、专名、数字、单位和缩写。
2. timeline.py 裁尾并按停顿拼接为 voice.wav，把实际读音的字位映射回原文，
   写出 timeline.js。全量换声时重新计时。--lock 只适合局部调整。
3. 每集 index.html 引用指定的 timeline.js，kinetic.js 和分镜脚本用 T(id, 词)
   确定文字、动作和音效的出现时刻。新版本要同时隔离输入时间轴和输出目录。
   第 37 集的 ch37v 复用了 ch37 分镜和声音代码。第 28～30 集还依赖本机的
   out/ch28/film.js 和 out/ch29/film29.js，清理缓存时要保留。
4. 在 video 目录运行 node render.mjs 场景名 --check --fps 30，确认 lost、bad 为空，
   再检查 quick、twice 和定格画面。用 --events 生成新 events.json。mix.py 读取
   同一版的 voice.wav、events.json，按需加载该集 sounds.py，生成 mix.wav。
5. node render.mjs 场景名 --fps 30 --workers 5 用 Chrome 画 Canvas 和编码，
   按 10 秒分块，最后用 FFmpeg 合并。只要 mix.wav 存在就优先使用，旧混音不能混入。
   新时间轴会改变大部分画面指纹。用 verify.py 检查帧数、同步、响度和解码，
   再看定格和人工听审。verify.py 不能发现所有读错或角色分错。

第 5 集有两段真实倒数。build_script.py 目前读取旧 out/ch05/voice/ 调整停顿。
新配音应改用新目录，按首字校准 p37 到 p39 为 10 秒，p44.0 到 p45 为 35 秒，
中间落点为 6、14、23、31 秒。第 40 集有 16 条只展示的内容，适合验收静默逻辑。

本机复现

在 video 目录运行以下 PowerShell 命令。out/ 由 Git 忽略。本机已有 tts-trial 的
虚拟环境、ref/voxcpm2_tts_helper.py、ov/、模型、scripts/asr.py、
scripts/lines.json（首条 say 是旁白参考的逐字稿）、wav/ 内的参考音频、
ch37/plan.json、ch37_build.py 和批量解码器，单独检出仓库无法复现这些试验。
以下为独立的旧试验命令。选择未使用的 --name，以免写回之前的试验目录。
run.py 每批保存一次，正式断点续做使用前面的 produce.py。

$py = '.\out\tts-trial\venv\Scripts\python.exe'
& $py voxcpm/audit.py --csv out/tts-trial/episodes.csv
& $py voxcpm/run.py --batch 8 --name sample8 --ids sample
& $py voxcpm/run.py --batch 8 --name trial37 --ids all --sort --retry
$take = 'out/tts-trial/batch/trial37/b8'
& $py out/tts-trial/scripts/ch37_build.py --batch-dir $take
& $py timeline.py ch37v --take $take

audit.py 在临时副本重建原稿，并检查旧版媒体元数据、台词、时间轴和依赖。
--take 只控制 timeline.py 输入和输出。以上试验命令停在新时间轴，不会重渲成片。
直接运行 render.mjs ch37v 仍会读 out/ch37v 的逐条版时间轴。批量试验的试听页
out/ch37v/试听.html 使用 batch/ep37/b8，不会自动切到其他试验名。
本机批量模型已有 2、4、8 三档。如需重新生成缺少的 IR，可运行
& $py voxcpm/convert_batch.py 2 4 8
这一步还需要本机 src-voxcpm 和 VoxCPM2 权重。

第 37 集实测

本机 Intel Arc B390 核显，共享系统内存。固定相同的 24 组与种子 2013，关闭重试，
分别按 1、2、4、8 和反向顺序运行。下表时间是两轮均值，不含加载和预热。
RSS、OpenVINO GPU 为两轮峰值，可用内存为两轮最低值，单位 GiB。两项峰值不能直接相加。

批量    合成秒    含识别和写盘秒    RSS     GPU     可用
  1     81.81         88.22        7.72    4.56    13.29
  2     51.92         58.24        7.32    4.21    13.53
  4     37.74         45.25        7.95    4.63    12.95
  8     32.48         39.03        9.56    5.71    11.66

单条使用原 helper。批量版还缓存了参考特征，加载的组件也有差别。2.52 倍和
2.26 倍是两套实现对同一组文本的吞吐比。同一随机种子不保证波形逐样本相同。
原始记录在 out/tts-trial/batch/{pilot,repeat}/b*/report.json。

整集实测见 out/tts-trial/batch/ep37/b8/report.json。142 组合成，含 11 次追加尝试，
识别和写盘合计 252.56 秒，另有加载和预热 10.70 秒。RSS 峰值 9.03 GiB，GPU
分配峰值 5.71 GiB，最低可用 12.49 GiB。拼接后 161 句共 23 分 24 秒。
p02.1 的 TX1 和 p80.1 的“一块儿”仍有识别差异，棋笥等专词也需听审。
批量时间轴逐帧自检无漏字或大字重叠、出界，20 条短显和 1 条重复提示有待查看。

并行渲染实测

第 37 集新版和第 40 集旧版各取 10 个 10 秒片段，冷缓存，原逐帧指纹流程，
1920×1080，30 fps，H.264 和 AAC。两份均用 ffprobe 确认 3,000 帧。
逐集各 5 个进程合计 48.662 秒，两集并行各 5 个进程 39.351 秒，最低可用
13.90 GiB，两集并行各 3 个进程 38.890 秒，最低可用 16.10 GiB。
双集各 3 个进程总吞吐约为逐集的 1.25 倍，短样本包含启动耗时。
正式全片还会与合成共享核显，并采用新版源文件摘要，不能按此直接外推。
原始记录见 out/render-bench/{one5,pair5,pair3}/report.json。
