"""Windows, Python 3.10+, pip install pillow numpy
python mage2.py calibrate shots   # six desktop PNG files in order
python mage2.py learn   F2 play, F3 confirm, F4 end turn, F5 win, F6 loss, F7 green end
Hover over the button/text center and press the key. F12 exits.
python mage2.py preview
python mage2.py run 1   (0 = repeat)
"""
import sys,time,ctypes,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageGrab
root=Path(__file__).resolve().parent/'mage2_cfg'
names=['play','confirm','end','win','loss','green_end','search','dark_end']
def green(im,board):
    a=np.asarray(im,dtype=int)
    r,g,b=a[:,:,:3].transpose(2,0,1)
    mask=(g>176)&(g>r+65)&(g>b+50)
    lo,hi,left,right=(510,668,403,1520) if board else (920,1078,465,1240)
    y,x=np.where(mask[lo:hi,left:right])
    peaks=[]
    while x.size:
        counts=np.bincount(x,minlength=right-left)
        score=np.convolve(counts,np.ones(135 if board else 89),'same')
        i=int(score.argmax())
        if score[i] < (140 if board else 85): break
        near=abs(x-i)<(83 if board else 54)
        cx=int((x[near].min()+x[near].max())/2)
        peaks.append((left+cx,592 if board else min(1040,lo+int(y[near].min())+58)))
        keep=abs(x-cx)>(115 if board else 69)
        x,y=x[keep],y[keep]
    if board:
        # A sleeping Z alone never wraps around the portrait.
        peaks=[(x,y) for x,y in peaks if mask[501:538,x-37:x+37].sum()>175
               and all(mask[532:628,x+d-14:x+d+14].any(axis=1).sum()>38 for d in (-65,65))]
    return sorted(peaks)

def power_ready(im):
    r,g,b=np.asarray(im.crop((1040,740,1260,900)),dtype=int).transpose(2,0,1)
    glow=(g>165)&(g>r+55)&(g>b+40)
    return all(region.sum()>210 for region in
               (glow[45:132,12:48],glow[45:132,168:204],glow[1:32,60:150]))

def enemies(im):
    # Opposing rows have either odd or even slot counts. Look for paired stats.
    a=np.asarray(im)
    def digit(x):
        w=a[458:505,x-19:x+19]
        return (w.min(2)>210).sum()>25 and (w.max(2)<65).sum()>35
    rows=[[(x,411) for x in range(960-76*n,961+76*n,152)
           if digit(x-40) and digit(x+40)] for n in (6,5)]
    return max(rows,key=len)

def shield(im,pt):
    # Inspect both slopes of the pointed shield below the portrait.
    x,_=pt
    a=np.asarray(im.crop((x-52,490,x+53,522)),dtype=float)
    r,g,b=a[:13,45:60].mean(axis=(0,1))
    gold=r>g+10 and g>b+65
    silver=max(r,g,b)-min(r,g,b)<25 and g>95
    if not (gold or silver):return False
    for side in (-1,1):
        d=np.arange(10,44)
        y=16-(d*.52).astype(int)
        edge=np.abs(a[y+5,52+side*d]-a[y-4,52+side*d]).mean(axis=1)
        if (edge>25).sum()<12:return False
    return True

def targets(im,face):
    row=enemies(im)
    shields=[p for p in row if shield(im,p)]
    return shields or [face]+row
def patch(im,x,y):
    return np.asarray(im.crop((x-56,y-19,x+56,y+19)),dtype=float)
def continue_prompt(im,ref):
    # Match the white lettering independently of the reward animation behind it.
    x,y,p=ref
    glyph=np.asarray(p).min(axis=2)>155
    if glyph.sum()<45:return False
    area=np.asarray(im.crop((x-68,y-37,x+68,y+37))).min(axis=2)>155
    if area.sum()<45:return False
    windows=np.lib.stride_tricks.sliding_window_view(area,glyph.shape)
    hits=np.count_nonzero(windows & glyph,axis=(-2,-1))
    return bool(np.any(2*hits>.60*(glyph.sum()+windows.sum(axis=(-2,-1)))))

def detect(im,refs):
    for n in ['search','win','loss','confirm','end','green_end','dark_end','play']:
        if n in refs:
            x,y,p=refs[n]
            if np.abs(patch(im,x,y)-p).mean()<17:return 'end' if n in ('green_end','dark_end') else n
    if 'end' in refs:
        x,y,_=refs['end']
        r,g,b=patch(im,x,y).transpose(2,0,1)
        # Yellow button with dark lettering, allowing small client-area shifts.
        yellow=(r>125)&(g>95)&(b<100)&(g>b+65)&(r>g)
        ink=(r<95)&(g<90)&(b<75)
        if yellow.mean()>.54 and all(col.mean()>.015 for col in np.hsplit(ink,4)):
            return 'end'
        if ((g>88)&(g>r+48)&(g>b+46)).mean()>.52 and (g<55).mean()>.035:return 'end'
        if ((g>155)&(g>r+40)&(g>b+50)).mean()>.43 and (g<90).mean()>.035:
            return 'end'
    if 'end' in refs:
        r,g,b=patch(im,1610,494).transpose(2,0,1)
        if (((r>150)&(g>125)&(g>b+75))|((g>145)&(g>r+45)&(g>b+50))).mean()>.6 and all(c.mean()>.02 for c in np.hsplit((r<100)&(g<95)&(b<90),4)):return 'end'
    if 'confirm' in refs:
        r,g,b=patch(im,966,860).transpose(2,0,1)
        if ((b>210)&(b>r+45)&(g>155)).mean()>.52 and (r<75).mean()>.035:return 'confirm'
    if 'play' in refs:
        x,y,p=refs['play']
        if any(np.abs(patch(im,x+i,y+j)-p).mean()<19 for i in range(-6,7,2) for j in range(-4,5,2)):return 'play'
    if 'loss_continue' in refs and continue_prompt(im,refs['loss_continue']):
        return 'result'
    return 'wait'
def calibrate(folder):
    files=sorted(Path(folder).glob('*.png'))
    if len(files)!=6:raise SystemExit('Use exactly six PNG files in chronological filename order')
    root.mkdir(exist_ok=True)
    samples={}
    for f in files:
        im=Image.open(f).convert('RGB')
        if abs(im.width/im.height-1.5)>.018:raise SystemExit('Expected full desktop screenshots')
        samples[f]=im.resize((2048,1365)).crop((1,42,2047,1299)).resize((1920,1080))
    items={}
    for idx,n,x,y in [(0,'play',1450,895),(1,'search',966,201),(2,'confirm',966,860),(3,'end',1619,496),(5,'loss',963,1027)]:
        p=patch(samples[files[idx]],x,y)
        if p.std()<12:raise SystemExit('Check file order: '+n)
        items[n]=(x,y,p)
    for f,expected in zip(files,['play','search','confirm','end','end','loss']):
        im=samples[f]
        print(f.name,detect(im,items),green(im,False),green(im,True))
        if detect(im,items)!=expected:raise SystemExit('Check image order and scaling')
    for n,(x,y,p) in items.items():
        (root/(n+'.json')).write_text(json.dumps([x,y,p.tolist()]))
    print('Templates saved')
def test():
    im=Image.new('RGB',(1920,1080))
    im.paste('lime',(830,930,915,935))
    im.paste('lime',(920,515,1000,525))
    for x in (895,1025):
        im.paste('lime',(x-5,536,x+5,622))
    im.paste('lime',(1170,525,1190,540))
    assert len(green(im,True))==len(green(im,False))==1
    refs={'end':(870,930,patch(im,870,930))}
    assert detect(im,refs)=='end'
    assert detect(Image.new('RGB',im.size,'white'),refs)=='wait'
    print('OK')
if __name__=='__main__' and sys.argv[1:]==['test']:
    test();sys.exit()
if __name__!='__main__':sys.exit('Run as a script')
from hs_window import u,w,window,key,capture,local,screen
class Paused(Exception):pass
def report(msg):
    line=time.strftime('%H:%M:%S ')+msg
    print(line,flush=True)
    with (root.parent/'status.log').open('a',encoding='utf-8') as out:print(line,file=out)
def guard():
    if mode=='run' and window()!=win:raise Paused
    if mode!='run' and window()!=win:raise SystemExit('Focus or size changed')
def snap():
    guard()
    frame=capture(win)
    guard()
    return frame
def move(x,y):
    guard()
    if not u.SetCursorPos(*screen(win,x,y)):raise SystemExit("Cursor move failed")
def click(pt,dest=None,right=False):
    move(*pt);time.sleep(.14);guard()
    u.mouse_event(8 if right else 2,0,0,0,0)
    try:
        time.sleep(.09)
        if dest:
            for i in range(1,13):
                move(*(a+(b-a)*i/12 for a,b in zip(pt,dest)))
                time.sleep(.018)
            time.sleep(.1)
    finally:u.mouse_event(16 if right else 4,0,0,0,0)
    time.sleep(.28)
park=(300,760)
hero=(965,202)
def act(src,dst):
    click(src,dst)

    click(park,right=True)
    time.sleep(.55)
def play_card(src):
    # Drop on the friendly board first, then select a target if needed.
    before=snap()
    click(src,(1240,595))
    time.sleep(.45)
    click(hero)
    click(park,right=True)
    time.sleep(.55)
    im=snap()
    if detect(im,refs)!='end':return
    if any(abs(src[0]-x)<36 for x,y in green(im,False)):
        # A spell restricted to minions may have rejected the hero.
        row=enemies(im)
        if row and np.abs(patch(before,*src)-patch(im,*src)).mean()<18:
            click(src,row[0])
            time.sleep(.5)
            click(park,right=True)
            im=snap()
            if detect(im,refs)!='end' or np.abs(patch(before,*src)-patch(im,*src)).mean()>18:return
        click(src,hero)
        time.sleep(.42)
        click(hero)
        click(park,right=True)
        time.sleep(.6)
if sys.argv[1:2]==['calibrate']:
    calibrate(sys.argv[2]);sys.exit()
mode=sys.argv[1] if len(sys.argv)>1 else 'preview'
if mode not in ('learn','preview','run'):raise SystemExit(__doc__)
once=mode=='preview' and sys.argv[2:]==['--once']
limit=int(sys.argv[2]) if len(sys.argv)>2 and not once else 1
if limit<0:raise SystemExit('Invalid count')
root.mkdir(exist_ok=True)
refs={}
for n in names+['loss_continue']:
    f=root/(n+'.json')
    if f.exists():
        x,y,data=json.loads(f.read_text())
        refs[n]=(x,y,np.array(data))
if mode=='run' and not {'confirm','end','play'}<=refs.keys():raise SystemExit('Learn F2-F4 first')
print('请按 Alt+Tab 切到炉石传说，窗口尺寸自动检测。按住 F12 停止。',flush=True)
if mode=='preview':
    print('缺少模板', sorted(set(names)-refs.keys()) or '无',flush=True)
    u.FindWindowW.restype=w.HWND
    u.FindWindowW.argtypes=[w.LPCWSTR,w.LPCWSTR]
    h=next((v for title in ('Hearthstone','炉石传说','爐石戰記') if (v:=u.FindWindowW(None,title))),None)
    if h:
        rect=w.RECT()
        u.GetClientRect(h,ctypes.byref(rect))
        print('客户区',rect.right,rect.bottom,'已在前台' if h==u.GetForegroundWindow() else '等待切回游戏',flush=True)
    else:
        print('未找到炉石窗口，请启动游戏并切至前台。',flush=True)
while not (win:=window()):
    if once:raise SystemExit('需要前台炉石窗口，客户区至少 640×480，宽高比至少 1.25。')
    time.sleep(.15)
if mode=='learn':
    while True:
        guard()
        for i,n in enumerate(names[:6],113):
            if key(i):
                p=w.POINT();u.GetCursorPos(ctypes.byref(p))
                x,y=local(win,p.x,p.y)
                if not (56<x<1864 and 19<y<1061):continue
                move(*park);time.sleep(.6)
                a=patch(snap(),x,y)
                if a.std()<14:print('Low contrast, retry');continue
                (root/(n+'.json')).write_text(json.dumps([x,y,a.tolist()]))
                print('Saved',n,x,y,flush=True)
        time.sleep(.1)
heartbeat=0;started=0;locked=False;last=time.monotonic()
result_clicks=0
while True:
    time.sleep(.45)
    if mode=='preview':
        if not once:
            win=window()
            if not win:
                print('预览暂停，切回炉石并恢复窗口后自动继续。按住 F12 退出。',flush=True)
                while not (win:=window()):time.sleep(.15)
                print('预览已恢复',flush=True)
        try:
            im=snap()
        except SystemExit as exc:
            if once or exc.code!='Focus or size changed':raise
            continue
        if window()!=win:
            if once:raise SystemExit('窗口已变化')
            continue
        state=detect(im,refs)
        labels=dict(wait='未匹配按钮',play='开始',confirm='起手确认',end='结束回合',search='匹配中',win='胜利',loss='败北',result='结算继续')
        print(labels[state],'手牌候选',green(im,False),'随从候选',green(im,True),flush=True)
        if once:break
        continue
    try:
        im=snap();state=detect(im,refs)
        if time.monotonic()>heartbeat:
            heartbeat=time.monotonic()+4
            im.resize((640,360)).save('game.jpg')
            report('检测中 '+state)
        if state in ('wait','search'):
            if time.monotonic()-last>180:raise SystemExit('Unknown screen timeout')
            continue
        time.sleep(.25)
        if detect(snap(),refs)!=state:continue
        last=time.monotonic()
        report('识别到 '+state)
        if state in ('win','loss','result'):
            locked=False
            if result_clicks>=3:raise SystemExit('连续三次未离开结算页，已停止')
            result_clicks+=1
            click(refs.get(state,refs.get('loss_continue',(960,1020)))[:2])
            report('已点击结算继续')
            move(*park);time.sleep(3)
            continue
        if state=='play':
            if locked:raise SystemExit('未确认进入对局，停止重复点击开始')
            if limit and started>=limit:
                report('已回到套牌页，达到设定局数')
                break
            result_clicks=0
            locked=True;started+=1
            report(f'开始第 {started} 局')
        if state in ('confirm','end'):
            locked=False
            result_clicks=0
            started=max(started,1)
        if state!='end':
            click(refs[state][:2]);report('已点击 '+state);move(*park);time.sleep(3)
            continue
        move(*park)
        deadline=time.monotonic()+51
        for board in [False,True]:
            tried=set()
            while time.monotonic()<deadline-(21 if not board else 0):
                im=snap()
                if detect(im,refs)!='end':break
                points=green(im,board)
                src=next((p for p in points if all(abs(p[0]-q)>38 for q in tried)),None)
                if not src:break
                tried.add(src[0])
                if board:
                    for target in targets(im,hero):
                        if time.monotonic()>deadline:break
                        im=snap()
                        if detect(im,refs)!='end' or not any(abs(src[0]-p[0])<45 for p in green(im,True)):break
                        report('尝试攻击 '+str(src));act(src,target)
                else:
                    report('尝试出牌 '+str(src));play_card(src)
                    if len(green(snap(),False))<len(points):tried.clear()
        im=snap()
        if detect(im,refs)=='end' and power_ready(im):
            time.sleep(.25)
            im=snap()
            if detect(im,refs)=='end' and power_ready(im):
                report('尝试使用法师火焰冲击')
                click((1150,830))
                click(hero)
                click(park,right=True)
                time.sleep(.85)
                report('技能仍高亮' if power_ready(snap()) else '技能高亮已消失')
        if detect(snap(),refs)=='end':
            click(refs['end'][:2]);report('已点击结束回合');move(*park);time.sleep(2)
    
    except Paused:
        report('已暂停，等待切回炉石')
        while not (win:=window()):time.sleep(.15)
        last=time.monotonic()
        report('已恢复，重新识别画面')
report('已停止')
