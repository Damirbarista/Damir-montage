import cv2,sys,json,subprocess,numpy as np
cv2.setNumThreads(1)
i=int(sys.argv[1]);n=4;N=3756;a=N*i//n;b=N*(i+1)//n
W,H=432,768
p=subprocess.Popen(["ffmpeg","-v","error","-threads","1","-ss",f"{a/30:.4f}","-i","a1080.mkv","-frames:v",str(b-a),"-vf",f"scale={W}:{H}","-f","rawvideo","-pix_fmt","bgr24","-"],stdout=subprocess.PIPE)
d=cv2.FaceDetectorYN.create("models/yunet.onnx","",(W,H),0.45,0.3,50)
o={}
for f in range(a,b):
    q=p.stdout.read(W*H*3)
    if len(q)<W*H*3:break
    _,r=d.detect(np.frombuffer(q,np.uint8).reshape(H,W,3))
    o[f]=[] if r is None else [[round(float(v)*2.5,1) for v in x[:4]]+[round(float(x[14]),2)] for x in r]
json.dump(o,open(f"faces{i}.json","w"))
