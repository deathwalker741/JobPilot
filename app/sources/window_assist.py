"""Windows Desktop Helper to bypass Windows Focus-Stealing Prevention
and bring the automated Chrome window directly to the front on the user's desktop.
"""

from __future__ import annotations

import ctypes
import time
from typing import List

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_int, ctypes.c_int)

def bring_chrome_to_front(title_substr: str = "Chrome") -> bool:
    """Find the automated browser window and force it to the foreground maximized."""
    found_hwnds: List[int] = []

    def enum_cb(hwnd: int, lparam: int) -> bool:
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                t = buf.value.lower()
                if title_substr.lower() in t or "lever" in t or "job" in t or "chrome" in t:
                    found_hwnds.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    
    if not found_hwnds:
        return False

    target_hwnd = found_hwnds[0]
    
    # SW_RESTORE = 9, SW_SHOWMAXIMIZED = 3, SW_SHOW = 5
    user32.ShowWindow(target_hwnd, 3)
    
    # AttachThreadInput trick to bypass Windows lock
    fg_hwnd = user32.GetForegroundWindow()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()
    
    if fg_tid != cur_tid:
        user32.AttachThreadInput(cur_tid, fg_tid, True)
        user32.SetForegroundWindow(target_hwnd)
        user32.BringWindowToTop(target_hwnd)
        user32.AttachThreadInput(cur_tid, fg_tid, False)
    else:
        user32.SetForegroundWindow(target_hwnd)
        user32.BringWindowToTop(target_hwnd)
        
    return True

