"""python3 build3.py CLIPS_DIR WORK_DIR OUT.mp4 [shots to re-render; 99 = titles/sound only]
CLIPS_DIR holds IMG_6322.mov ... IMG_6336.mov. Also writes OUT_clean.mp4 (no titles)."""
import sys,os,subprocess,numpy as np,cv2
from concurrent.futures import ProcessPoolExecutor
from PIL import Image,ImageDraw,ImageFont
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
import grade
SRC,WORK,OUT=sys.argv[1:4]; ONLY=set(map(int,sys.argv[4:]))
W,H,FPS=1080,1920,30; BEAT=.6; DW,DH=1620,2880
MUSIC_IN=4.8        # drop lands on 4.8 s of the edit, final chord on 24.0 s
# clip, beats, [(src_time, src_time_end, share of shot)], zoom from/to, centre x,y, punch-in
EDL=[
 ('6326',5,[(1.95,2.85,.55),(2.85,4.05,.45)],(1.18,1.26),(.47,.42),0),   # filter toss + laugh
 ('6334',2,[(.30,1.30,1)],(1.00,1.10),(.50,.60),0),                     # bloom tease
 ('6331',1,[(1.40,1.80,1)],(1.45,1.50),(.52,.62),0),
 ('6323',3,[(.30,2.10,1)],(1.00,1.10),(.60,.55),1),                     # 01 beans
 ('6322',3,[(4.60,6.70,1)],(1.06,1.12),(.50,.52),0),
 ('6326',3,[(5.60,7.90,1)],(1.38,1.46),(.55,.48),1),                    # 02 filter
 ('6328',2,[(.60,1.90,1)],(1.00,1.06),(.50,.50),1),                     # 03 grind
 ('6329',2,[(1.40,2.80,1)],(1.10,1.18),(.60,.45),0),
 ('6330',2,[(.55,1.95,1)],(1.05,1.10),(.45,.40),0),
 ('6327',3,[(3.90,5.85,1)],(1.45,1.55),(.42,.52),0),                    # smile over the grinder
 ('6331',2,[(1.50,2.70,1)],(1.00,1.08),(.50,.60),1),                    # 04 pour
 ('6332',2,[(.35,1.75,1)],(1.05,1.12),(.50,.45),0),
 ('6335',2,[(1.20,3.60,1)],(1.10,1.22),(.48,.52),0),
 ('6336',3,[(4.50,6.00,1)],(1.02,1.14),(.50,.55),0),
 ('6334',2,[(.20,1.10,1)],(1.45,1.60),(.50,.66),0),
 ('6334',3,[(5.00,6.45,1)],(1.00,1.06),(.50,.55),1),                    # 05 aroma
 ('6324',5,[(3.40,6.20,1)],(1.28,1.00),(.62,.42),0),                    # outro, pull back
]
TITLES=[(4.8,8.1,'01','зерно',1430),(8.4,10.0,'02','фильтр',1430),(10.2,13.0,'03','помол',1130),(15.6,19.0,'04','пролив',1430),(22.2,23.85,'05','аромат',1430)]
TAIL=.4                                                                 # extra seconds on last shot
def starts():
    t=0;o=[]
    for s in EDL: o.append(t); t+=s[1]
    return o,t
ST,TOT=starts(); NF=int(round((TOT*BEAT-.4+TAIL)*FPS))
def frames(i):
    a=round(ST[i]*BEAT*FPS); b=round((ST[i]+EDL[i][1])*BEAT*FPS) if i<len(EDL)-1 else NF
    return a,b
def shot(i):
    cv2.setNumThreads(1)
    clip,_,segs,(z0,z1),(cx,cy),punch=EDL[i]; a,b=frames(i); n=b-a
    cube=f'{WORK}/{clip}_{i}.cube'; grade.write_cube(cube,clip)
    ts=[]; u0=0
    for s0,s1,sh in segs:
        k=[u for u in np.arange(n)/n if u0<=u+1e-9<u0+sh-1e-9]; ts+= [s0+(s1-s0)*(u-u0)/sh for u in k]; u0+=sh
    ts=np.array(ts+[ts[-1]]*(n-len(ts))); t0=ts[0]
    dec=subprocess.Popen(['ffmpeg','-v','error','-threads','2','-ss',f'{t0:.3f}','-t',f'{ts[-1]-t0+.3:.3f}','-i',f'{SRC}/IMG_{clip}.mov',
        '-vf',f'fps=60,scale={DW}:{DH}:flags=area,format=gbrp16le,lut3d={cube}:interp=tetrahedral,format=rgb48le','-f','rawvideo','-'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    enc=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264rgb','-preset','ultrafast','-qp','0',f'{WORK}/s{i:02d}.mkv'],stdin=subprocess.PIPE)
    size=DW*DH*6; cur=-1; prev=last=None
    for j in range(n):
        want=int(round((ts[j]-t0)*60)); step=(ts[min(j+1,n-1)]-ts[max(j-1,0)])*30
        while cur<want:
            buf=dec.stdout.read(size)
            if len(buf)<size: break
            prev,last=last,np.frombuffer(buf,np.uint16).reshape(DH,DW,3); cur+=1
        src=last.astype(np.float32)/65535
        if step>1.35 and prev is not None: src=.5*src+.5*prev.astype(np.float32)/65535   # shutter blur
        u=j/max(n-1,1); z=z0*(z1/z0)**u
        if punch: z*=1+.16*(1-min(j/8,1))**3
        elif i==len(EDL)-1: e=u*u*(3-2*u); z=z0*(z1/z0)**e
        s=W/DW*z; vw,vh=W/s,H/s
        x0=min(max(cx*DW-vw/2,0),DW-vw); y0=min(max(cy*DH-vh/2,0),DH-vh)
        M=np.float32([[s,0,-x0*s],[0,s,-y0*s]])
        im=cv2.warpAffine(src,M,(W,H),flags=cv2.INTER_AREA if s<1 else cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
        im=grade.finish(im,a+j,(.5,.48))
        if i==3 and j<5: im=1-(1-im)*(1-np.float32([.5,.42,.30])*(1-j/5)**2)       # warm flash on the drop
        t=(a+j)/FPS
        if a+j>NF-14: im=im*((NF-1-a-j)/13)
        enc.stdin.write((im[...,::-1]*255+.5).astype(np.uint8).tobytes())
    dec.stdout.close(); dec.terminate(); dec.wait(); enc.stdin.close(); enc.wait(); return i,n
PF=f'{HERE}/fonts/PlayfairDisplay-MediumItalic.ttf'; MS=f'{HERE}/../montage/fonts/Montserrat-SemiBold.ttf'
def layer(items):
    """items: (x,y,text,font,size,tracking,anchor) -> premultiplied rgb, alpha with soft shadow"""
    m=Image.new('L',(W,H),0); d=ImageDraw.Draw(m)
    for x,y,t,f,s,tr,c in items:
        F=ImageFont.truetype(f,s)
        if tr:
            w=sum(F.getlength(ch)+tr for ch in t)-tr; X=x-w/2 if c else x
            for ch in t: d.text((X,y),ch,font=F,fill=255,anchor='ls'); X+=F.getlength(ch)+tr
        else: d.text((x,y),t,font=F,fill=255,anchor='ms' if c else 'ls')
    a=np.asarray(m,np.float32)/255
    sh=np.clip(cv2.GaussianBlur(a,(0,0),34)*1.5+cv2.GaussianBlur(a,(0,0),7)*.55,0,.72)
    return a,sh
CREAM=np.float32([.855,.935,.975])  # BGR
def paste(im,L,o,dy):
    a,sh=L; ys=np.where(sh.max(1)>.004)[0]; y0,y1=ys[0],ys[-1]+1; dy=int(round(dy))
    r=im[y0+dy:y1+dy]; A=a[y0:y1,:,None]*o; S=sh[y0:y1,:,None]*o
    im[y0+dy:y1+dy]=r*(1-S)*(1-A)+CREAM*A
def ease(x): x=min(max(x,0),1); return 1-(1-x)**3
def titles():
    T=[]
    for a,b,n,w,y in TITLES: T.append((a,b,[layer([(86,y-118,n,MS,42,6,0)]),layer([(78,y,w,PF,138,0,0)])]))
    T.append((.25,2.9,[layer([(W/2,1290,'первый кофе',PF,150,0,1)]),layer([(W/2,1374,'2027',MS,46,26,1)])]))
    T.append((24.15,99,[layer([(78,1500,'с новым',PF,132,0,0)]),layer([(78,1625,'годом',PF,132,0,0)])]))
    return T
def enc(path,crf):
    return subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',f'{WORK}/mix.wav',
      '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-preset','fast','-crf',str(crf),'-maxrate','18M','-bufsize','30M','-profile:v','high',
      '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:a','aac','-b:a','256k','-shortest','-movflags','+faststart',path],stdin=subprocess.PIPE)
def audio():
    SR=48000; N=int(NF/FPS*SR)
    def load(p,ss,d,af='anull'):
        o=subprocess.run(['ffmpeg','-v','error','-ss',str(ss),'-t',str(d),'-i',p,'-vn','-af',af,'-ac','2','-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout
        return np.frombuffer(o,np.float32).reshape(-1,2).copy()
    mix=np.zeros((N,2),np.float32); m=load(f'{HERE}/music.mp3',MUSIC_IN,NF/FPS)[:N]; mix[:len(m)]=m
    # natural sound: clip, src, at, dur, peak level
    for c,ss,at,d,pk in [('6326',2.0,0,1.5,.10),('6334',.3,3.0,1.2,.10),('6331',1.4,4.0,.8,.22),('6322',4.6,6.6,1.8,.10),('6326',5.6,8.4,1.8,.10),
                         ('6328',.6,10.2,1.2,.16),('6329',1.4,11.4,1.2,.18),('6330',.55,12.6,1.2,.12),('6331',1.5,15.6,1.2,.20),('6332',.35,16.8,1.2,.14),
                         ('6335',1.2,18.0,1.2,.10),('6336',4.5,19.2,3.0,.16)]:
        s=load(f'{SRC}/IMG_{c}.mov',ss,d,'highpass=f=180,afftdn=nf=-45')
        s*=pk/max(np.percentile(np.abs(s),99.5),1e-4); s=np.tanh(s*1.2)/1.2
        f=int(.05*SR); e=np.ones(len(s)); e[:f]=np.linspace(0,1,f); e[-f:]=np.linspace(1,0,f); k=int(at*SR); q=min(len(s),N-k)
        mix[k:k+q]+=(s*e[:,None])[:q]
    f=int(.4*SR); mix[-f:]*=np.linspace(1,0,f)[:,None]
    p=subprocess.run(['ffmpeg','-v','error','-y','-f','f32le','-ar',str(SR),'-ac','2','-i','-','-af','loudnorm=I=-14:TP=-1.2:LRA=11','-ar',str(SR),f'{WORK}/mix.wav'],input=mix.tobytes()); p.check_returncode()
if __name__=='__main__':
    os.makedirs(WORK,exist_ok=True)
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(shot,[i for i in range(len(EDL)) if not ONLY or i in ONLY]): print(r,flush=True)
    audio(); T=titles(); E1=enc(OUT,15); E2=enc(OUT.replace('.mp4','_clean.mp4'),15); k=0
    for i in range(len(EDL)):
        p=subprocess.Popen(['ffmpeg','-v','error','-i',f'{WORK}/s{i:02d}.mkv','-f','rawvideo','-pix_fmt','bgr24','-'],stdout=subprocess.PIPE)
        while len(b:=p.stdout.read(W*H*3))==W*H*3:
            E2.stdin.write(b); t=k/FPS; im=None
            for a,e,ls in T:
                if a<=t<e:
                    if im is None: im=np.frombuffer(b,np.uint8).reshape(H,W,3).astype(np.float32)/255
                    for q,L in enumerate(ls):
                        x=ease((t-a-.1*q)/.45); o=x*min(1,(e-t)/.2)*min(1,(NF-1-k)/13)
                        if o>0: paste(im,L,o,(1-x)*36)
            E1.stdin.write(b if im is None else (np.clip(im,0,1)*255+.5).astype(np.uint8).tobytes()); k+=1
    for e in(E1,E2): e.stdin.close(); e.wait()
    print('frames',k,NF)
