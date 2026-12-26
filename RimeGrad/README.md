# RimeGrad（雾凇梯度）

小说《GPT-2013》第二十四章平安夜推上 GitHub 的那个动态计算图框架的一份真实实现：运行即定义（Define-by-Run）、磁带式自动微分、C 写的算子内核、零依赖边缘导出器、PyTorch 权重互转，外加第二十六章那个 9×9 围棋自对弈教学项目。约六千行（含测试与演示），不依赖任何现成深度学习框架；numpy 只出现在测试里当对拍参照。

> “写给厌倦了在 Python 里先画静态图、再开 Session 盲调的工程师——一种运行即定义的动态张量尝试。”

```python
import rimegrad as rg

x = rg.randn(32, 10, requires_grad=True)
w = rg.randn(5, 10, requires_grad=True)
loss = rg.F.cross_entropy(rg.F.linear(x, w), [i % 5 for i in range(32)])
loss.backward()        # 计算图只在上一行运行的那一刻存在过
print(x.grad)          # 想看哪个张量就 print 哪个——这正是第二十四章顾宁要的
```

## 运行

需要 gcc（MinGW-w64 或任意 x86-64 GCC）和 Python 3；首次 `import rimegrad` 会自动把 `csrc/` 编译成动态库。

```
python build.py test           # 全部 46 项测试
python build.py demo-defect    # 第二十四章：残差质检，打印漏检率
python build.py demo-go        # 第二十六章：9×9 自对弈，打印对随机玩家胜率
python build.py demo-attn      # 第三十九章：融合注意力基准
python build.py demo-export    # 第三十四/三十七章：导出零依赖 C 并对拍
```

## 设定对照

| 章节 | 设定 | 实现 | 本机实测 |
|---|---|---|---|
| 24 | 运行即定义的动态图、磁带式自动微分 | [rimegrad/tensor.py](rimegrad/tensor.py) | 18 组 float64 梯度自检（解析梯度对中心差分）全过 |
| 24 | 凌晨那轮“梯度自检” | [rimegrad/gradcheck.py](rimegrad/gradcheck.py)，`tests/test_autograd.py` | 同上，作为回归套件常驻 |
| 24 | 残差块重写的温州塑胶件质检，漏检 ≤1.5‰ | [examples/defect_resnet.py](examples/defect_resnet.py)（合成数据） | 准确率 100%，漏检 0/1000，CPU 训练约 100 s |
| 26 | 几百行的 9×9 围棋自对弈教学项目 | [examples/go9/](examples/go9/)（规则引擎 + REINFORCE） | 240 局自对弈后对随机玩家胜率 91%（训练前 40%） |
| 34/35 | 与 PyTorch 无损权重互转 | [rimegrad/interop.py](rimegrad/interop.py)：不装 torch 直接读写 .pt 的 zip+pickle 格式 | 往返逐位一致；zip 布局与 torch 约定相同 |
| 34/37 | 零依赖边缘静态图追踪导出、内存复用 | [rimegrad/trace.py](rimegrad/trace.py)：跟踪一次前向，吐出单个自包含 .c | 导出质检网 80 个内核调用，gcc 编译后与 Python 前向差为 0；缓冲区复用省 84% 内存，可执行文件 111 KB |
| 38/39 | 融合缩放点积注意力内核 | [rimegrad/functional.py](rimegrad/functional.py) 的 C 内核：在线 softmax，不落地 L² 分数矩阵 | 见下面的诚实声明 |

## 和设定不一致的地方（按诚实程度排序）

- **CUDA 后端没有写。** 设定里底层是 C++ 封装 CUDA 与 cuBLAS；这台机器没有 NVIDIA 显卡，写出来也一次都没法运行，所以没写。作为分层验证的替代，[rimegrad/ocl.py](rimegrad/ocl.py) 用 OpenCL 在本机的 Intel Arc B390 上跑通了矩阵乘（512³：182 GFLOP/s，同尺寸 CPU 内核 4.8 GFLOP/s，结果一致）——这是本仓库自己的偏离，设定里没有 OpenCL。
- **融合注意力在 CPU 上不更快。** 实测 L=128..1024 时融合与组合路径耗时比在 0.93–1.21x 之间。省下的是内存：L=1024 时组合路径要落地 67 MB 的分数矩阵，融合内核只用一行累加器。书里“单卡吞吐甩开一倍以上”是 GPU 显存带宽场景，无法在本机复现。
- **“把围棋社业余好手按在棋盘上摩擦”未复现。** 这里的对手只是一个会护眼的随机玩家；书里的强度需要 2026 年笔记本 GPU 跑一下午强化学习。
- **多卡异步通信、Jetson TK1 实机部署没有。** 导出的 C 文件在 x86 上验证，没在板子上跑过。
- **与真 PyTorch 的交叉验证没做过。** 互转按 torch 的 zip+pickle 格式实现并自测往返；本机没装 torch。测试套件里有一项交叉验证，在装了 torch 的机器上会自动启用（本机显示 skipped）。
- **API 像 PyTorch 不是抄袭是剧情。** 第三十四章原文：PyTorch 和 RimeGrad“像一个模子里刻出来的”。
- **性能数字只有相对意义。** 全部单线程 CPU，GEMM 和卷积是朴素直写循环。

## 结构

```
csrc/            C 内核：广播逐元素、归约、GEMM、卷积、softmax/交叉熵、
                 融合注意力、优化器。float32/float64 各一份（模板展开）
rimegrad/        tensor(自动微分) functional nn optim gradcheck
                 trace(导出器) interop(.pt 互转) ocl(OpenCL) _cnative(ctypes 桥)
examples/        defect_resnet attn_bench export_demo go9/(规则+自对弈)
tests/           46 项：内核对 numpy、梯度自检、训练收敛、导出对拍、
                 互转往返、围棋规则、OpenCL 对 CPU
```

## 已知限制

- 张量恒为连续内存，视图即拷贝；不支持切片索引（演示都不需要）。
- 单线程。没有 im2col、没有分块 GEMM、没有 SIMD intrinsics。
- BatchNorm 的反向走自动微分组合而非手写融合内核。
- 优化器状态不在 state_dict 里；没有学习率调度器。
- 导出器只认 float32 推理图（训练算子会明确拒绝）。
- pickle 互转只接受白名单内的类型，拒绝其他一切 GLOBAL。
