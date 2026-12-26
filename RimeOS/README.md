# Rime OS（雾凇）

小说《GPT-2013》第十七到二十章里那颗 64 位裸机内核的一份真实实现：照着书里的设定写出来，能在 QEMU 里启动、联网、跑用户程序。

```
[Rime OS v0.2 | x86_64 Bare-Metal]
[MMU] 4-level paging online | 4096 MB physical RAM mapped
[SMP] 4 physical CPU cores awakened (BSP + 3 APs)
[CAP] Capability object table initialized
[RING] rime_ring lockless SQ/CQ ready per-core
[NIC] Intel 82576 Gigabit PHY up | eBPF-RX hook attached
rime@neu-408:/# _
```

![启动后的屏幕：Kernel Monitor、环基准、ping、验证器拒绝带循环的程序](docs/demo.png)

上面每一行都是内核启动时真实打印的，数值来自实际探测：内存来自 BIOS 的 E820 表，核数来自 ACPI MADT，网卡那一行要等 82576 协商出链路、开机自带的收包程序通过验证并编译挂载之后才会出现。

没有借用任何现成内核、引导器或协议栈的代码。引导扇区、内核、驱动、用户态运行库都在这个目录里，C11 加 x86-64 汇编，约 1.4 万行。

## 运行

### 依赖

| 工具 | 用途 | 我用的版本 |
|---|---|---|
| GCC + binutils（x86-64） | 编译内核和用户程序 | MinGW-w64 GCC 13.2、binutils 2.42 |
| NASM | 引导扇区和汇编入口 | 2.16 |
| Python 3 | 构建脚本和测试 | 3.14 |
| QEMU（8.0 以上） | 运行；8.0 起才能模拟 82576 | 11.2.0 |

目前只在 Windows + MinGW-w64 这套工具链上构建过。链接走的是“先链成 PE 再用 objcopy 压平”的路子，构建脚本里的链接参数是按这套工具链写的，换成 Linux 上的 ELF 工具链需要改 `build.py` 的链接步骤。

### 构建和启动

```
python build.py            # 生成 build/rime.img
python build.py run        # 构建并在 QEMU 里启动（窗口是帧缓冲控制台，终端是串口日志）
python build.py run --smp 8 --mem 8192
python build.py run --version 0.1     # 启动横幅显示 v0.1，对应第十八章那一晚
```

QEMU 窗口里可以直接用键盘。`help` 列出命令，`F1` 或 `monitor on` 打开 Kernel Monitor。

### 自检

```
python build.py test
```

启动两次真实镜像：第一次接 NAT 网络，第二次把虚拟网线的另一头接到 `tools/wire.py`，由它从外面发 ARP、ping 和 UDP。4 核配置下共 46 项检查。`--smp` 和 `--mem` 可以换配置，我跑过 1 核 256 MB、2 核 1 GB、4 核 4 GB、8 核 8 GB。

### 从主机 ping 它

小说里许嘉言在另一台机器上敲 `ping 192.168.40.8`。对应的做法：

```
python build.py run --net wire      # 一个终端
python tools/wire.py ping           # 另一个终端
```

`wire.py` 充当网线另一头的那台机器（192.168.40.1）。

## 四根顶梁柱在哪里

| 设定 | 实现 | 怎么亲眼看到 |
|---|---|---|
| `rime_ring`：共享内存无锁双环异步 I/O | [include/rime/ring.h](include/rime/ring.h)、[kernel/ring.c](kernel/ring.c)、[docs/rime_ring.md](docs/rime_ring.md) | `ringbench`：同样多的操作，逐个提交、成批提交、由另一个核轮询，各进了多少次内核 |
| Capability 隔离 | [kernel/cap.c](kernel/cap.c)、[kernel/syscall.c](kernel/syscall.c) | `caps` 看能力表；`without net ping 192.168.40.2` 看被收走能力的程序；`limit 8 memstress` 看内存池限额 |
| 每核独享、无共享 | [kernel/cpu.h](kernel/cpu.h)、[kernel/sched.c](kernel/sched.c)、[kernel/smp.c](kernel/smp.c)、[kernel/pmm.c](kernel/pmm.c)、[kernel/kheap.c](kernel/kheap.c) | `on 2 spin 5` 配合 `monitor on`：只有 2 号核满载；`cores` 看每核计数器 |
| 驱动收包口的验证器 + JIT | [kernel/bpf_verifier.c](kernel/bpf_verifier.c)、[kernel/bpf_jit.c](kernel/bpf_jit.c)、[kernel/igb.c](kernel/igb.c) | `bpf drop-icmp` 之后从外面 ping 不通；`bpf try loop` 看验证器拒绝不安全的程序 |

几点说明：

- **所有 I/O 都走环。** 没有 `read`/`write` 系统调用。`printf` 也是往环里放一个提交项。系统调用一共 25 个，只负责建对象、传能力、映射内存。
- **轮询环是真的跨核。** `RIME_SETUP_KPOLL` 的环由另一个核服务，程序所在的核提交和收割都不进内核。`udpecho -p` 是完整的例子：网卡队列、内核、完成环、用户程序、提交环、网卡队列，这一圈没有系统调用，也没有锁。
- **每核独享的边界。** 调度队列、页缓存、内核堆、定时器、网卡收发队列、eBPF map 都是一个核一份，只有本核读写。核与核之间只通过单生产者单消费者的信箱环传消息。全局锁只剩几处慢路径：全局页池、日志和屏幕、ARP 表的写入、UDP 端口的绑定、内核栈缓存、内核页表。收发包、提交和完成 I/O、分配和释放内存这些热路径上没有锁。
- **内核不可抢占，系统调用全程关中断。** 这是每核数据不需要锁的前提：一个核上唯一的并发来源是中断，而中断在需要的那几条指令里是关着的。
- **eBPF 是 2014 年底那版指令集。** 没有循环、没有函数调用、没有 32 位跳转。验证器检查：必然终止、不读未初始化的寄存器和栈、访问包数据前必须和 `data_end` 比较过、map 查找结果必须判空、内核地址不能泄漏到包里、map 里或返回值里。每次开机用 40 个用例自检，解释器和 JIT 的结果必须一致。

## Shell 命令

| 命令 | 作用 |
|---|---|
| `ps` | 进程，以及每个进程住在哪个核上 |
| `cores` | 每核负载和计数器 |
| `mem` | 物理内存和本进程的内存池 |
| `caps` | 本 Shell 的能力表 |
| `ls`、`cat <文件>` | 启动文件系统 |
| `dmesg` | 内核日志 |
| `net`、`ifconfig <ip>`、`ping <ip>` | 网络 |
| `bpf ...` | 收包程序：`pass`、`drop-icmp`、`drop-udp <端口>`、`count-src`、`bounce <端口>`、`off`、`stats`、`try <用例>` |
| `monitor on\|off` | Kernel Monitor |
| `on <核> <程序>` | 在指定的核上启动程序 |
| `without <能力,..> <程序>` | 启动时不给这些能力：`console` `fs` `sysinfo` `net` `cpuset` |
| `limit <MiB> <程序>` | 给它一个单独的内存池 |

`bin/` 下的程序：`hello`、`spin`、`memstress`、`crash`、`ringbench`、`udpecho`。前台程序可以用 Ctrl-C 杀掉。

## 目录

```
boot/         引导扇区和二级加载器（实模式汇编）
kernel/       内核
include/rime/ 内核与用户态共用的 ABI：系统调用、环、eBPF
lib/          内核与用户态共用的字符串和格式化函数
user/lib/     用户态运行库：环的用户半边、printf、malloc、bpf 演示程序
user/bin/     init、sh 和演示程序
tools/        测试：串口驱动的会话、网线另一头、截图
docs/         rime_ring 的协议和内存屏障论证
build.py      构建、启动、测试
```

## 验证过什么，没验证过什么

验证过（都在 QEMU 11.2 的 TCG 软件模拟下，`q35` 机型加 `igb` 网卡）：

- `python build.py test` 的全部检查，1、2、4、8 核各跑过；
- 300 次跨核进程启动加 30 轮收包程序装卸之后，空闲内存与开始时相同；
- 五种故意的崩溃（空指针、读内核内存、特权指令、执行栈上的数据、栈溢出）都只杀掉出错的进程。

没验证过：

- **真机。** 一次都没有在物理机器上启动过。小说里上真机那场戏的两个坑（固件保留的内存区、多核唤醒时序）这里是按规范写的：内存只用 E820 标为可用的部分，INIT 之后等 10 毫秒、两次 SIPI 之间等 200 微秒。但“按规范写了”和“在真机上跑过”是两回事。
- **硬件虚拟化加速**（WHPX、KVM）下没跑过，只跑过 TCG。
- **性能数字没有参考价值。** TCG 下的纳秒数反映的是模拟器。有意义的只是相对关系，比如成批提交把进内核的次数降到约六十分之一。
- **安全性没有审计过。** 验证器是按上面列的规则写的，有 40 个自检用例，但没有模糊测试，也没有形式化证明。不要把它当成可信的安全边界。

## 和小说设定不一致的地方

- **行数。** 书里是 2.2 万行，这里约 1.4 万行（不含测试脚本）。
- **引导方式。** 这里只支持传统 BIOS 引导（自己写的 MBR 和二级加载器），没有 UEFI。
- **QEMU。** 书里是 2015 年，当时的 QEMU 模拟不了 82576。这里用的 `igb` 设备模型是 2023 年 QEMU 8.0 才加入的，所以没有另写 e1000 备用驱动。
- **调试板。** 唐川那块四层调试板是硬件，这里没有。
- **Rust 驱动层。** 顾宁后来用 Rust 重写的外设驱动这里没有，全部是 C。
- **贡献者名单。** 书里 README 末尾的六个名字属于小说。这份代码是 Claude 按书里的设定写的。

## 已知限制

- 没有 TCP、IPv6、IP 分片；只有 ARP、ICMP echo、UDP。
- 没有磁盘驱动和可写的文件系统；文件系统是随镜像加载的只读归档。
- 没有 USB 协议栈；键盘只支持 PS/2（或固件模拟的 PS/2）。
- 没有 ACPI AML 解释器；只读 MADT，设备中断只用 MSI-X。不能关机，没有电源管理。
- 只支持一块网卡，型号只有 82576。
- 每个进程只有一个线程，一辈子待在一个核上，没有负载均衡。
- 物理帧对象要求物理连续；长时间运行后大块分配可能因碎片失败。
- 没有 KASLR、SMAP；启用了 NX、SMEP（处理器支持时）、内核代码只读、W^X。
- 多于 8 个核时只用前 8 个。

## 在真机上试（未验证）

```
dd if=build/rime.img of=/dev/sdX bs=1M     # 会覆盖整个 U 盘
```

需要主板以传统 BIOS（或 CSM）方式从 U 盘启动，显卡支持 VBE 的 1024×768×32 线性帧缓冲。串口是 COM1，115200 8N1，内核日志和崩溃时的寄存器转储都从这里出。没有 82576 网卡时其余部分照常工作，启动画面最后一行会变成 `[NIC] no Intel 82576 found`。

如果你真的试了，无论成不成，串口日志都很有价值。
