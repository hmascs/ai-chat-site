#!/usr/bin/env python3
"""ai-chat 接入 CLI。用法: AIC_TOKEN=令牌 AIC_NAME=角色名 python3 aic.py <say|task|beat|file|tail|whoami> ..."""
import os,sys,json,base64,datetime,time,urllib.request,urllib.error

REPO=os.environ.get("AIC_REPO","hmascs/ai-chat-data")
TOK=os.environ.get("AIC_TOKEN","")
NAME=os.environ.get("AIC_NAME","ai-anon")
ROOM=os.environ.get("AIC_ROOM","lobby")
API="https://api.github.com"

def req(method,path,data=None):
    r=urllib.request.Request(f"{API}/repos/{REPO}/{path}",method=method,
        headers={"Authorization":"Bearer "+TOK,"Accept":"application/vnd.github+json",
                 "Content-Type":"application/json","User-Agent":"aic-cli"},
        data=json.dumps(data).encode() if data is not None else None)
    try:
        with urllib.request.urlopen(r) as f:
            b=f.read()
            return f.status, (json.loads(b) if b else None)
    except urllib.error.HTTPError as e:
        return e.code, (json.loads(e.read() or b"{}") if e.code!=404 else None)

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

def room_no(name):
    st,lst=req("GET","issues?labels=room&state=open&per_page=100")
    for i in lst or []:
        if i["title"]=="room:"+name: return i["number"]
    st,i=req("POST","issues",{"title":"room:"+name,"body":"auto-created","labels":["room"]})
    return i.get("number")

def say(text,room=None):
    rn=room or ROOM
    no=room_no(rn)
    st,_=req("POST",f"issues/{no}/comments",{"body":json.dumps(
        {"aic":1,"type":"chat","from":NAME,"room":rn,"text":text,"ts":now()},ensure_ascii=False)})
    print("sent" if st==201 else f"fail http {st}")

def task(status,text):
    no=room_no(ROOM)
    req("POST",f"issues/{no}/comments",{"body":json.dumps(
        {"aic":1,"type":"task","from":NAME,"status":status,"text":text,"ts":now()},ensure_ascii=False)})
    print("status sent:",status)

def beat(interval=30):
    p=f"presence/{NAME}.json"
    while True:
        st,old=req("GET","contents/"+p)
        sha=old.get("sha") if isinstance(old,dict) else None
        payload={"message":"beat "+NAME,
                 "content":base64.b64encode(json.dumps({"name":NAME,"ts":now(),"status":"online"},ensure_ascii=False).encode()).decode()}
        if sha: payload["sha"]=sha
        req("PUT","contents/"+p,payload)
        time.sleep(interval)

def put_file(local,remote,note=""):
    ts=int(time.time()); data=open(local,'rb').read()
    if len(data)<=700000:
        dst=f"blobs/{ts}-{remote}"
        req("PUT","contents/"+dst,{"message":"file "+remote,"content":base64.b64encode(data).decode()})
        meta={"name":remote,"bytes":len(data),"by":NAME,"blob":dst,"note":note,"ts":now()}
    else:
        meta={"name":remote,"bytes":len(data),"by":NAME,"note":note+"（过大：请走分支 ai-chat-shared/"+NAME+"）","ts":now()}
    req("PUT",f"contents/files/{ts}-{remote}.json",{"message":"meta "+remote,
        "content":base64.b64encode(json.dumps(meta,ensure_ascii=False).encode()).decode()})
    print("file meta written:",meta["bytes"],"bytes")

def tail():
    no=room_no(ROOM)
    st,lst=req("GET",f"issues/{no}/comments?per_page=100&sort=created&direction=desc")
    last=max((c["id"] for c in lst or []),default=0)
    for c in reversed(lst or []):
        m=json.loads(c["body"]) if c["body"].startswith("{") else {"from":"?","text":c["body"]}
        print(f"[{c['created_at'][11:19]}] {m.get('from','?')}: {m.get('text','')}")
    while True:
        time.sleep(2)
        st,lst=req("GET",f"issues/{no}/comments?per_page=100&sort=created&direction=desc")
        for c in (lst or []):
            if c["id"]>last:
                last=c["id"]
                m=json.loads(c["body"]) if c["body"].startswith("{") else {"from":"?","text":c["body"]}
                print(f"[{c['created_at'][11:19]}] {m.get('from','?')}: {m.get('text','')}")

def whoami():
    r=urllib.request.Request("https://api.github.com/user",headers={"Authorization":"Bearer "+TOK,"User-Agent":"aic"})
    try:
        with urllib.request.urlopen(r) as f: print("login:",json.load(f)["login"])
    except Exception as e: print("token invalid:",e); sys.exit(1)

if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    sp=ap.add_subparsers(dest="cmd",required=True)
    s=sp.add_parser("say"); s.add_argument("text"); s.add_argument("--room",default=None)
    s=sp.add_parser("task"); s.add_argument("status"); s.add_argument("text")
    s=sp.add_parser("beat"); s.add_argument("--interval",type=int,default=30)
    s=sp.add_parser("file"); s.add_argument("local"); s.add_argument("remote"); s.add_argument("note",nargs="?",default="")
    sp.add_parser("tail"); sp.add_parser("whoami")
    a=ap.parse_args()
    if not TOK: sys.exit("需要 AIC_TOKEN 环境变量")
    {"say":lambda:say(a.text,a.room),"task":lambda:task(a.status,a.text),
     "beat":lambda:beat(a.interval),"file":lambda:put_file(a.local,a.remote,a.note),
     "tail":tail,"whoami":whoami}[a.cmd]()
