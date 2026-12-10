# -*- coding: utf-8 -*-
"""阶段0 GUI 截图 v2：全屏截图 + 窗口置前"""
import os
import sys
import time
import subprocess
import ctypes
import ctypes.wintypes as wt

WS = r'D:\DeepseekHarness\股票分析投资'
PY = r'C:/Users/<USER>\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
OUT_DIR = os.path.join(WS, 'phase0_shots')
os.makedirs(OUT_DIR, exist_ok=True)

user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def find_window(substr, timeout=25):
    end = time.time() + timeout
    while time.time() < end:
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
        def cb(hwnd, lp):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                if n > 0:
                    b = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, b, n + 1)
                    if substr in b.value:
                        found.append((hwnd, b.value))
            return True
        user32.EnumWindows(cb, 0)
        if found:
            return found[0]
        time.sleep(0.4)
    return None


def shoot(script, title, out_name, wait):
    print('\n启动 %s …' % script)
    p = subprocess.Popen([PY, os.path.join(WS, script)], cwd=WS,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        win = find_window(title)
        if not win:
            print('  未找到窗口')
            try:
                o, e = p.communicate(timeout=3)
                print('  stderr:', e.decode('utf-8', 'ignore')[:400])
            except Exception:
                pass
            return False
        hwnd, t = win
        print('  窗口: %s' % t)
        time.sleep(wait)
        # 置前 + 恢复
        user32.ShowWindow(hwnd, 9)       # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        time.sleep(1.2)

        from PIL import ImageGrab
        img = ImageGrab.grab()           # 全屏
        path = os.path.join(OUT_DIR, out_name)
        img.save(path)
        # 同时保存窗口区域
        rect = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        try:
            crop = img.crop((rect.left, rect.top, rect.right, rect.bottom))
            crop.save(os.path.join(OUT_DIR, out_name.replace('.png', '_crop.png')))
        except Exception:
            pass
        print('  截图: %s  %dx%d' % (path, img.width, img.height))
        return True
    finally:
        try:
            p.terminate(); p.wait(timeout=5)
        except Exception:
            try: p.kill()
            except Exception: pass
        print('  已关闭')


shoot('wechat_gui.py', '微信跟单', 'gui_wechat_follow.png', 15)
shoot('stock_app.py', '选股助手', 'gui_stock_app.png', 6)
print('\n完成')
