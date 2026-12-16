from pathlib import Path
from functools import lru_cache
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

def upgrade_point(im):
    return lit_button(im,('upgrade',771,206,34,27,52,45))

def lit_button(im,mark):
    score,(x,y)=locate(im,mark)
    if score>25:return None
    r,g,b=np.asarray(im.crop((x-72,y-56,x+73,y+58)),dtype=int).transpose(2,0,1)
    green=(g>155)&(g>r+55)&(g>b+55)
    if all(edge.any(1).sum()>25 for edge in (green[:,:25],green[:,-25:])):
        return x,y

def discover(im):
    return locate(im,('discover',964,155,101,22,85,80))[0]<=28

def discovery_confirm(im):
    # Search only below the cards, away from the blue Hide button on the left.
    r,g,b=np.asarray(im.crop((900,740,1020,995)),dtype=np.int16).transpose(2,0,1)
    blue=(b>185)&(b>r+42)&(g>140)
    if blue.sum()<1500:return
    score,point=locate(im,('confirm',965,856,62,20,95,125))
    if score>30:return
    x,y=point
    r,g,b=np.asarray(im.crop((x-56,y-19,x+56,y+19)),dtype=int).transpose(2,0,1)
    if ((b>185)&(b>r+42)&(g>140)).mean()>.38:return point

def discovery_cards(im):
    r,g,b=np.asarray(im.crop((0,380,1920,626)),dtype=np.int16).transpose(2,0,1)
    edge=((g>175)&(g>r+50)&(g>b+45)).sum(0)>100
    runs=np.split(np.flatnonzero(edge),np.flatnonzero(np.diff(np.flatnonzero(edge))>6)+1)
    bars=[int(np.median(a)) for a in runs if len(a)>=4]
    choices=[(a+b)//2 for a,b in zip(bars,bars[1:]) if 235<b-a<360]
    return sorted(choices,key=lambda x:abs(x-960))

def discovery_action(im,recent=False,alternate=False):
    visible=discover(im)
    if visible or recent:
        confirm=discovery_confirm(im)
        if confirm:return ('确认发现',confirm,None)
    if visible:
        cards=discovery_cards(im)
        if cards:
            x=cards[1] if alternate and len(cards)>1 else cards[0]
            return ('发现选择',(x,495),None)
        # The header can appear before the cards. Never act on the shop behind it.
        return ('等待发现',None,None)

def time_shop(im):
    return (locate(im,('clock',1040,245,30,25,24,22))[0]<23 and
            (locate(im,('dragon',965,200,50,44,30,26))[0]<38 or
             (money(im,True)>0 and not shop(im) and bool(offers(im,True)))))

def money(im,special):
    count=0
    for x in range(1364,1699,33):
        r,g,b=np.asarray(im.crop((x-6,994,x+6,1010))).mean((0,1))
        if not ((b>65 and b>r+20) if special else (r>158 and g>97 and b<145)):break
        count+=1
    return count

def health(r,g,b,x,y):
    zone=np.s_[y-13:y+19,x+25:x+56]
    return ((r[zone]>126)&(r[zone]>g[zone]+65)&(r[zone]>b[zone]+55)).sum()>75

def offers(im,special=False):
    r,g,b=np.asarray(im,dtype=np.int16).transpose(2,0,1)
    glow=((g>165)&(g>r+48)&(g>b+45)) if special else ((b>160)&(g>120)&(b>r+65)&(g>r+45))
    out=[]
    for x in range(421,1500,77):
        zone=np.s_[309:340,x-21:x+21]
        if ((r[zone]>75)&(b[zone]>65)&(g[zone]<70)).sum()<180:continue
        if not all(glow[350:420,x+d-16:x+d+16].any(1).sum()>17 for d in (-66,66)):continue
        out.append(((x,402),health(r,g,b,x,450)))
    return out

def board(im):
    r,g,b=np.asarray(im,dtype=np.int16).transpose(2,0,1)
    for x in range(498,1440,77):
        if not health(r,g,b,x,638):continue
        zone=np.s_[619:660,x-60:x-23]
        if ((r[zone]>165)&(g[zone]>115)&(b[zone]<105)).sum()>34:yield x,590

def friendly(im):
    return min(board(im),key=lambda pt:abs(pt[0]-960),default=None)

def ready_cards(im):
    r,g,b=np.asarray(im.crop((510,921,1320,1075)),dtype=int).transpose(2,0,1)
    glow=(g>160)&(g>r+65)&(g>b+48)
    purple=(r>95)&(b>60)&(g<65)
    candidates=[]
    for x in range(78,725,4):
        left,right=[glow[:,x+d-14:x+d+14].any(1).sum() for d in (-66,66)]
        badge=purple[:70,x-75:x-33].sum()
        if min(left,right)>27 or (badge>130 and max(left,right)>28):
            candidates.append((left+right+min(badge,200)/5,x))
    # Adjacent samples often describe the same glowing card.
    centers=[]
    for _,x in sorted(candidates,reverse=True):
        if all(abs(x-other)>=105 for other in centers):
            centers.append(x)
            yield x+510,1010

def ready_hand(im):
    return next(ready_cards(im),None)

def hand_action(im,allies,blocked):
    targets=sorted(allies,key=lambda pt:abs(pt[0]-960)) or [(1110,602)]
    for src in ready_cards(im):
        for dest in targets:
            if any(k[0]=='手牌目标' and abs(k[1]-src[0])<50 and k[2]==dest for k in blocked):
                continue
            return '使用手牌',src,dest

def remember_target(blocked,action):
    _,src,dest=action
    blocked['手牌目标',src[0],dest]=time.monotonic()+45

def same_card(before,after,src):
    # Compare the art at the original slot even if a different card now glows brighter.
    x,y=src
    original=np.asarray(before.crop((x-34,y-30,x+34,y+26)),dtype=np.int16)
    for dx in (0,-4,4,-8,8):
        current=np.asarray(after.crop((x-34+dx,y-30,x+34+dx,y+26)),dtype=np.int16)
        if np.abs(original-current).mean()<38:return True
    return False

def perform(win,src,dest=None,*,starting=False,upgrade=False,refresh=False):
    if window()!=win:return False
    pos=screen(win,*src)
    if not u.SetCursorPos(*pos):return False
    time.sleep(.36 if upgrade or refresh else .32 if starting else .1)
    cursor=w.POINT()
    if not u.GetCursorPos(ctypes.byref(cursor)) or (cursor.x,cursor.y)!=pos or window()!=win:return False
    u.mouse_event(2,0,0,0,0)
    try:
        time.sleep(.20 if refresh else .18 if upgrade else .16)
        if dest:
            target=screen(win,*dest)
            for i in range(1,29):
                if window()!=win:return False
                u.SetCursorPos(*(round(a+(b-a)*i/28) for a,b in zip(pos,target)))
                time.sleep(.023)
            time.sleep(.22)
    finally:u.mouse_event(4,0,0,0,0)
    time.sleep(.90 if refresh else .60)
    if not (starting or upgrade or refresh) and window()==win:
        # Leave the cursor alone if the user moved it during the pause.
        if u.GetCursorPos(ctypes.byref(cursor)) and (cursor.x,cursor.y)==(target if dest else pos):
            u.SetCursorPos(*screen(win,400,746))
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

HERO_CENTERS=(784,1156)

def hero_highlight(im,x):
    r,g,b=np.asarray(im.crop((x-170,280,x+170,570)),dtype=int).transpose(2,0,1)
    glow=(g>150)&(g>r+48)&(g>b+42)
    return glow[:48,90:250].sum()>160 and max(glow[:,:50].sum(),glow[:,-50:].sum())>300

def choose(im,blocked=()):
    if locate(im,('choose',963,134,140,20,22,55))[0]>28:return
    score,point=locate(im,('confirm',965,854,62,20,22,36))
    cx,cy=point
    r,g,b=np.asarray(im.crop((cx-56,cy-19,cx+56,cy+19)),dtype=int).transpose(2,0,1)
    blue=((b>185)&(b>r+42)&(g>140)).mean()>.38
    # Hover alone can produce a green rim. Only the enabled button confirms selection.
    if blue:
        if score<38:return ('确认英雄',point,None)
        return
    gray=((abs(r-b)<16)&(abs(g-b)<16)&(r>75)&(r<210)).mean()
    if gray<.45:return
    for x in sorted(HERO_CENTERS,key=lambda x:not hero_highlight(im,x)):
        if ('选择英雄',x) in blocked:continue
        r,g,b=np.asarray(im.crop((x-94,591,x+94,659)),dtype=int).transpose(2,0,1)
        if ((r>75)&(b>75)&(g<r-32)&(g<b-32)).mean()>.35:
            return ('选择英雄',(x,460),None)

def hero_click(io,win,action,blocked):
    # Recheck immediately before input, especially if an animation just completed.
    def read():
        if io.window()!=win:return
        frame=io.capture(win)
        if frame is not None and io.window()==win:return choose(frame,blocked)

    current=read()
    if current!=action:return
    name,point,_=current
    if name=='选择英雄':
        x=point[0]
        slot=HERO_CENTERS.index(x)+2
        say(f'选择第 {slot} 位英雄，点击位置 {screen(win,*point)}')
        # Keep the pointer still after release, as for the lobby start button.
        if not io.perform(win,point,starting=True):
            say('选英雄时窗口或鼠标变化，重新定位')
            return
        deadline=time.monotonic()+2.4
        while time.monotonic()<deadline:
            time.sleep(.15)
            current=read()
            if current and current[0]=='确认英雄':break
        else:
            blocked[('选择英雄',x)]=time.monotonic()+5
            say(f'第 {slot} 位点击后未检测到蓝色确认，仍在选人时尝试中间另一位')
            return
    point=current[1]
    if not io.perform(win,point,starting=True):
        say('确认点击未发送，将重新识别')
        return
    say(f'检测到蓝色确认，已点击 {screen(win,*point)}')
    time.sleep(.8)
    current=read()
    if current and current[0]=='确认英雄':
        say('确认按钮仍亮，稍后重试确认')

@lru_cache(None)
def digit(n):
    with Image.open(ROOT/f'bg_price{n}.png') as img:
        return np.asarray(img.convert('1'))

def price(im,x,minion,special):
    # Match the white numeral within its coin, allowing small layout shifts.
    cx=x-(43 if minion else 58)
    mask=np.asarray(im.crop((cx-20,330,cx+20,370))).min(2)>196
    windows=np.lib.stride_tricks.sliding_window_view(mask,digit(1).shape)
    counts=windows.sum((-2,-1))
    def score(t):
        return (2*(windows&t).sum((-2,-1))/(counts+t.sum())).max()
    scores=sorted(((score(digit(n)),n) for n in (1,2,3)),reverse=True)
    best,n=scores[0]
    if best>.72 and best-scores[1][0]>.055:return n
    if minion and not special:return 3

BUY=('购买随从','时光购买','购买法术')

def key_for(action):
    return action[0],action[1][0] if action[0] in BUY+('选择英雄',) else 0

def early_tier(im,point):
    # One and two stars occupy a single middle row on the tavern badge.
    x,y=point
    r,g,b=np.asarray(im.crop((x+79,y-5,x+130,y+39)),dtype=int).transpose(2,0,1)
    gold=(r>150)&(g>90)&(b<90)&(r>b+90)
    if gold[:13].sum()>14 or gold[31:].sum()>14:return None
    if gold[13:31,17:34].sum()>45 and gold.sum()<120:return 1
    if gold[13:31,:17].sum()>35 and gold[13:31,34:].sum()>35:return 2

def fee_shape(im,point):
    # Discounted numerals are green, full-price numerals white.
    x,y=point
    r,g,b=np.asarray(im.crop((x-19,y-55-19,x+21,y-55+21)),dtype=int).transpose(2,0,1)
    return (g>170)&((b>160)|(r<100))

class UpgradePolicy:
    def __init__(self):
        self.first=None
        self.last_seen=None
        self.last_coins=None
        self.refilled=False

    def observe(self,coins):
        # A break in regular shopping followed by a refill also handles a
        # capped discount or two very similar price glyphs.
        now=time.monotonic()
        if self.first is not None and self.last_seen is not None:
            if now-self.last_seen>=5 and coins>self.last_coins:
                self.refilled=True
        self.last_seen,self.last_coins=now,coins

    def ready(self,im,point):
        if early_tier(im,point):return True
        if self.refilled:return True
        fee=fee_shape(im,point)
        if fee.sum()<70:return False
        if self.first is None:
            self.first=fee
            self.since=time.monotonic()
            say('升 4 本及以上，先买怪，等待升本费用下降一次')
            return False
        if time.monotonic()-self.since<5:return False
        # Compare shapes with a small tolerance for capture jitter.
        difference=min(np.count_nonzero(self.first ^ np.roll(fee,(i,j),(0,1)))
                       for i in (-1,0,1) for j in (-1,0,1))
        return difference>0.14*(self.first.sum()+fee.sum())

def blank_point(im):
    # Leave room for the cropped sides of a 4:3 client.
    for x,y in ((200,145),(200,865),(285,345),(285,780)):
        patch=np.asarray(im.crop((x-25,y-20,x+25,y+20)))
        if patch.std((0,1)).max()<10 and patch.mean()<115:return x,y

def new_quest(im):
    def colors(box):
        return np.asarray(im.crop(box),dtype=np.int16).transpose(2,0,1)
    r,g,b=colors((715,210,1210,270))
    if ((r>155)&(r>g)&(g>b+25)).mean()<.30:return False
    r,g,b=colors((720,270,1200,305))
    if ((b>175)&(b>r+45)).mean()<.10:return False
    # Check the card background and crown, independent of task text or progress.
    for x in (595,960,1325):
        r,g,b=colors((x-125,400,x+125,670))
        if ((r>155)&(r>g)&(g>b+25)).mean()>.4 and ((r>95)&(b>65)&(g<70)).mean()>.018:
            return True
    return False

def navigation(im):
    if locate(im,('menu',960,405,98,20,18,24))[0]<22:
        return ('进入酒馆战棋',(960,405),None)
    if locate(im,('door',960,873,125,32,18,24))[0]<24:
        return ('登录点击开始',(960,873),None)

def task_action(im,after):
    if new_quest(im) or locate(im,('daily',965,238,89,19,18,24))[0]<21:name='关闭新任务'
    elif after and locate(im,('quest',738,776,58,41,30,160))[0]<18:name='关闭任务进度'
    else:return
    point=blank_point(im)
    if point:return name,point,None

class IdlePage:
    def __init__(self):
        self.ref=None

    def check(self,win,im,now):
        sample=np.asarray(im.resize((64,36)),dtype=np.int16)
        if self.ref is None or self.win!=win or np.abs(sample-self.ref).mean()>3:
            self.ref,self.win,self.since=sample,win,now
            return
        if now-self.since<25 or sample.std()<12:return
        point=blank_point(im)
        if not point or shop(im) or time_shop(im):return
        if locate(im,('queue',970,195,100,24,32,38))[0]<25:return
        if locate(im,('choose',963,134,140,20,22,55))[0]<28 or discover(im):return
        # A colored leaderboard indicates an active battleground.
        strip=sample[7:30,5:10]
        if (np.ptp(strip,axis=2)>75).mean()>.18:return
        return '页面停滞点空白',point,None

def plan(im,play=True,after=False,can_upgrade=True,blocked=(),sell=False,policy=None,recent=False):
    if result(im):return ('关闭结算',(964,661),None)
    task=task_action(im,after)
    if task:return task
    nav=navigation(im)
    if nav:return nav
    pt=find_start(im)
    if pt:return ('开始',pt,None)
    if not play:return
    hero=choose(im,blocked)
    if hero:return hero
    choice=discovery_action(im,recent)
    if choice:return None if choice[0]=='等待发现' else choice
    special=time_shop(im)
    if not special and not shop(im):return
    def available(action):
        return key_for(action) not in blocked

    coins=money(im,special)
    if policy is not None and not special:policy.observe(coins)
    if not special and can_upgrade and ('升级酒馆',0) not in blocked:
        point=upgrade_point(im)
        if point and (policy.ready(im,point) if policy is not None else early_tier(im,point)):
            return ('升级酒馆',point,None)
    allies=list(board(im))
    full=all((x,590) in allies for x in range(498,1440,154))
    if not special:
        use=hand_action(im,allies,blocked)
        if use:return use
    if coins<=0:return
    choices=offers(im,special)
    spell=None
    for point,minion in choices:
        cost=price(im,point[0],minion,special)
        if cost is None or cost>coins:continue
        name='时光购买' if special else '购买随从' if minion else '购买法术'
        buy=(name,point,(927,1032))
        if not available(buy):continue
        if minion:
            if not full or special:return buy
        elif spell is None:spell=buy
    if special or (coins<3 and spell):return spell
    if spell:return spell
    if sell and full and coins==2 and ('出售随从',0) not in blocked and not ready_hand(im):
        return ('出售随从',(1422,590),(965,205))
    if ('刷新酒馆',0) not in blocked:
        refresh=lit_button(im,('refresh',1143,205,34,26,24,20))
        if refresh:return ('刷新酒馆',refresh,None)

def say(msg):
    line=time.strftime('%H:%M:%S ')+msg
    try:print(line,flush=True)
    except (OSError,UnicodeError):pass
    try:
        with (ROOT/'战棋日志.txt').open('a',encoding='utf-8') as f:print(line,file=f)
    except (OSError,UnicodeError):pass

def changed(before,after,action):
    name,src,_=action
    if name in BUY:
        special=name=='时光购买'
        if money(after,special)<money(before,special):return '可用货币减少'
        if discover(after):return '进入发现'
        if not ready_hand(before) and ready_hand(after):return '出现可用手牌'
        if len(offers(after,special))<len(offers(before,special)):return '高亮商品减少'
    elif name=='升级酒馆':
        # A hover tooltip or a phase change can hide the button without upgrading.
        if locate(after,('ice',1266,179,32,28,24,20))[0]>32:return None
        if money(after,False)<money(before,False):return '可用金币减少'
        badge=(840,212,908,270)
        diff=np.abs(np.asarray(before.crop(badge),dtype=float)-np.asarray(after.crop(badge)))
        if diff.mean()>18 and shop(after) and not upgrade_point(after):return '酒馆星级标记变化'
    elif name=='使用手牌':
        if discover(after):return '进入发现'
        if not ready_hand(after):return '手牌高亮消失'
        if not same_card(before,after,src):return '手牌画面变化'
    return None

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
    prev_at=-100
    policy=UpgradePolicy()
    upgraded=-100
    blocked={}
    lobby_since=None
    sell=(ROOT/'允许卖随从.txt').is_file()
    if play:say('优先购买随从，自动刷新。满场卖最右随从'+('已开启' if sell else '已关闭'))
    idle=IdlePage()
    discovery_until=0
    recovery=None
    if mode in ('play','auto','background'):
        from bg_reconnect import Recovery
        recovery=Recovery(background,say)
        say('已开启战网自动重连。主动退出游戏前请先按住 F12 停止挂机')
    started=heartbeat=time.monotonic()
    while True:
        try:
            time.sleep(.35)
            now=time.monotonic()
            if mode in ('start','preview') and now-started>60:
                say('等待超时，未点击。')
                return
            win=io.window()
            im=io.capture(win) if win else None
            if im is None or io.window()!=win:
                last=None
                idle=IdlePage()
                if recovery and not (limit and count>=limit and after):
                    recovery.missing(now)
                if now>=heartbeat:
                    say('等待游戏窗口或有效画面')
                    heartbeat=now+8
                continue
            if recovery:
                recovery.seen(win,now)
                if recovery.check_version(win,now):continue
            blocked={key:until for key,until in blocked.items() if until>now}
            action=plan(im,play,after,now-upgraded>4,blocked,sell,policy,now<discovery_until)
            if action:idle=IdlePage()
            elif mode in ('play','background','auto'):
                action=idle.check(win,im,now)
            if not action or action[0]!='开始':lobby_since=None
            if action and key_for(action) in blocked:action=None
            if not action:
                last=None
                if now>=heartbeat:
                    say('等待匹配、战斗或可操作画面')
                    heartbeat=now+15
                continue
            name,src,dest=action
            stable=last==(win,action)
            if name in ('开始','使用手牌','升级酒馆','发现选择','确认发现','刷新酒馆') and last and last[0]==win and last[1][0]==name:
                stable=near(last[1][1],src) and last[1][2]==dest
            if not stable:
                last=win,action
                continue
            last=None
            if mode=='preview':
                say('预览识别到 '+name+'，屏幕坐标 '+str(screen(win,*src)))
                return
            if name in ('登录点击开始','进入酒馆战棋'):
                if mode=='start':continue
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None or navigation(fresh)!=action or task_action(fresh,after):continue
                if io.perform(win,src,starting=True):
                    say('重连导航，已点击 '+name)
                    blocked[key_for(action)]=time.monotonic()+6
                    previous=None
                    idle=IdlePage()
                continue
            if name in ('关闭新任务','关闭任务进度','页面停滞点空白'):
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None:continue
                check=idle.check(win,fresh,now) if name=='页面停滞点空白' else task_action(fresh,after)
                if check!=action:continue
                idle=IdlePage()
                if io.perform(win,src):
                    say(name+'，已点空白处 '+str(src))
                    blocked[key_for(action)]=time.monotonic()+2
                    time.sleep(1)
                continue
            if mode=='start' and name!='开始':continue
            if name=='开始':
                if locked:
                    if lobby_since is None:
                        lobby_since=now
                        say('再次识别到大厅，等待 15 秒确认是否已返回')
                    if now-lobby_since<15:continue
                    locked=False
                    lobby_since=None
                if limit and count>=limit:
                    say('已回到大厅，达到局数，停止')
                    return
                outcome=start_match(io,win,src,background)
                if outcome=='changed':
                    say('点击前窗口或鼠标发生变化，正在重新定位。')
                    continue
                if outcome=='failed':
                    if mode=='start':
                        say('开始按钮仍在，未进入匹配')
                        return
                    say('开始按钮仍在，15 秒后重新检测匹配')
                    blocked[key_for(action)]=time.monotonic()+15
                    continue
                if outcome=='unknown':
                    say('点击后画面变化，未确认匹配，避免重复点击。')
                    if mode=='start':return
                    previous=None
                    # Wait for visible confirmation even if the user switched windows.
                    deadline=time.monotonic()+12
                    while time.monotonic()<deadline:
                        time.sleep(.5)
                        active=io.window()
                        frame=io.capture(active) if active else None
                        if frame is None or io.window()!=active:continue
                        if locate(frame,('queue',970,195,100,24,32,38))[0]<20:
                            outcome='queue'
                            break
                        if task_action(frame,after) or navigation(frame):
                            outcome='task'
                            break
                        if choose(frame) or shop(frame) or result(frame):
                            outcome='game'
                            break
                    else:
                        say('未确认进入对局，继续等待可识别画面')
                        blocked[key_for(action)]=time.monotonic()+10
                        continue
                if outcome=='task':
                    blocked[key_for(action)]=time.monotonic()+10
                    continue
                count+=1
                locked=True
                after=False
                upgraded=-100
                policy=UpgradePolicy()
                discovery_until=0
                blocked.clear()
                previous=None
                say(f'第 {count} 局，'+('已确认正在搜寻对手' if outcome=='queue' else '已确认进入对局'))
                if mode=='start':return
                continue
            if name!='关闭结算' and not locked:
                locked=True
                after=False
                count+=1
            if name=='关闭结算' and not after:
                if not locked:count+=1
                discovery_until=0
                blocked.clear()
                after=True
                locked=False
            # Reject stalled actions rather than clicking indefinitely.
            if previous and now-prev_at<15 and previous[0]==name and near(previous[1],src):attempts+=1
            else:attempts=1
            previous=action
            prev_at=now
            if attempts>2:
                delay=3 if name in ('选择英雄','确认英雄','发现选择','确认发现','刷新酒馆') else 20
                blocked[key_for(action)]=now+delay
                say(f'{name}连续两次未确认，跳过此目标 {delay} 秒，继续挂机')
                previous=None
                continue
            if name in ('选择英雄','确认英雄'):
                hero_click(io,win,action,blocked)
                continue
            if name in ('发现选择','确认发现'):
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None:continue
                current=discovery_action(fresh,time.monotonic()<discovery_until,attempts==2)
                if not current or current[0]!=name:continue
                point=current[1]
                if not io.perform(win,point,starting=True):continue
                say(f'已点击{name} {point}')
                discovery_until=time.monotonic()+5
                time.sleep(.65)
                check=io.capture(win) if io.window()==win else None
                if check is None:continue
                follow=discovery_action(check,True)
                if follow and follow[0]=='确认发现' and name=='发现选择':
                    if io.perform(win,follow[1],starting=True):
                        say('发现后已点击蓝色确认 '+str(follow[1]))
                        previous=follow
                        attempts=1
                        time.sleep(.7)
                elif not follow:
                    say('发现界面已消失，继续识别')
                    previous=None
                elif follow[0]=='发现选择':
                    box=(430,420,1490,680)
                    diff=np.abs(np.asarray(fresh.crop(box),float)-np.asarray(check.crop(box))).mean()
                    if diff>30:
                        say('发现选项已变化，继续选择')
                        previous=None
                    else:say('发现界面仍在，将重新检查确认按钮和其他选项')
                continue
            if name=='刷新酒馆':
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None:continue
                current=plan(fresh,play,after,now-upgraded>4,blocked,sell,policy,now<discovery_until)
                if not current or current[0]!=name or not near(current[1],src):continue
                balance=money(fresh,False)
                if not io.perform(win,current[1],refresh=True):continue
                say(f'剩余 {balance} 金币，已点击刷新酒馆 {current[1]}，光标保持原位')
                for _ in range(5):
                    time.sleep(.32)
                    if io.window()!=win:break
                    check=io.capture(win)
                    if check is None or io.window()!=win:break
                    # Hover can change the refresh icon. Verify the freeze icon instead.
                    if locate(check,('ice',1266,179,32,28,24,20))[0]>32:continue
                    remaining=money(check,False)
                    if remaining<balance:
                        say(f'刷新后金币 {balance} → {remaining}，重新检查商品')
                        previous=None
                        break
                else:say('刷新扣费未确认，稍后重新检测')
                blocked[key_for(action)]=time.monotonic()+1.5
                continue
            if name=='出售随从':
                blocked[key_for(action)]=now+90
            if name in BUY and attempts==2:dest=(960,1050)
            if name=='升级酒馆':
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None or not shop(fresh) or not near(upgrade_point(fresh),src):continue
                if not policy.ready(fresh,src):continue
                im=fresh
                tier=early_tier(im,src)
                say(f'准备升到 {tier+1} 本' if tier else '已检测到费用变化或新回合补币，升本按钮可用')
                say(f'升本第 {attempts} 次，点击位置 {screen(win,*src)}，保持原位')
                if not io.perform(win,src,upgrade=True):
                    say('光标或窗口变化，已取消升本点击')
                    continue
                for _ in range(7):
                    time.sleep(.35)
                    if io.window()!=win:break
                    check=io.capture(win)
                    if check is None or io.window()!=win:break
                    evidence=changed(im,check,action)
                    if evidence:
                        say('升级酒馆后观察到'+evidence)
                        policy=UpgradePolicy()
                        upgraded=time.monotonic()
                        previous=None
                        break
                else:
                    say('未确认金币或星级变化，重新检测升本按钮')
                continue
            if name=='使用手牌':
                # A failed target must not trigger the generic all-hand cooldown.
                previous=None
                fresh=io.capture(win) if io.window()==win else None
                if fresh is None or discover(fresh) or not shop(fresh):continue
                current=hand_action(fresh,list(board(fresh)),blocked)
                if not current or not near(current[1],src) or current[2]!=dest:continue
                im=fresh
            if not io.perform(win,src,dest):
                say('窗口变化或输入未成功，暂停并重新检测')
                continue
            say('已发送操作 '+name+' '+str(src)+(' → '+str(dest) if dest else ''))
            if name=='使用手牌':remember_target(blocked,action)
            time.sleep(1.5 if dest else 1)
            if name in BUY+('使用手牌',):
                check=io.capture(win) if io.window()==win else None
                if check is None or io.window()!=win:continue
                evidence=changed(im,check,action)
                if name=='使用手牌':
                    if evidence and (evidence=='进入发现' or not same_card(im,check,src)):
                        for k in list(blocked):
                            if k[0]=='手牌目标' and abs(k[1]-src[0])<50:del blocked[k]
                    elif not evidence:
                        say(f'手牌仍在，跳过已试目标 {dest}，继续检查其他随从和手牌')
                        continue
                if evidence:
                    say(name+'后观察到'+evidence)
                    previous=None
                else:
                    say('暂未确认'+name+'生效，将重新识别')
                continue
        except (Exception,SystemExit) as exc:
            if isinstance(exc,SystemExit) and exc.code!='目标在游戏窗口之外，已停止':raise
            last=None
            idle=IdlePage()
            if previous:
                blocked[key_for(previous)]=time.monotonic()+10
                previous=None
            say(f'操作异常 {type(exc).__name__} {exc}，2 秒后继续识别')
            time.sleep(2)

if __name__=='__main__':
    try:
        mode=sys.argv[1] if len(sys.argv)>1 else 'preview'
        if mode not in ('preview','start','auto','play','background'):raise SystemExit('未知模式')
        limit=1
        if mode not in ('start','preview'):
            print('自动操作有封号风险。', '仅匹配和结算，不买怪。自动对局请用菜单 9 或 B。' if mode=='auto' else '自动选择英雄、购买、使用手牌、发现、升本、时光酒馆和结算')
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
