import openvino_genai as g,openvino as ov,numpy as np,time,sys,json
from PIL import Image
STY=("Hand-drawn 2D animated feature film still, crisp dark ink outlines, flat cel shading with soft painterly texture, expressive cartoon face with large brown eyes, warm colors. ")
def load(): 
    t=time.time();p=g.Image2ImagePipeline("flux","CPU");print("load",round(time.time()-t),flush=True);return p
def ref(p,box=None,size=(576,1024)):
    im=Image.open(p).convert("RGB")
    if box:im=im.crop(box)
    return ov.Tensor(np.array(im.resize(size,Image.LANCZOS))[None])
def run(p,prompt,r,out,w=576,h=1024,seed=1,steps=4):
    t=time.time();x=p.generate(prompt,r,num_inference_steps=steps,width=w,height=h,rng_seed=seed) 
    Image.fromarray(x.data[0]).save(out);print(out,round(time.time()-t),flush=True)
if __name__=="__main__":
    p=load();r=ref("in_14.8.png")
    run(p,"Redraw this man as a cartoon character. "+STY+"Keep his identity: short dark hair, thick eyebrows, small mole on the cheek, short chin beard, cream t-shirt. He talks to the viewer, mouth slightly open, in a cozy coffee shop with warm lamps and an espresso machine behind him. No text.",r,"t/a.png")
    run(p,"The same man as a cartoon character, medium shot. "+STY+"Short dark hair, thick eyebrows, small mole on the cheek, short chin beard, black barista apron over a cream t-shirt. He pours latte art from a steel pitcher into a cup on a championship stage, spotlights and a blurred audience behind him. No text.",r,"t/b.png")
