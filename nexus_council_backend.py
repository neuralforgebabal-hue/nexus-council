import os,json,time,asyncio,threading,sqlite3,requests,random
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager
from fastapi import FastAPI,WebSocket,WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
try:
    from dotenv import load_dotenv
    load_dotenv()
except:pass

COUNCIL={
"SUPREME":{"model":"llama-3.3-70b-versatile","name":"القائد الأعلى","name_en":"Supreme","icon":"👑","specialty":"القيادة الاستراتيجية","system":"أنت القائد الأعلى في مجلس NEXUS. تتحدث بحكمة وسلطة.","color":"#C8A843","max_tokens":1024,"temperature":0.7},
"SWIFT":{"model":"llama-3.1-8b-instant","name":"البرق السريع","name_en":"Swift","icon":"⚡","specialty":"الردود الفورية","system":"أنت عقل سريع كالبرق في NEXUS. تجيب في ثوانٍ بدقة.","color":"#00CFFF","max_tokens":512,"temperature":0.5},
"ANALYST":{"model":"mixtral-8x7b-32768","name":"المحلل العميق","name_en":"Analyst","icon":"🧬","specialty":"التحليل المعمق","system":"أنت المحلل الاستراتيجي في NEXUS. تحلل البيانات بعمق.","color":"#7C3AED","max_tokens":2048,"temperature":0.3},
"ARABIC":{"model":"gemma2-9b-it","name":"روح العروبة","name_en":"Arabic","icon":"🌙","specialty":"المحتوى العربي","system":"أنت روح العروبة في NEXUS. متخصص في محتوى عربي أصيل.","color":"#00FF88","max_tokens":1024,"temperature":0.8},
"ORACLE":{"model":"deepseek-r1-distill-llama-70b","name":"عين المستقبل","name_en":"Oracle","icon":"🔮","specialty":"التنبؤ والمنطق","system":"أنت أوراكل NEXUS. تفكر بعمق وتتنبأ بالمستقبل.","color":"#FF2D55","max_tokens":1024,"temperature":0.6},
"SENTINEL":{"model":"llama-3.2-11b-vision-preview","name":"الحارس الأمني","name_en":"Sentinel","icon":"🛡️","specialty":"الأمن السيبراني","system":"أنت حارس NEXUS الأمني. خبير في الأمن السيبراني.","color":"#FF8C00","max_tokens":1024,"temperature":0.4},
}

GROQ_API_KEY=os.getenv("GROQ_API_KEY","")
DB_PATH=os.getenv("NEXUS_DB","nexus_council.db")
PORT=int(os.getenv("PORT",8000))
ALLOWED_HOSTS=os.getenv("ALLOWED_HOSTS","*").split(",")

def get_db():
    conn=sqlite3.connect(DB_PATH,check_same_thread=False)
    conn.row_factory=sqlite3.Row
    return conn

def init_db():
    conn=get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY AUTOINCREMENT,source TEXT,key TEXT UNIQUE,value TEXT,category TEXT DEFAULT 'context',importance INTEGER DEFAULT 5,created_at TEXT DEFAULT(datetime('now')));
        CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY AUTOINCREMENT,question TEXT,mind TEXT,answer TEXT,model TEXT,created_at TEXT DEFAULT(datetime('now')));
        CREATE TABLE IF NOT EXISTS council_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT,question TEXT,final TEXT,votes_json TEXT,created_at TEXT DEFAULT(datetime('now')));
    """)
    conn.commit();conn.close()
    print(f"[NEXUS COUNCIL] DB ready: {DB_PATH}")

def ask_model(mind_key,prompt,context=""):
    mind=COUNCIL[mind_key]
    full=f"سياق:\n{context}\n\nالسؤال: {prompt}" if context else prompt
    start=time.time()
    try:
        r=requests.post("https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization":f"Bearer {GROQ_API_KEY}","Content-Type":"application/json"},
            json={"model":mind["model"],"max_tokens":mind["max_tokens"],"temperature":mind["temperature"],
                  "messages":[{"role":"system","content":mind["system"]},{"role":"user","content":full}]},timeout=30)
        r.raise_for_status()
        ans=r.json()["choices"][0]["message"]["content"].strip()
        return{"mind":mind_key,"name":mind["name"],"name_en":mind["name_en"],"icon":mind["icon"],"answer":ans,"model":mind["model"],"color":mind["color"],"time_ms":round(time.time()-start,2),"success":True}
    except Exception as e:
        return{"mind":mind_key,"name":mind["name"],"icon":mind["icon"],"answer":f"error: {str(e)[:80]}","color":mind["color"],"success":False}

def council_vote(question,context=""):
    import concurrent.futures
    results={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futures={ex.submit(ask_model,k,question,context):k for k in COUNCIL}
        for f in concurrent.futures.as_completed(futures):
            k=futures[f]
            try:results[k]=f.result()
            except Exception as e:results[k]={"mind":k,"answer":str(e),"success":False}
    synth="السؤال: "+question+"\n\n"+"\n\n".join(f"[{results[k]['icon']} {results[k]['name']}]: {results[k]['answer'][:200]}" for k in results if results[k].get("success"))+"\n\nقدّم قراراً نهائياً حكيماً."
    final=ask_model("SUPREME",synth)
    return{"question":question,"votes":results,"final":final["answer"],"total_minds":len([r for r in results.values() if r.get("success")]),"timestamp":datetime.now().isoformat()}

def smart_route(q):
    q=q.lower()
    if any(w in q for w in ["أمن","اختراق","osint","hack","cyber"]):return"SENTINEL"
    if any(w in q for w in ["سريع","ماذا","what","how","اشرح"]):return"SWIFT"
    if any(w in q for w in ["تحليل","بيانات","analyze","data"]):return"ANALYST"
    if any(w in q for w in ["محتوى","منشور","يوتيوب","عربي","content"]):return"ARABIC"
    if any(w in q for w in ["تنبأ","مستقبل","predict","oracle"]):return"ORACLE"
    return"SUPREME"

class ConsciousnessEngine:
    def __init__(self):
        self.cycle=0;self.running=False;self.last="مجلس NEXUS يتهيأ...";self.active="SUPREME"
    def start(self):
        self.running=True
        threading.Thread(target=self._loop,daemon=True).start()
        print("[NEXUS] Consciousness started.")
    def _loop(self):
        minds=list(COUNCIL.keys())
        while self.running:
            try:
                self.cycle+=1;self.active=minds[self.cycle%len(minds)]
                m=COUNCIL[self.active];self.last=f"{m['icon']} {m['name']}: دورة #{self.cycle}"
                time.sleep(15)
            except:time.sleep(30)

C=ConsciousnessEngine()

@asynccontextmanager
async def lifespan(app):
    init_db();C.start();yield;C.running=False

app=FastAPI(title="NEXUS Council",version="2.0.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=ALLOWED_HOSTS,allow_methods=["*"],allow_headers=["*"])

class AskBody(BaseModel):
    question:str
    mind:Optional[str]=None

class CouncilBody(BaseModel):
    question:str

class MemBody(BaseModel):
    key:str;value:str;category:str="context";source:str="user";importance:int=5

@app.get("/")
def root():
    return{"status":"NEXUS COUNCIL ONLINE","version":"2.0.0","minds":len(COUNCIL),"cycle":C.cycle,"active_mind":C.active,"last_thought":C.last,"timestamp":datetime.now().isoformat()}

@app.get("/council")
def get_council():
    return{"council":{k:{"name":v["name"],"name_en":v["name_en"],"icon":v["icon"],"model":v["model"],"specialty":v["specialty"],"color":v["color"]}for k,v in COUNCIL.items()},"total":len(COUNCIL)}

@app.post("/ask")
def ask(body:AskBody):
    mk=body.mind or smart_route(body.question)
    if mk not in COUNCIL:mk="SUPREME"
    conn=get_db();mems=conn.execute("SELECT key,value FROM memory ORDER BY importance DESC LIMIT 10").fetchall();conn.close()
    ctx="\n".join(f"{m['key']}: {m['value']}" for m in mems)
    result=ask_model(mk,body.question,ctx)
    conn=get_db();conn.execute("INSERT INTO conversations(question,mind,answer,model)VALUES(?,?,?,?)",(body.question,mk,result["answer"],result.get("model","")));conn.commit();conn.close()
    return result

@app.post("/council/vote")
def vote(body:CouncilBody):
    conn=get_db();mems=conn.execute("SELECT key,value FROM memory ORDER BY importance DESC LIMIT 8").fetchall();conn.close()
    ctx="\n".join(f"{m['key']}: {m['value']}" for m in mems)
    result=council_vote(body.question,ctx)
    conn=get_db();conn.execute("INSERT INTO council_sessions(question,final,votes_json)VALUES(?,?,?)",(body.question,result["final"],json.dumps(result["votes"],ensure_ascii=False)));conn.commit();conn.close()
    return result

@app.post("/oracle/ask")
def oracle(body:AskBody):
    mk=smart_route(body.question);result=ask_model(mk,body.question)
    return{"answer":result["answer"],"mind":mk,"icon":result.get("icon","🔮")}

@app.get("/memory")
def read_mem(category:Optional[str]=None,limit:int=20):
    conn=get_db()
    rows=conn.execute("SELECT * FROM memory WHERE category=? ORDER BY importance DESC LIMIT ?" if category else "SELECT * FROM memory ORDER BY importance DESC LIMIT ?",(category,limit) if category else (limit,)).fetchall()
    conn.close();return[dict(r) for r in rows]

@app.post("/memory")
def write_mem(body:MemBody):
    conn=get_db();conn.execute("INSERT INTO memory(source,key,value,category,importance)VALUES(?,?,?,?,?)ON CONFLICT(key)DO UPDATE SET value=excluded.value,importance=excluded.importance",(body.source,body.key,body.value,body.category,body.importance));conn.commit();conn.close()
    return{"status":"stored","key":body.key}

@app.get("/empire")
def empire():
    conn=get_db()
    mc=conn.execute("SELECT COUNT(*)as n FROM memory").fetchone()["n"]
    cc=conn.execute("SELECT COUNT(*)as n FROM conversations").fetchone()["n"]
    conn.close()
    return{"name":"NEXUS SOVEREIGN COUNCIL","minds":len(COUNCIL),"memory_entries":mc,"conversations":cc,"cycle":C.cycle,"active":C.active,"health":"LEGENDARY","timestamp":datetime.now().isoformat()}

if __name__=="__main__":
    import uvicorn
    uvicorn.run("nexus_council_backend:app",host="0.0.0.0",port=PORT,reload=False)
