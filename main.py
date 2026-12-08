#!/usr/bin/env python3
"""Telegram Gift Scanner: one-file, read-only MVP. Python 3.10+."""
import json, os, sqlite3, threading, time, urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "gift_scanner.sqlite3"
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8080"))
PORTALS_KEY = os.getenv("PORTALS_API_KEY", "").strip()
BASE = "https://portal-market.com/partners"
PAGE_SIZE = 100
MAX_PAGES = int(os.getenv("MAX_PAGES_PER_SYNC", "10"))
LOCK = threading.Lock()

PAGE = r"""
<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gift Scanner</title>
<style>
:root{color-scheme:dark;--bg:#0b1020;--p:#151e33;--p2:#202d4b;--t:#edf2ff;--m:#9eaccb;--a:#897cff;--l:#2c3b5d;--g:#55d5a0}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 8% 0%,#24264c,#0b1020 48%);color:var(--t);font:15px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1150px;margin:auto;padding:25px 16px 55px}.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
h1{font-size:clamp(28px,5vw,42px);margin:0}.muted{color:var(--m);line-height:1.55}.badge,.tag{border:1px solid var(--l);border-radius:999px;padding:7px 11px;color:var(--g);font-size:12px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:20px 0}.card,.panel{background:linear-gradient(145deg,var(--p),#10182b);border:1px solid var(--l);border-radius:17px;padding:17px}.card b{display:block;font-size:27px;margin-top:5px}
.label{font-size:12px;color:var(--m)}.panel{margin-top:14px}.actions{display:flex;gap:9px;flex-wrap:wrap;margin:15px 0}
button{border:0;border-radius:11px;padding:12px 16px;background:var(--a);color:white;font-weight:700}button.alt{background:var(--p2);border:1px solid var(--l)}button:disabled{opacity:.5}
input{background:#0d1528;color:var(--t);border:1px solid var(--l);border-radius:10px;padding:11px;min-width:0}
.filters{display:grid;grid-template-columns:2fr 1fr 1fr;gap:9px;margin:14px 0}.status{white-space:pre-wrap;color:var(--g);font-size:13px}
.tablebox{overflow:auto}table{border-collapse:collapse;width:100%;min-width:690px}td,th{text-align:left;padding:12px 9px;border-bottom:1px solid var(--l);vertical-align:top}th{color:var(--m);font-size:11px}
.small{font-size:12px;color:var(--m);line-height:1.6}.tag{display:inline-block;background:var(--p2);color:var(--t);margin:2px;padding:4px 7px}
a{color:#c1baff;text-decoration:none}.empty{text-align:center;color:var(--m);padding:28px}
@media(max-width:700px){.cards{grid-template-columns:repeat(2,1fr)}.filters{grid-template-columns:1fr}}
</style></head><body><main>
<div class="top"><div><h1>ð Gift Scanner</h1><p class="muted">ÐÐ²ÑÐ¾Ð¼Ð°ÑÐ¸ÑÐµÑÐºÐ¸Ð¹ Ð¿Ð¾Ð¸ÑÐº Ð¾Ð´Ð¸Ð½Ð°ÐºÐ¾Ð²ÑÑ Model + Backdrop + Symbol</p></div><span class="badge" id="health">ÐÑÐ¾Ð²ÐµÑÐºÐ°â¦</span></div>
<div class="cards">
<div class="card"><span class="label">ÐÐ±ÑÑÐ²Ð»ÐµÐ½Ð¸Ð¹ Ð² Ð±Ð°Ð·Ðµ</span><b id="total">0</b></div>
<div class="card"><span class="label">ÐÑÑÐ¿Ð¿ ÑÐ¾Ð²Ð¿Ð°Ð´ÐµÐ½Ð¸Ð¹</span><b id="groups">0</b></div>
<div class="card"><span class="label">ÐÐ¾Ð´Ð°ÑÐºÐ¾Ð² Ð² Ð³ÑÑÐ¿Ð¿Ð°Ñ</span><b id="matched">0</b></div>
<div class="card"><span class="label">ÐÑÑÐ¾ÑÐ½Ð¸ÐºÐ¾Ð²</span><b id="sources">0</b></div>
</div>
<section class="panel"><h2>Ð¡ÐºÐ°Ð½Ð¸ÑÐ¾Ð²Ð°Ð½Ð¸Ðµ</h2>
<p class="muted">Ð Ð°Ð±Ð¾ÑÐµÐµ Ð¿Ð¾Ð´ÐºÐ»ÑÑÐµÐ½Ð¸Ðµ Ð² ÑÑÐ¾Ð¹ Ð²ÐµÑÑÐ¸Ð¸ â Ð¾ÑÐ¸ÑÐ¸Ð°Ð»ÑÐ½ÑÐ¹ Portals Partner API. ÐÑÐ¶ÐµÐ½ ÐºÐ»ÑÑ PORTALS_API_KEY Ð¸ Ð´Ð¾ÑÑÑÐ¿ Ðº API. ÐÑÑÐ°Ð»ÑÐ½ÑÐµ Ð¿Ð»Ð¾ÑÐ°Ð´ÐºÐ¸ Ð½Ðµ Ð¾Ð±Ð¾Ð·Ð½Ð°ÑÐµÐ½Ñ ÐºÐ°Ðº Ð¿Ð¾Ð´ÐºÐ»ÑÑÑÐ½Ð½ÑÐµ: Ð¸Ñ Ð¸Ð½ÑÐµÑÑÐµÐ¹ÑÑ Ð¸ Ð¿ÑÐ°Ð²Ð° Ð´Ð¾ÑÑÑÐ¿Ð° Ð½ÑÐ¶Ð½Ð¾ Ð¿ÑÐ¾Ð²ÐµÑÐ¸ÑÑ Ð¾ÑÐ´ÐµÐ»ÑÐ½Ð¾.</p>
<div class="actions"><button id="sync" onclick="sync()">Ð¡ÐºÐ°Ð½Ð¸ÑÐ¾Ð²Ð°ÑÑ Portals</button><button class="alt" onclick="load()">ÐÐ±Ð½Ð¾Ð²Ð¸ÑÑ</button><button class="alt" onclick="csv()">Ð¡ÐºÐ°ÑÐ°ÑÑ CSV</button></div><div class="status" id="status"></div></section>
<section class="panel"><h2>ÐÐ°Ð¹Ð´ÐµÐ½Ð½ÑÐµ ÑÐ¾Ð²Ð¿Ð°Ð´ÐµÐ½Ð¸Ñ</h2>
<div class="filters"><input id="q" placeholder="ÐÐ¾Ð¸ÑÐº Ð¿Ð¾ ÐºÐ¾Ð»Ð»ÐµÐºÑÐ¸Ð¸ Ð¸ ÑÐ°ÑÐ°ÐºÑÐµÑÐ¸ÑÑÐ¸ÐºÐ°Ð¼" oninput="draw()"><input id="m" placeholder="Ð¤Ð¸Ð»ÑÑÑ Ð¿Ð¾ Ð¿Ð»Ð¾ÑÐ°Ð´ÐºÐµ" oninput="draw()"><input id="n" type="number" min="2" value="2" oninput="draw()"></div>
<div class="tablebox"><table><thead><tr><th>ÐÐ¾Ð»Ð»ÐµÐºÑÐ¸Ñ Ð¸ ÑÐ²Ð¾Ð¹ÑÑÐ²Ð°</th><th>ÐÐ¾Ð»Ð¸ÑÐµÑÑÐ²Ð¾</th><th>ÐÐ»Ð¾ÑÐ°Ð´ÐºÐ¸</th><th>ÐÐ±ÑÑÐ²Ð»ÐµÐ½Ð¸Ñ</th></tr></thead><tbody id="rows"><tr><td class="empty" colspan="4">ÐÐ°Ð³ÑÑÐ·ÐºÐ°â¦</td></tr></tbody></table></div></section>
<p class="muted">ÐÐ¾Ð¼ÐµÑ Ð¿Ð¾Ð´Ð°ÑÐºÐ° Ð½Ðµ Ð²ÑÐ¾Ð´Ð¸Ñ Ð² ÐºÐ»ÑÑ ÑÐ¾Ð²Ð¿Ð°Ð´ÐµÐ½Ð¸Ñ. Ð¦ÐµÐ½Ñ Ð¿Ð¾ÐºÐ°Ð·Ð°Ð½Ñ Ð² Ð¸ÑÑÐ¾Ð´Ð½Ð¾Ð¹ Ð²Ð°Ð»ÑÑÐµ Ð¿Ð»Ð¾ÑÐ°Ð´ÐºÐ¸ Ð¸ Ð½Ðµ ÑÑÐ°Ð²Ð½Ð¸Ð²Ð°ÑÑÑÑ Ð½Ð°Ð¿ÑÑÐ¼ÑÑ. ÐÑÐ¸Ð»Ð¾Ð¶ÐµÐ½Ð¸Ðµ ÑÐ¾Ð»ÑÐºÐ¾ ÑÐ¸ÑÐ°ÐµÑ Ð¾Ð±ÑÑÐ²Ð»ÐµÐ½Ð¸Ñ: Ð¿Ð¾ÐºÑÐ¿Ð¾Ðº, Ð¿ÑÐ¾Ð´Ð°Ð¶ Ð¸ Ð¿ÐµÑÐµÐ²Ð¾Ð´Ð¾Ð² Ð½ÐµÑ.</p>
</main><script>
let data=[];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function req(path,opt={}){let r=await fetch(path,opt),d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d}
async function load(){try{let d=await req("/api/groups");data=d.groups;document.getElementById("total").textContent=d.total_gifts;document.getElementById("groups").textContent=data.length;document.getElementById("matched").textContent=data.reduce((a,x)=>a+x.count,0);document.getElementById("sources").textContent=d.sources.length;document.getElementById("health").textContent="Ð¡ÐµÑÐ²ÐµÑ ÑÐ°Ð±Ð¾ÑÐ°ÐµÑ";draw()}catch(e){document.getElementById("status").textContent=e.message}}
function draw(){let q=document.getElementById("q").value.toLowerCase(),m=document.getElementById("m").value.toLowerCase(),n=+(document.getElementById("n").value||2);let a=data.filter(x=>x.count>=n&&[x.collection,x.model,x.backdrop,x.symbol].join(" ").toLowerCase().includes(q)&&x.marketplaces.join(" ").toLowerCase().includes(m));document.getElementById("rows").innerHTML=a.length?a.map(x=>`<tr><td><b>${esc(x.collection)}</b><div class="small">Model: ${esc(x.model)}<br>Backdrop: ${esc(x.backdrop)}<br>Symbol: ${esc(x.symbol)}</div></td><td><b>${x.count}</b></td><td>${x.marketplaces.map(v=>`<span class="tag">${esc(v)}</span>`).join("")}</td><td>${x.items.map(v=>`<div>${v.url?`<a target="_blank" rel="noopener" href="${esc(v.url)}">`:''}${esc(v.marketplace)} Â· ${esc(v.price||"ÑÐµÐ½Ð° Ð½/Ð´")} ${esc(v.currency||"")}${v.url?"</a>":""}</div>`).join("")}</td></tr>`).join(""):'<tr><td class="empty" colspan="4">Ð¡Ð¾Ð²Ð¿Ð°Ð´ÐµÐ½Ð¸Ð¹ Ð¿Ð¾ÐºÐ° Ð½ÐµÑ</td></tr>'}
async function sync(){let b=document.getElementById("sync"),s=document.getElementById("status");b.disabled=true;s.textContent="ÐÐ°Ð³ÑÑÐ¶Ð°ÐµÐ¼ Ð¾Ð±ÑÑÐ²Ð»ÐµÐ½Ð¸Ñâ¦";try{let d=await req("/api/sync/portals",{method:"POST"});s.textContent=`ÐÐ¾ÑÐ¾Ð²Ð¾. ÐÐ¾Ð»ÑÑÐµÐ½Ð¾: ${d.received}; Ð¾Ð±ÑÐ°Ð±Ð¾ÑÐ°Ð½Ð¾: ${d.saved}; Ð¿ÑÐ¾Ð¿ÑÑÐµÐ½Ð¾ Ð±ÐµÐ· Ð²ÑÐµÑ ÑÑÑÑ ÑÐ²Ð¾Ð¹ÑÑÐ²: ${d.skipped}; Ð²ÑÐµÐ³Ð¾ Ð² Ð±Ð°Ð·Ðµ: ${d.total_gifts}.`;await load()}catch(e){s.textContent="ÐÑÐ¸Ð±ÐºÐ°: "+e.message}finally{b.disabled=false}}
function csv(){let rows=[["collection","model","backdrop","symbol","count","marketplaces"]];data.forEach(x=>rows.push([x.collection,x.model,x.backdrop,x.symbol,x.count,x.marketplaces.join("|")]));let s=rows.map(r=>r.map(v=>'"'+String(v??"").replace(/"/g,'""')+'"').join(",")).join("\\n");let a=document.createElement("a");a.href=URL.createObjectURL(new Blob(["\\ufeff"+s],{type:"text/csv;charset=utf-8"}));a.download="gift-matches.csv";a.click();URL.revokeObjectURL(a.href)}
load();
</script></body></html>"""

def connect():
    c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; return c

def init_db():
    with connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS listings(
        id INTEGER PRIMARY KEY, marketplace TEXT NOT NULL, external_id TEXT NOT NULL,
        collection TEXT NOT NULL, model TEXT NOT NULL, backdrop TEXT NOT NULL,
        symbol TEXT NOT NULL, number TEXT, price TEXT, currency TEXT, url TEXT,
        raw TEXT, seen TEXT NOT NULL, UNIQUE(marketplace,external_id))""")
        c.execute("CREATE INDEX IF NOT EXISTS feature_idx ON listings(collection,model,backdrop,symbol)")

def norm(v): return " ".join(str(v or "").strip().casefold().split())

def get_attrs(attrs):
    out={}
    if isinstance(attrs,list):
        for a in attrs:
            if isinstance(a,dict):
                k=a.get("type") or a.get("name") or a.get("trait_type")
                v=a.get("value") or a.get("value_name")
                if k and v is not None: out[norm(k)]=str(v).strip()
    elif isinstance(attrs,dict): out={norm(k):str(v) for k,v in attrs.items()}
    return out

def portals_call(offset):
    if not PORTALS_KEY: raise RuntimeError("ÐÐµ Ð·Ð°Ð´Ð°Ð½ PORTALS_API_KEY. ÐÐ¾Ð±Ð°Ð²Ñ ÐµÐ³Ð¾ Ð² Ð¿ÐµÑÐµÐ¼ÐµÐ½Ð½ÑÐµ Ð¾ÐºÑÑÐ¶ÐµÐ½Ð¸Ñ ÑÐµÑÐ²ÐµÑÐ°.")
    params=urllib.parse.urlencode({"status":"listed","limit":PAGE_SIZE,"offset":offset,"sort_by":"listed_at desc"})
    req=urllib.request.Request(BASE+"/nfts/search?"+params,headers={"Authorization":"partners "+PORTALS_KEY,"Accept":"application/json","User-Agent":"GiftScanner/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=35) as r: return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body=e.read().decode("utf-8","replace")[:600]
        if e.code in (401,403): raise RuntimeError(f"Portals API Ð¾ÑÐºÐ°Ð·Ð°Ð» ({e.code}). ÐÑÐ¾Ð²ÐµÑÑ ÐºÐ»ÑÑ Ð¸ Ð¿ÑÐ°Ð²Ð¾ Ð´Ð¾ÑÑÑÐ¿Ð°. {body}")
        raise RuntimeError(f"Portals API HTTP {e.code}: {body}")
    except urllib.error.URLError as e: raise RuntimeError("ÐÑÐ¸Ð±ÐºÐ° Ð¿Ð¾Ð´ÐºÐ»ÑÑÐµÐ½Ð¸Ñ Ðº Portals: "+str(e.reason))

def save_portals(x):
    a=get_attrs(x.get("attributes"))
    model=a.get("model",""); backdrop=a.get("backdrop",""); symbol=a.get("symbol","")
    name=str(x.get("name") or "").strip(); eid=str(x.get("id") or x.get("tg_id") or "")
    if not all((name,eid,model,backdrop,symbol)): return False
    now=datetime.now(timezone.utc).isoformat()
    with connect() as c:
        c.execute("""INSERT INTO listings(marketplace,external_id,collection,model,backdrop,symbol,number,price,currency,url,raw,seen)
        VALUES('Portals',?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(marketplace,external_id) DO UPDATE SET
        collection=excluded.collection,model=excluded.model,backdrop=excluded.backdrop,
        symbol=excluded.symbol,number=excluded.number,price=excluded.price,
        raw=excluded.raw,seen=excluded.seen""",
        (eid,name,model,backdrop,symbol,str(x.get("external_collection_number") or ""),
         str(x.get("price") or ""), "GRAM", "", json.dumps(x,ensure_ascii=False), now))
    return True

def sync():
    if not LOCK.acquire(False): raise RuntimeError("Ð¡ÐºÐ°Ð½Ð¸ÑÐ¾Ð²Ð°Ð½Ð¸Ðµ ÑÐ¶Ðµ Ð²ÑÐ¿Ð¾Ð»Ð½ÑÐµÑÑÑ.")
    try:
        received=saved=skipped=0
        for p in range(MAX_PAGES):
            d=portals_call(p*PAGE_SIZE); items=d.get("results",[])
            if not isinstance(items,list) or not items: break
            received+=len(items)
            for x in items:
                if save_portals(x): saved+=1
                else: skipped+=1
            if len(items)<PAGE_SIZE: break
            time.sleep(1.05)
        with connect() as c: total=c.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        return {"received":received,"saved":saved,"skipped":skipped,"total_gifts":total}
    finally: LOCK.release()

def groups_data():
    with connect() as c: rows=[dict(x) for x in c.execute("SELECT * FROM listings")]
    grouped=defaultdict(list); sources=set()
    for x in rows:
        sources.add(x["marketplace"])
        key=tuple(norm(x[k]) for k in ("collection","model","backdrop","symbol"))
        grouped[key].append({k:x[k] for k in ("marketplace","number","price","currency","url","external_id")})
    groups=[]
    for key,items in grouped.items():
        if len(items)<2: continue
        groups.append({"collection":key[0],"model":key[1],"backdrop":key[2],"symbol":key[3],
                       "count":len(items),"marketplaces":sorted({i["marketplace"] for i in items}),"items":items})
    groups.sort(key=lambda x:(-x["count"],x["collection"]))
    return {"total_gifts":len(rows),"groups":groups,"sources":sorted(sources)}

class Handler(BaseHTTPRequestHandler):
    def send_data(self,obj,status=200,content_type="application/json; charset=utf-8"):
        b=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.send_header("Content-Type",content_type);self.send_header("Content-Length",str(len(b)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(b)
    def do_GET(self):
        path=urllib.parse.urlparse(self.path).path
        if path=="/": self.send_data(PAGE.encode(),content_type="text/html; charset=utf-8")
        elif path=="/api/groups": self.send_data(groups_data())
        elif path=="/api/health": self.send_data({"status":"ok","portals_configured":bool(PORTALS_KEY)})
        else: self.send_data({"error":"Not found"},404)
    def do_POST(self):
        if urllib.parse.urlparse(self.path).path!="/api/sync/portals": self.send_data({"error":"Not found"},404);return
        try:
            result=sync();stats=groups_data()
            self.send_data({"status":"ok",**result,"duplicate_groups":len(stats["groups"])})
        except Exception as e: self.send_data({"error":str(e)},400)
    def log_message(self,fmt,*args): print("[HTTP]",fmt%args)

def main():
    init_db()
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    print(f"Gift Scanner: http://{HOST}:{PORT}")
    print("Portals API key:", "Ð½Ð°ÑÑÑÐ¾ÐµÐ½" if PORTALS_KEY else "Ð½Ðµ Ð·Ð°Ð´Ð°Ð½")
    print("ÐÐ°Ð·Ð°:",DB)
    print("Ð¢Ð¾Ð»ÑÐºÐ¾ ÑÑÐµÐ½Ð¸Ðµ Ð¾Ð±ÑÑÐ²Ð»ÐµÐ½Ð¸Ð¹. Ctrl+C Ð´Ð»Ñ Ð¾ÑÑÐ°Ð½Ð¾Ð²ÐºÐ¸.")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\\nÐÑÑÐ°Ð½Ð¾Ð²ÐºÐ°â¦")
    finally: server.server_close()

if __name__=="__main__": main()
