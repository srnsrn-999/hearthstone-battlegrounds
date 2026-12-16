"""Launch the Chinese Hearthstone client only from a verified Battle.net game page."""
from pathlib import Path
from functools import lru_cache
import os, subprocess, time
import numpy as np
from PIL import Image, ImageGrab
from bg_window import api, c, w, H, u, post, find, iconic, capture, key

kernel=c.windll.kernel32
pid_for=api(u,'GetWindowThreadProcessId',w.DWORD,H,c.POINTER(w.DWORD))
open_process=api(kernel,'OpenProcess',H,w.DWORD,w.BOOL,w.DWORD)
query=api(kernel,'QueryFullProcessImageNameW',w.BOOL,H,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD))
close=api(kernel,'CloseHandle',w.BOOL,H)
show=api(u,'ShowWindowAsync',w.BOOL,H,c.c_int)
visible=api(u,'IsWindowVisible',w.BOOL,H)
foreground=api(u,'SetForegroundWindow',w.BOOL,H)
hit=api(u,'WindowFromPoint',H,w.POINT)
root=api(u,'GetAncestor',H,H,w.UINT)

def owner(h):
    pid=w.DWORD()
    if not pid_for(h,c.byref(pid)):return
    proc=open_process(0x1000,False,pid.value)
    if not proc:return
    try:
        buf=c.create_unicode_buffer(1024)
        size=w.DWORD(len(buf))
        if query(proc,0,buf,c.byref(size)):return Path(buf.value)
    finally:close(proc)

def game_window():
    return next((h for name in ('炉石传说','Hearthstone','爐石戰記') if (h:=find(None,name))),None)

def game_running():
    if game_window():return True
    result=subprocess.run(['tasklist.exe','/FI','IMAGENAME eq Hearthstone.exe','/FO','CSV','/NH'],
                          capture_output=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
    return result.returncode!=0 or b'hearthstone.exe' in result.stdout.lower()

def launcher():
    for name in ('战网','Battle.net','暴雪战网','Blizzard Battle.net'):
        h=find(None,name)
        path=owner(h) if h else None
        if path and path.name.lower()=='battle.net.exe':return h

def client(h):
    r=w.RECT()
    if h and not iconic(h) and visible(h) and u.GetClientRect(h,c.byref(r)) and r.right>=700 and r.bottom>=460:
        return h,0,0,r.right,r.bottom

@lru_cache(None)
def template(name):
    with Image.open(Path(__file__).with_name('bg_'+name+'.png')) as im:
        return np.asarray(im.convert('RGB'),dtype=np.int16)

def runs(mask,gap=1):
    indices=np.flatnonzero(mask)
    return [(int(a[0]),int(a[-1])+1) for a in np.split(indices,np.flatnonzero(np.diff(indices)>gap)+1) if len(a)]

def launch_point(im):
    # Battle.net scales its controls with DPI, independently of the game board.
    W,T=im.size
    y0=int(.62*T)
    r,g,b=np.asarray(im.crop((0,y0,min(W//2,800),T)),dtype=np.int16).transpose(2,0,1)
    blue=(r<65)&(g>70)&(b>175)&(b>g+55)
    for top,end in runs(blue.sum(1)>105):
        height=end-top
        if not 35<=height<=175:continue
        for left,right in runs(blue[top:end].mean(0)>.45,5):
            if left<5 or left>height*1.6 or not 3.7<(right-left)/height<5.4:continue
            x=round(left+2.07*height)
            y=y0+(top+end)//2
            scale=height/98
            if not matches(im,'launch',x,y,scale,36):continue
            # Selected Hearthstone tab, no assumption about the order of favorites.
            band=np.asarray(im.crop((0,0,W,round(310*scale))),int)
            gold=(band[:,:,0]>215)&(band[:,:,1]>100)&(band[:,:,1]<205)&(band[:,:,2]<75)
            for l,rgt in runs(gold.sum(0)>5*scale,4):
                if not 42*scale<rgt-l<85*scale:continue
                for t,bt in runs(gold[:,l:rgt].sum(1)>3*scale,4):
                    if not 42*scale<bt-t<85*scale:continue
                    cx,cy=(l+rgt)//2,(t+bt)//2
                    if not matches(im,'hsicon',cx,cy,scale,38):continue
                    strip=band[cy+round(41*scale):cy+round(56*scale),l:rgt]
                    if ((strip[:,:,2]>180)&(strip[:,:,0]<90)).sum()>20*scale*scale:return x,y

def matches(im,name,x,y,scale,threshold):
    ref=template(name)
    height,width=ref.shape[:2]
    a,b=round(scale*width/2),round(scale*height/2)
    for dx in (0,1,-1,2,-2,3,-3):
        for dy in (0,-1,1,-2,2):
            patch=im.crop((x+dx-a,y+dy-b,x+dx+a,y+dy+b)).resize((width,height))
            pixels=np.asarray(patch,int)
            if name=='launch':
                white=pixels[:,:,0]>140
                glyph=ref[:,:,0]>140
                if 2*(white&glyph).sum()<.70*(white.sum()+glyph.sum()):continue
            if np.abs(pixels-ref).mean()<threshold:return True
    return False

def launcher_frame(win):
    h,_,_,width,height=win
    if u.GetForegroundWindow()!=h:return capture(win,raw=True)
    pos=w.POINT()
    if not u.ClientToScreen(h,c.byref(pos)):return
    im=ImageGrab.grab((pos.x,pos.y,pos.x+width,pos.y+height),all_screens=True).convert('RGB')
    if u.GetForegroundWindow()==h and client(h)==win:return im

def click_launcher(win,point,background):
    h=win[0]
    if key(123):raise SystemExit('F12')
    if client(launcher())!=win or game_running():return False
    x,y=point
    if not background and u.GetForegroundWindow()==h:
        p=w.POINT(x,y)
        if not u.ClientToScreen(h,c.byref(p)) or root(hit(p),2)!=h:return False
        if not u.SetCursorPos(p.x,p.y):return False
        time.sleep(.25)
        cur=w.POINT()
        if key(123):raise SystemExit('F12')
        if not u.GetCursorPos(c.byref(cur)) or (cur.x,cur.y)!=(p.x,p.y):return False
        if u.GetForegroundWindow()!=h or client(h)!=win or root(hit(cur),2)!=h:return False
        u.mouse_event(2,0,0,0,0)
        try:time.sleep(.15)
        finally:u.mouse_event(4,0,0,0,0)
        time.sleep(.6)
        return True
    pos=x|(y<<16)
    if not post(h,512,0,pos) or not post(h,513,1,pos):return False
    try:time.sleep(.15)
    finally:post(h,514,0,pos)
    time.sleep(.6)
    return True

class Recovery:
    def __init__(self,background,log):
        self.background,self.log=background,log
        self.next=time.monotonic()+12
        self.retry=0
        self.open_after=0
        self.pending=False
        self.focus_after=0
        self.observed=None
        self.attached=time.time()
        self.check_log=0

    def check_version(self,win,now):
        if now<self.check_log:return False
        self.check_log=now+15
        path=owner(win[0])
        if not path or path.name.lower()!='hearthstone.exe':return False
        latest=max((path.parent/'Logs').glob('Hearthstone_*/Hearthstone.log'),default=None)
        if not latest or latest.stat().st_mtime<self.attached:return False
        with latest.open('rb') as f:
            f.seek(max(0,latest.stat().st_size-131072))
            tail=f.read()
        if (b'Hearthstone Unavailable!  Reason: VERSION' in tail and
            'Error.AddFatal() - message=《炉石传说》已更新，请下载最新版本。'.encode() in tail
            and game_window()==win[0]):
            self.log('当前游戏提示必须更新，请求正常关闭炉石，等待战网更新')
            self.check_log=now+120
            post(win[0],16,0,0)
            return True
        return False

    def seen(self,win,now):
        if self.observed!=win[0]:
            self.attached=time.time()
            self.observed=win[0]
            self.check_log=now+15
        if self.pending:self.log('炉石窗口已恢复，继续识别登录、任务和战棋页面')
        self.pending=False
        self.next=now+12

    def missing(self,now):
        if now<self.next:return
        self.next=now+5
        if game_running():
            h=game_window()
            if self.pending and h and not self.background and not iconic(h):
                foreground(h)
                self.pending=False
            return
        if now<self.retry:return
        h=launcher()
        if not h:
            if now>=self.open_after:
                self.open_after=now+180
                for var in ('ProgramFiles(x86)','ProgramFiles'):
                    path=Path(os.environ[var])/'Battle.net'/'Battle.net Launcher.exe'
                    if path.is_file():
                        self.log('未找到战网窗口，启动已安装的战网客户端')
                        subprocess.Popen([str(path)],cwd=path.parent)
                        break
            return
        if iconic(h) or not visible(h):
            show(h,4 if self.background else 9)
            self.log('炉石未运行，恢复战网窗口')
            return
        win=client(h)
        if not win:return
        if not self.background and u.GetForegroundWindow()!=h and now>=self.focus_after:
            self.focus_after=now+120
            foreground(h)
            time.sleep(.3)
        im=launcher_frame(win)
        pt=launch_point(im) if im is not None else None
        if not pt:
            self.log('等待战网登录或更新完成，请保持选中炉石传说标签')
            self.next=now+15
            return
        time.sleep(.4)
        if client(h)!=win:return
        fresh=launcher_frame(win)
        if fresh is None or launch_point(fresh)!=pt:return
        if click_launcher(win,pt,self.background):
            self.log('已点击战网左下角进入游戏，等待炉石启动')
            self.pending=True
            self.retry=now+90
