"""Слова озвучки -> edl.json: python3 words.py asr.txt"""
import re,json,difflib,sys,os
W=[[m[1],float(m[2]),float(m[3])] for m in re.finditer(r"(\S+)<([\d.]+)-([\d.]+)>",open(sys.argv[1]).read())]
P=os.path.join(os.path.dirname(os.path.abspath(__file__)),"edl.json");E=json.load(open(P));txt=[w[0] for w in E["words"]]
n=lambda s:re.sub(r"[^а-я]","",s.lower().replace("ё","е"))
tm=[None]*len(txt)
for tag,i,j,k,l in difflib.SequenceMatcher(None,[n(t) for t in txt],[n(w[0]) for w in W],autojunk=False).get_opcodes():
    if tag!="equal":print(tag,txt[i:j],W[k:l])
    for x in range(j-i):tm[i+x]=W[min(k+x,l-1)][1]
E["words"]=[[t,round(max(0,x-.06),2)] for t,x in zip(txt,tm)]
assert all(a[1]<b[1] for a,b in zip(E["words"],E["words"][1:]))
json.dump(E,open(P,"w"),ensure_ascii=False,indent=None);print(" ".join(f"{t}@{x}" for t,x in E["words"]))
