import sys,subprocess,os,tempfile,shutil
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
def run(*args):
    return subprocess.call([sys.executable,'mage2.py',*args])
if run('test'):sys.exit(1)
while True:
    ready=all((Path('mage2_cfg')/(n+'.json')).exists() for n in ['play','confirm','end'])
    print('\n核心法师 |', '已找到基础模板' if ready else '等待校准')
    print('1 选择六张截图校准    2 只预览识别    3 手动学习按钮')
    print('4 单局    5 连续对战（可设局数）    0 退出')
    print('6 战棋开始一次    7 战棋只读预览    8 仅匹配和关结算（不买怪）')
    print('9 战棋自动对局（前台）    B 战棋自动对局（后台试用，不能最小化）')
    print('窗口尺寸自动检测，切到游戏前台。按住 F12 停止当前模式。')
    k=input('请选择 > ').strip()
    if k=='0':break
    if k.upper() in ('8','9','B'):
        count=input('自动匹配有封号风险。输入局数（0 不限，回车取消）> ').strip()
        if count:subprocess.call([sys.executable,'battlegrounds.py',{'8':'auto','9':'play','B':'background'}[k.upper()],count])
        continue
    if k in ('6','7'):
        subprocess.call([sys.executable,'battlegrounds.py','start' if k=='6' else 'preview'])
        continue
    if k=='1':
        from tkinter import Tk,filedialog
        w=Tk()
        w.withdraw()
        files=sorted(filedialog.askopenfilenames(title='选取六张原始截图，按文件名排序',filetypes=[('PNG','*.png')]))
        w.destroy()
        if len(files)!=6:
            print('需要六张 PNG 图片。')
            continue
        for name,f in zip(['套牌','搜索','起手','己方回合','随从可攻击','结算'],files):
            print(name,Path(f).name)
        if input('顺序正确按 Y 确认 > ').lower()!='y':continue
        with tempfile.TemporaryDirectory() as folder:
            for i,f in enumerate(files):shutil.copyfile(f,Path(folder)/f'{i}.png')
            if run('calibrate',folder):print('校准失败，请检查截图或使用手动学习。')
    elif k=='3':
        print('鼠标放在按钮中心按键，F2 开始，F3 确认，F4 黄色结束回合，F5 胜利继续，F6 失败继续，F7 绿色结束回合。')
        run('learn')
    elif k in ('2','4','5'):
        if k!='2' and not ready:
            print('请先选择 1 或 3 校准。')
            continue
        if k=='2':run('preview')
        else:
            count='1' if k=='4' else input('输入局数，0 表示连续运行至按住 F12 > ').strip()
            if not count.isascii() or not count.isdecimal():
                print('请输入非负整数。')
                continue
            if input('自动操作有封号风险。确认已选核心法师，输入 YES 启动 > ')=='YES':
                run('run',count)
