"""Рот и веки для говорящих кадров: правится только вырезка лица и вклеивается с мягким краем"""
from scenes import *
import cv2
K="Keep everything identical, same drawing, same lines, same skin, same chin beard. Only change: "
V={"h":"the lips are slightly parted, small dark gap between the lips, as if saying a word.","o":"the mouth is open in a small round oval as if saying 'a', dark inside, a thin line of upper teeth, no lower teeth."}
VB="both eyes are closed, relaxed eyelids, blinking."
def edit(p,key,suf,box,q,seed=5,n=384):
    x,y,w=box;im=cv2.imread(f"s/{key}.png");c=cv2.resize(im[y:y+w,x:x+w],(n,n),interpolation=cv2.INTER_CUBIC);t=time.time()
    r=p.generate(K+q+N,ov.Tensor(c[None,...,::-1].copy()),num_inference_steps=4,width=n,height=n,rng_seed=seed).data[0][...,::-1]
    r=cv2.resize(r,(w,w),interpolation=cv2.INTER_AREA).astype("f4");m=np.zeros((w,w),"f4");b=w//8;m[b:-b,b:-b]=1;m=cv2.GaussianBlur(m,(0,0),w/28)[...,None]
    im[y:y+w,x:x+w]=(im[y:y+w,x:x+w]*(1-m)+r*m).astype("u1");cv2.imwrite(f"s/{key}{suf}.png",im);print(key+suf,round(time.time()-t),flush=True)
