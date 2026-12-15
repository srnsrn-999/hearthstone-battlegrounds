"""Hearthstone client coordinates, in physical pixels."""
import ctypes
from ctypes import wintypes as w
from PIL import ImageGrab, Image

u=ctypes.windll.user32
if not hasattr(u,'SetProcessDpiAwarenessContext') or not u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
    u.SetProcessDPIAware()
u.GetForegroundWindow.restype=w.HWND
u.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,ctypes.c_int]
u.GetClientRect.argtypes=[w.HWND,ctypes.POINTER(w.RECT)]
u.ClientToScreen.argtypes=[w.HWND,ctypes.POINTER(w.POINT)]

def key(k):
    return bool(u.GetAsyncKeyState(k)&32768)

def window():
    if key(123):raise SystemExit('F12')
    h=u.GetForegroundWindow()
    t=ctypes.create_unicode_buffer(256)
    u.GetWindowTextW(h,t,256)
    if t.value.strip().lower() not in ('hearthstone','炉石传说','爐石戰記'):return
    p=w.POINT()
    r=w.RECT()
    if not u.GetClientRect(h,ctypes.byref(r)) or not u.ClientToScreen(h,ctypes.byref(p)):return
    if r.bottom<480 or r.right<640 or r.right/r.bottom<1.25:return
    return h,p.x,p.y,r.right,r.bottom

def layout(width,height):
    # Center the board. On narrow windows the 4:3 play area limits scale.
    h=min(height,width*0.75)
    span=h*1.62
    return (width-span)/2,(height-h)/2,span/1920,h/1080

def local(win,x,y):
    _,l,t,width,height=win
    dx,dy,sx,sy=layout(width,height)
    return round((x-l-dx)/sx),round((y-t-dy)/sy)

def screen(win,x,y):
    _,l,t,width,height=win
    dx,dy,sx,sy=layout(width,height)
    a,b=round(dx+x*sx),round(dy+y*sy)
    if not (0<=a<width and 0<=b<height):raise SystemExit('目标在游戏窗口之外，已停止')
    return l+a,t+b

def capture(win):
    _,l,t,width,height=win
    raw=ImageGrab.grab((l,t,l+width,t+height),all_screens=True).convert('RGB')
    dx,dy,sx,sy=layout(width,height)
    return raw.transform((1920,1080),Image.Transform.AFFINE,(sx,0,dx,0,sy,dy),Image.Resampling.BICUBIC)
