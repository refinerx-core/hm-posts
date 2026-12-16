# Renders queue.txt rows: slot | kind | tone | text (slides split by " // ") | caption
# usage: FONT=/path/archivo-latin-600-normal.woff2 python3 tools/make.py queue.txt posts
import base64,os,sys,subprocess,numpy as np,cv2
from playwright.sync_api import sync_playwright
T={'white':('#FFF','#0E0E0E'),'black':('#0E0E0E','#FFF'),'stone':('#CDC8C0','#0E0E0E'),'taupe':('#7D756B','#FFF')}
f=base64.b64encode(open(os.environ['FONT'],'rb').read()).decode()
Q=[l.rstrip('\n').split(' | ') for l in open(sys.argv[1]) if l.strip()]; out=sys.argv[2]; os.makedirs(out,exist_ok=True)
CH=[[(110,165,220,277.18,329.63),(98,146.83,196,246.94,293.66)],[(130.81,196,261.63,329.63,392),(110,164.81,220,261.63,329.63)],[(87.31,130.81,174.61,220,261.63),(98,146.83,196,246.94,392)]]
def pad(sec,i,path):
    sr=44100;n=int(sec*sr);t=np.arange(n)/sr;a=np.zeros(n);h=sec/2
    for k,ch in enumerate(CH[i%3]):
        env=np.clip((t-k*h+.4)/1.2,0,1)*np.clip(((k+1)*h+.6-t)/1.2,0,1)
        for j,fr in enumerate(ch):
            a+=env*(np.sin(2*np.pi*fr*t)+.35*np.sin(2*np.pi*fr*1.003*t)+.12*np.sin(4*np.pi*fr*t))/(1+j*.5)
    a*=np.clip(t/.25,0,1)*np.clip((sec-t)/.9,0,1); a=a/np.abs(a).max()*.28
    (np.repeat((a*32767).astype('<i2')[:,None],2,1)).tofile(path)
def html(t,x,w,h,fs,p):
    bg,fg=T[t]
    return f"<style>@font-face{{font-family:AR;src:url(data:font/woff2;base64,{f})}}body{{margin:0;height:{h}px;background:{bg};color:{fg};display:flex;align-items:center;padding:0 {p}px;box-sizing:border-box;font:600 {fs}px/1.14 AR;letter-spacing:-.035em;text-wrap:pretty}}</style><div>{x}</div>"
def shot(pg):
    return cv2.imdecode(np.frombuffer(pg.screenshot(),np.uint8),1)
with sync_playwright() as p:
    b=p.chromium.launch()
    for i,(slot,kind,tone,text,cap) in enumerate(Q):
        if kind!='reel':
            pg=b.new_page(viewport={'width':1080,'height':1350}); S=text.split(' // ')
            for k,x in enumerate(S,1):
                pg.set_content(html(tone,x,1080,1350,82,100)); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(120)
                cv2.imwrite(f"{out}/{slot}{'-%d'%k if len(S)>1 else ''}.jpg",shot(pg),[1,95])
            pg.close(); continue
        pg=b.new_page(viewport={'width':1080,'height':1920}); parts=text.split('<br>')
        x='<br>'.join(' '.join(f'<span>{w}</span>' for w in s.split()) for s in parts)
        pg.set_content(html(tone,x,1080,1920,86,120)); pg.evaluate('document.fonts.ready'); pg.wait_for_timeout(150)
        n=pg.evaluate("()=>{const s=[...document.querySelectorAll('span')],t=[...new Set(s.map(e=>e.offsetTop))];s.forEach(e=>e.dataset.l=t.indexOf(e.offsetTop));return t.length}")
        st=[]
        for k in range(n):
            pg.evaluate("k=>document.querySelectorAll('span').forEach(e=>e.style.opacity=+e.dataset.l<=k?1:0)",k); st.append(shot(pg))
        pg.close(); step=.75; sec=(n-1)*step+4.5; N=int(sec*30); raw='/tmp/a.raw'; pad(sec,i,raw)
        ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s','1080x1920','-r','30','-i','-','-f','s16le','-ar','44100','-ac','2','-i',raw,'-vf','scale=out_color_matrix=bt709:out_range=tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart','-shortest',f'{out}/{slot}.mp4'],stdin=subprocess.PIPE)
        for q in range(N):
            t=q/30; k=min(int(t/step),n-1); u=min((t-k*step)/.35,1)
            fr=st[k] if k==0 or u>=1 else cv2.addWeighted(st[k],u,st[k-1],1-u,0)
            ff.stdin.write(fr.tobytes())
        ff.stdin.close(); assert ff.wait()==0
    b.close()
