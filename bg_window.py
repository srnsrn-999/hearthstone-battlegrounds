"""Background client capture and window-local input. Never move the desktop pointer."""
from hs_window import u,w,ctypes as c,key,screen,layout,Image
import time
g=c.windll.gdi32
H=c.c_void_p
I=c.c_int
def api(lib,name,ret,*args):
    fn=getattr(lib,name)
    fn.restype=ret
    fn.argtypes=args
    return fn
find=api(u,'FindWindowW',H,H,w.LPCWSTR)
iconic=api(u,'IsIconic',I,H)
getdc=api(u,'GetDC',H,H)
release=api(u,'ReleaseDC',I,H,H)
create=api(g,'CreateCompatibleDC',H,H)
bitmap=api(g,'CreateCompatibleBitmap',H,H,I,I)
select=api(g,'SelectObject',H,H,H)
delete=api(g,'DeleteObject',I,H)
free=api(g,'DeleteDC',I,H)
render=api(u,'PrintWindow',I,H,H,I)
bits=api(g,'GetDIBits',I,H,H,I,I,H,H,I)
post=api(u,'PostMessageW',I,H,I,w.WPARAM,w.LPARAM)
def window():
    if key(123):raise SystemExit('F12')
    for name in ('炉石传说','Hearthstone','爐石戰記'):
        h=find(None,name)
        if not h or iconic(h):continue
        r=w.RECT()
        if u.GetClientRect(h,c.byref(r)) and r.bottom>=480 and r.right>=max(640,1.25*r.bottom):
            return h,0,0,r.right,r.bottom

def capture(win,*,raw=False):
    h,_,_,W,T=win
    dc=getdc(h)
    if not dc:return None
    mem=create(dc)
    bmp=bitmap(dc,W,T)
    try:
        if not mem or not bmp:return None
        old=select(mem,bmp)
        try:
            if not render(h,mem,3):return None
        finally:select(mem,old)
        info=(c.c_int32*11)(40,W,-T,1+(32<<16))
        buf=c.create_string_buffer(W*T*4)
        if bits(mem,bmp,0,T,buf,info,0)!=T:return None
        im=Image.frombytes('RGB',(W,T),buf.raw,'raw','BGRX')
    finally:
        if bmp:delete(bmp)
        if mem:free(mem)
        release(h,dc)
    if im.resize((16,10)).convert('L').getextrema()[1]<35:return None
    if raw:return im
    dx,dy,sx,sy=layout(W,T)
    return im.transform((1920,1080),Image.Transform.AFFINE,(sx,0,dx,0,sy,dy),Image.Resampling.BICUBIC)

def perform(win,src,dest=None,*,starting=False,upgrade=False,refresh=False):
    if window()!=win:return False
    h=win[0]
    def pack(pt):
        x,y=screen(win,*pt)
        return x|(y<<16)
    pos=pack(src)
    if not post(h,512,0,pos):return False
    time.sleep(.36 if upgrade or refresh else .32 if starting else .08)
    if window()!=win or not post(h,513,1,pos):return False
    try:
        time.sleep(.20 if refresh else .18 if upgrade else .16)
        if dest:
            for i in range(1,29):
                if window()!=win:return False
                pos=pack(tuple(round(a+(b-a)*i/28) for a,b in zip(src,dest)))
                if not post(h,512,1,pos):return False
                time.sleep(.025)
            time.sleep(.22)
    finally:post(h,514,0,pos)
    time.sleep(.90 if refresh else .60)
    if not (starting or upgrade or refresh) and window()==win:post(h,512,0,pack((400,746)))
    return True
