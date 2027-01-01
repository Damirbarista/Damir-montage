"""Colour grade: per-clip balance + film look (3D LUT in OKLab) + spatial finishing."""
import numpy as np, cv2

# per-clip match: exposure (stops), white-balance gains (R,G,B, linear light)
CLIPS = {
 '6322': dict(ev=-.10, wb=(1.00,1.00,1.02)),
 '6323': dict(ev=-.05, wb=(1.00,1.00,1.03)),
 '6324': dict(ev=-.05, wb=(1.02,1.00,1.00)),
 '6326': dict(ev=-.05, wb=(1.00,1.00,1.03)),
 '6327': dict(ev=-.05, wb=(1.03,1.00,.98)),
 '6328': dict(ev=-.15, wb=(1.00,1.00,1.03)),
 '6329': dict(ev=-.05, wb=(1.00,1.00,1.02)),
 '6330': dict(ev=-.20, wb=(.98,1.01,1.04)),
 '6331': dict(ev=-.05, wb=(1.00,1.00,1.02)),
 '6332': dict(ev=-.10, wb=(1.00,1.00,1.02)),
 '6333': dict(ev=-.15, wb=(.99,1.00,1.04)),
 '6334': dict(ev=-.10, wb=(1.00,1.00,1.02)),
 '6335': dict(ev=.35,  wb=(1.02,1.00,1.00)),
 '6336': dict(ev=-.15, wb=(.99,1.00,1.03)),
}
M1=np.array([[.4122214708,.5363325363,.0514459929],[.2119034982,.6806995451,.1073969566],[.0883024619,.2817188376,.6299787005]])
M2=np.array([[.2104542553,.7936177850,-.0040720468],[1.9779984951,-2.4285922050,.4505937099],[.0259040371,.7827717662,-.8086757660]])
I1,I2=np.linalg.inv(M1),np.linalg.inv(M2)
def bump(h,c,w):
    d=(h-c+180)%360-180
    return np.exp(-.5*(d/w)**2)
def ss(x,a,b):
    t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)

def look(rgb, ev, wb):
    """rgb: (...,3) display-referred 0..1 -> graded 0..1"""
    lin=np.power(rgb,2.3)*np.array(wb)*2**ev
    lab=np.cbrt(lin@M1.T)@M2.T
    L,a,b=lab[...,0],lab[...,1],lab[...,2]
    # film S-curve on lightness: dense low-mids, soft shoulder, slightly lifted toe
    p=.60; L=np.clip(L,0,1.15)
    c=np.where(L<p, p*(np.maximum(L,0)/p)**1.36, p+(1-p)*(1-np.exp(-1.32*(L-p)/(1-p)))/(1-np.exp(-1.32))*.975)
    L2=.045+c*.945
    C=np.hypot(a,b); H=np.degrees(np.arctan2(b,a))%360
    chroma=ss(C,.01,.05)
    # hue shaping (OKLab hue: skin~40-60, yellow phone~80, wall~90, olive~95-105, cyan~220)
    dh = (+9*bump(H,25,14)*ss(.16-C,0,.05)      # pink skin -> golden skin
          -3*bump(H,100,14)*ss(.11-C,0,.04)     # greenish wall/olive -> warm
          +0*H)
    sat=1.10+.10*bump(H,45,16)+.14*bump(H,76,12)*ss(C,.10,.15)-.22*bump(H,95,16)*ss(.10-C,0,.04)-.38*bump(H,235,35)-.15*bump(H,340,25)
    sat*=1-.35*ss(L,.86,1.0)                    # clean highlights
    sat*=.70+.30*ss(L,.12,.38)                  # quiet shadows
    H2=np.radians(H+dh*chroma); C2=C*sat
    C2=np.where(C2>.16,.16+(C2-.16)*.6,C2)
    a2,b2=C2*np.cos(H2),C2*np.sin(H2)
    # split tone: teal-ish shadows, amber highlights
    sh=1-ss(L2,.12,.52); hi=ss(L2,.50,.88)*(1-.6*ss(L2,.9,1))
    a2+= -.0100*sh+.0020*hi; b2+= -.0095*sh+.0120*hi
    o=np.stack([L2,a2,b2],-1)@I2.T
    return np.clip(np.power(np.clip((o**3)@I1.T,0,1),1/2.3),0,1)

def write_cube(path,clip,n=49):
    g=np.linspace(0,1,n); b,gg,r=np.meshgrid(g,g,g,indexing='ij')
    o=look(np.stack([r,gg,b],-1),**CLIPS[clip]).reshape(-1,3)
    with open(path,'w') as f:
        f.write(f'LUT_3D_SIZE {n}\n'); np.savetxt(f,o,fmt='%.6f')

_grid={}
def finish(x, seed, focus=(.5,.5), power=1.0):
    """x float32 RGB 0..1. Local contrast, power window, halation, grain."""
    h,w=x.shape[:2]
    sm=cv2.resize(x,(w//8,h//8),interpolation=cv2.INTER_AREA)
    y=sm@np.array([.25,.65,.10],np.float32)
    base=cv2.GaussianBlur(y,(0,0),9)
    loc=cv2.resize(base,(w,h))[...,None]
    lum=(x@np.array([.25,.65,.10],np.float32))[...,None]
    x=x+(lum-loc)*.10*(1-np.abs(2*lum-1))                 # clarity
    key=(focus,power,h,w)
    if key not in _grid:
        yy,xx=np.mgrid[0:h,0:w].astype(np.float32)
        d=np.sqrt(((xx/w-focus[0])/.62)**2+((yy/h-focus[1])/.58)**2)
        t=np.clip((d-.45)/1.0,0,1); t=t*t*(3-2*t)
        top=np.clip((.30-yy/h)/.30,0,1)                    # hold down the bright ceiling
        _grid[key]=(1-.42*power*t)*(1-.16*power*top)
    x=x*_grid[key][...,None]
    hl=np.clip(sm-.72,0,1)/.28
    g1=cv2.GaussianBlur(hl,(0,0),4); g2=cv2.GaussianBlur(hl,(0,0),16)
    gl=cv2.resize(g1*np.array([.075,.030,.012],np.float32)+g2*np.array([.060,.040,.022],np.float32),(w,h))
    x=1-(1-x)*(1-gl)                                       # halation / bloom
    bl=cv2.GaussianBlur(x,(0,0),1.3); x=x+(x-bl)*.28
    rng=np.random.default_rng(seed)
    n=cv2.GaussianBlur(rng.standard_normal((h,w),np.float32),(0,0),.75)*.019
    l=x.mean(-1); x=x+(n*(1-np.abs(2*np.clip(l,0,1)-1)*.55))[...,None]
    return np.clip(x,0,1)
