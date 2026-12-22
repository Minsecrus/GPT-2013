# 多个进程同时干活时的排队：占住一个本机端口当锁，进程一退出系统就会释放，不会留下死锁
import socket, time
def hold(ports, what):
    said = False
    while True:
        for p in ports:
            s = socket.socket()
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'): s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try: s.bind(('127.0.0.1', p)); s.listen(1); return s
            except OSError: s.close()
        if not said: print(f'排队等待：{what}', flush=True); said = True
        time.sleep(1)
TTS = [47331]                                  # 配音接口一次只让一个进程用，否则会被断开连接
