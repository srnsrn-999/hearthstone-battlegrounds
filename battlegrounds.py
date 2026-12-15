from pathlib import Path
import sys,time
import numpy as np
from PIL import Image
from hs_window import window,capture,screen,u,w,ctypes

ROOT=Path(__file__).resolve().parent
# Center positions in the calibrated board, with separate search ranges.
MARKS=[('title',718,26,145,18,100,42),('button',1500,854,74,42,150,70)]
def locate(im,mark):
    name,x,y,a,b,rx,ry=mark
    with Image.open(ROOT/('bg_'+name+'.png')) as template:
        ref=np.asarray(template.convert('RGB'),dtype=np.int16)
    left,top=max(a,x-rx),max(b,y-ry)
    right,bottom=min(1920-a,x+rx),min(1080-b,y+ry)
    pixels=np.asarray(im.crop((left-a,top-b,right+a+1,bottom+b+1)),dtype=np.int16)
    # Sparse comparison to select a neighborhood, then match at full resolution.
    errors=np.zeros(((bottom-top)//3+1,(right-left)//3+1),dtype=np.float32)
    for i in range(3,2*b,7):
        for j in range(4,2*a,11):
            errors+=np.abs(pixels[i:i+bottom-top+1:3,j:j+right-left+1:3]-ref[i,j]).mean(2)
    dy,dx=np.unravel_index(errors.argmin(),errors.shape)
    best=(float(np.abs(pixels[y-top:y-top+2*b,x-left:x-left+2*a]-ref).mean()),(x,y))
    for yy in range(max(0,3*dy-3),min(bottom-top,3*dy+3)+1):
        for xx in range(max(0,3*dx-3),min(right-left,3*dx+3)+1):
            score=float(np.abs(pixels[yy:yy+2*b,xx:xx+2*a]-ref).mean())
            if score<best[0]:best=score,(left+xx,top+yy)
    return best

def find_start(im):
    score,_=locate(im,MARKS[0])
    if score>25:return None
    score,point=locate(im,MARKS[1])
    if score>35:return None
    x,y=point
    r,g,b=np.asarray(im.crop((x-64,y-38,x+64,y+38)),dtype=int).transpose(2,0,1)
    if ((b>180)&(b>r+60)).mean()<.18:return None
    return point

def result(im):
    # Require both stone corners in the same row, independent of rank and hero.
    a,(x,y)=locate(im,('rank_l',732,657,47,42,28,95))
    if a>28:return False
    b,_=locate(im,('rank_r',x+481,y,42,47,12,12))
    return b<28 and locate(im,('rank_bar',x+228,y-68,123,17,16,14))[0]<26

def shop(im):
    for mark in [('ice',1266,179,32,28,24,20),('refresh',1143,205,34,26,24,20)]:
        if locate(im,mark)[0]>32:return False
    return True

def affordable(im):
    r,g,b=np.asarray(im.crop((700,140,845,280)),dtype=int).transpose(2,0,1)
    green=(g>155)&(g>r+55)&(g>b+55)
    return all(edge.any(1).sum()>25 for edge in (green[:,:25],green[:,-25:]))

def offers(im):
    # Only cyan outlined portraits with stats on both sides. Skip tavern spells.
    r,g,b=np.asarray(im,dtype=np.int16).transpose(2,0,1)
    cyan=(b>160)&(g>120)&(b>r+65)&(g>r+45)
    out=[]
    for x in range(428,1500,76):
        if not all(cyan[352:421,x+d-14:x+d+14].any(1).sum()>19 for d in (-66,66)):continue
        if not all(((r[430:467,x+d-17:x+d+17]>190)&(g[430:467,x+d-17:x+d+17]>185)&(b[430:467,x+d-17:x+d+17]>170)).sum()>15 for d in (-41,41)):continue
        out.append((x,395))
    return out

def ready_hand(im):
    r,g,b=np.asarray(im.crop((510,921,1260,1075)),dtype=int).transpose(2,0,1)
    glow=(g>160)&(g>r+65)&(g>b+48)
    for x in range(75,680,5):
        if all(glow[:,x+d-14:x+d+14].any(1).sum()>32 for d in (-66,66)):
            return x+510,1000

def perform(win,src,dest=None,*,starting=False):
    if window()!=win:return False
    pos=screen(win,*src)
    if not u.SetCursorPos(*pos):return False
    time.sleep(.32 if starting else .1)
    cursor=w.POINT()
    if not u.GetCursorPos(ctypes.byref(cursor)) or (cursor.x,cursor.y)!=pos or window()!=win:return False
    u.mouse_event(2,0,0,0,0)
    try:
        time.sleep(.15 if starting else .09)
        if dest:
            target=screen(win,*dest)
            for i in range(1,15):
                if window()!=win:return False
                u.SetCursorPos(*(round(a+(b-a)*i/14) for a,b in zip(pos,target)))
                time.sleep(.023)
            time.sleep(.1)
    finally:u.mouse_event(4,0,0,0,0)
    if not starting and window()==win:u.SetCursorPos(*screen(win,400,746))
    return True

def near(a,b):
    return a is not None and b is not None and max(abs(x-y) for x,y in zip(a,b))<=6

def start_match(io,win,src,background):
    # Retry only if the same lobby button remained visible throughout.
    for attempt in range(1,3):
        if io.window()!=win:return 'changed'
        im=io.capture(win)
        point=find_start(im) if im is not None else None
        if not near(point,src) or io.window()!=win:return 'changed'
        say(('客户区' if background else '屏幕')+f'点击位置 {screen(win,*point)}，第 {attempt} 次尝试')
        if not io.perform(win,point,starting=True):return 'changed'
        same=True
        for _ in range(10):
            time.sleep(.45)
            if io.window()!=win:return 'unknown'
            check=io.capture(win)
            if check is None or io.window()!=win:return 'unknown'
            if locate(check,('queue',970,195,100,24,32,38))[0]<20:return 'queue'
            if not near(find_start(check),point):
                same=False
                if choose(check) or shop(check):return 'game'
        if not same:return 'unknown'
        if background:break
    return 'failed'

def choose(im):
    if locate(im,('choose',963,134,140,20,22,55))[0]>28:return
    score,point=locate(im,('confirm',965,854,62,20,22,36))
    if score<27:return ('确认英雄',point,None)
    for x in (784,1156):
        r,g,b=np.asarray(im.crop((x-94,591,x+94,659)),dtype=int).transpose(2,0,1)
        if ((r>75)&(b>75)&(g<r-32)&(g<b-32)).mean()>.35:
            return ('选择英雄',(x,460),None)

def plan(im,play=True,after=False,can_upgrade=True):
    if result(im):return ('关闭结算',(964,661),None)
    if after and locate(im,('quest',738,776,58,41,30,160))[0]<18:
        return ('关闭任务进度',(962,660),None)
    pt=find_start(im)
    if pt:return ('开始',pt,None)
    if not play:return
    hero=choose(im)
    if hero:return hero
    if not shop(im):return
    hand=ready_hand(im)
    if hand:return ('上场',hand,(1110,602))
    if can_upgrade and affordable(im):return ('升级酒馆',(772,204),None)
    points=offers(im)
    if points:return ('购买随从',points[0],(956,978))

def say(msg):
    line=time.strftime('%H:%M:%S ')+msg
    print(line,flush=True)
    with (ROOT/'战棋日志.txt').open('a',encoding='utf-8') as f:print(line,file=f)

def run(mode,limit):
    background=mode=='background'
    play=mode in ('play','background','preview')
    if background:
        import bg_window as io
    else:io=sys.modules[__name__]
    say('后台模式，请保持窗口打开，不能最小化。' if background else '请切到炉石前台。')
    say('按住 F12 停止。'+('只读预览' if mode=='preview' else ''))
    count=0
    locked=after=False
    last=previous=None
    attempts=0
    upgraded=-100
    started=heartbeat=time.monotonic()
    while True:
        time.sleep(.35)
        now=time.monotonic()
        if mode in ('start','preview') and now-started>60:
            say('等待超时，未点击。')
            return
        win=io.window()
        im=io.capture(win) if win else None
        if im is None or io.window()!=win:
            last=None
            if now>=heartbeat:
                say('等待游戏窗口或有效画面，已暂停')
                heartbeat=now+8
            continue
        action=plan(im,play,after,now-upgraded>25)
        if not action:
            last=None
            if now>=heartbeat:
                say('等待匹配、战斗或可操作画面')
                heartbeat=now+15
            continue
        name,src,dest=action
        stable=last==(win,action)
        if name=='开始' and last and last[0]==win and last[1][0]==name:
            stable=near(last[1][1],src)
        if not stable:
            last=win,action
            continue
        last=None
        if mode=='preview':
            say('预览识别到 '+name+'，屏幕坐标 '+str(screen(win,*src)))
            return
        if mode=='start' and name!='开始':continue
        if name=='开始':
            if locked:
                say('仍在大厅或已返回大厅，未确认结算，停止重复匹配。')
                return
            if limit and count>=limit:
                say('已回到大厅，达到局数，停止')
                return
            outcome=start_match(io,win,src,background)
            if outcome=='changed':
                say('点击前窗口或鼠标发生变化，正在重新定位。')
                continue
            if outcome=='failed':
                say('开始按钮仍在，未进入匹配，停止。'+('请改用前台模式。' if background else ''))
                return
            if outcome=='unknown':
                say('点击后画面变化，未确认匹配，避免重复点击。')
                if mode=='start':return
                previous=None
                # Wait for visible confirmation even if the user switched windows.
                deadline=time.monotonic()+90
                while time.monotonic()<deadline:
                    time.sleep(.5)
                    active=io.window()
                    frame=io.capture(active) if active else None
                    if frame is None or io.window()!=active:continue
                    if locate(frame,('queue',970,195,100,24,32,38))[0]<20:
                        outcome='queue'
                        break
                    if choose(frame) or shop(frame) or result(frame):
                        outcome='game'
                        break
                else:
                    say('未确认进入对局，已停止。')
                    return
            count+=1
            locked=True
            after=False
            upgraded=-100
            previous=None
            say(f'第 {count} 局，'+('已确认正在搜寻对手' if outcome=='queue' else '已确认进入对局'))
            if mode=='start':return
            continue
        if name in ('选择英雄','确认英雄','购买随从','上场','升级酒馆') and not locked:
            locked=True
            after=False
            count+=1
        if name=='关闭结算' and not after:
            if not locked:count+=1
            after=True
            locked=False
        # Reject stalled actions rather than clicking indefinitely.
        if previous==action:attempts+=1
        else:attempts=1
        previous=action
        if attempts>3:
            say(name+'未确认成功，已停止。后台无响应时请用前台模式。')
            return
        if not io.perform(win,src,dest):
            say('窗口变化或输入未成功，暂停并重新检测')
            continue
        say('已发送操作 '+name+' '+str(src))
        if name=='升级酒馆':upgraded=now
        time.sleep(1.5 if dest else 1)
        if background:
            check=io.capture(win) if io.window()==win else None
            if check is not None and plan(check,play,after,True)==action:
                # One extra sample allows for loading and animations.
                time.sleep(2)
                if io.window()==win:
                    check=io.capture(win)
                    if check is not None and plan(check,play,after,True)==action:
                        say('后台操作后目标未变化，已暂停操作并退出。请改用前台模式。')
                        return

if __name__=='__main__':
    try:
        mode=sys.argv[1] if len(sys.argv)>1 else 'preview'
        if mode not in ('preview','start','auto','play','background'):raise SystemExit('未知模式')
        limit=1
        if mode not in ('start','preview'):
            print('自动操作有封号风险。', '仅匹配和结算' if mode=='auto' else '自动选择英雄、购买随从、上场、升本和结算')
            value=sys.argv[2] if len(sys.argv)==3 else input('对局数（0 不限，回车退出）> ').strip()
            if not value:sys.exit()
            if not value.isascii() or not value.isdecimal() or len(value)>9:raise SystemExit('请输入非负整数')
            limit=int(value)
        if mode!='preview':
            create=ctypes.windll.kernel32.CreateMutexW
            create.argtypes=[ctypes.c_void_p,w.BOOL,w.LPCWSTR]
            create.restype=w.HANDLE
            mutex=create(None,False,'MageSetupBattlegrounds')
            if not mutex or ctypes.windll.kernel32.GetLastError()==183:
                raise SystemExit('已有战棋脚本运行，请先按住 F12 停止。')
        run(mode,limit)
    except EOFError:pass
    except SystemExit as exc:
        if exc.code!='F12':raise
        say('已停止')
