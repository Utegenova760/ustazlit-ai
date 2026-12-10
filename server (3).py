import json, os, time, urllib.request, urllib.error, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
key=os.environ.get('GEMINI_API_KEY','').strip()
if not key: raise SystemExit('Set GEMINI_API_KEY in hosting environment')
base='https://generativelanguage.googleapis.com/v1beta/'
models_cache=(0,[])
slots=threading.BoundedSemaphore(4)
def call(path,data=None,timeout=12):
    req=urllib.request.Request(base+path,data=json.dumps(data,ensure_ascii=False).encode() if data is not None else None,headers={'Content-Type':'application/json','x-goog-api-key':key})
    with urllib.request.urlopen(req,timeout=timeout) as r: return json.load(r)
def models():
    global models_cache
    if time.monotonic()-models_cache[0]<1800 and models_cache[1]: return models_cache[1]
    import urllib.parse
    found=[]; path='models?pageSize=100'
    while path:
        page=call(path); found.extend(page.get('models',[])); token=page.get('nextPageToken'); path='models?pageSize=100&pageToken='+urllib.parse.quote(token) if token else None
    names=[m['name'] for m in found if 'generateContent' in m.get('supportedGenerationMethods',[]) and 'gemini' in m['name'] and not any(x in m['name'] for x in ['image','audio','tts','live','robotics','embedding','computer-use'])]
    names.sort(key=lambda m: ('latest' in m, 'flash' not in m, 'preview' in m or 'experimental' in m, 'lite' not in m, m))
    print('Discovered Gemini models:', names, flush=True)
    models_cache=(time.monotonic(),names); return names
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(Path(__file__).resolve().parent/'public'),**kw)
    def do_POST(self):
        if self.path!='/api/ask': self.send_error(404); return
        ru=False
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=100000: raise ValueError('Invalid request')
            d=json.loads(self.rfile.read(n)); q=str(d['question']).strip()[:5000]; ru=d.get('lang')=='ru'
            if not q: raise ValueError('Empty question')
            if not slots.acquire(blocking=False): raise RuntimeError('busy')
            try:
                instruction='You are UstazLit AI, a helpful educational assistant. Answer questions on any subject, not just literature. Explain clearly for students. Match the language of the latest question, using Russian or Kazakh as appropriate. Do not invent facts or quotations. If uncertain, say so. Follow age-appropriate safety. If a character is specified, simulate that character in first person, distinguish fictional interpretation from historical fact, and still answer general questions usefully.'
                if d.get('character'): instruction+=' Character: '+str(d['character'])[:1500]
                contents=[]
                for m in d.get('history',[])[-8:]:
                    if isinstance(m,dict) and m.get('role') in ('user','model'): contents.append({'role':m['role'],'parts':[{'text':str(m.get('text',''))[:2000]}]})
                contents.append({'role':'user','parts':[{'text':q}]})
                payload={'systemInstruction':{'parts':[{'text':instruction}]},'contents':contents,'generationConfig':{'maxOutputTokens':4096}}
                preferred='models/gemini-4-hydrogen'
                try: discovered=models()
                except (urllib.error.URLError, TimeoutError): discovered=[]
                names=[preferred]+[m for m in discovered if m!=preferred]; deadline=time.monotonic()+55; answer=''
                print('Preferred Gemini model:', preferred, flush=True)
                for attempt,model in enumerate((names+names[:2])[:12]):
                    remaining=deadline-time.monotonic()
                    if remaining<2: break
                    try:
                        result=call(model+':generateContent',payload,min(25,remaining))
                        candidates=result.get('candidates',[])
                        if candidates: answer='\n'.join(p.get('text','') for p in candidates[0].get('content',{}).get('parts',[]) if not p.get('thought')).strip()
                        if answer: break
                    except urllib.error.HTTPError as e:
                        print('Gemini status',e.code,model,flush=True)
                        if e.code not in (400,404,429,500,502,503,504): raise
                    except (TimeoutError,urllib.error.URLError): pass
                    time.sleep(0.5)
                if not answer: raise RuntimeError('unavailable')
                out={'answer':answer}
            finally: slots.release()
        except Exception as e:
            print('AI request failed:',type(e).__name__,flush=True)
            out={'error':'AI временно недоступен. Попробуйте немного позже.' if ru else 'AI уақытша қолжетімсіз. Біраздан кейін қайта сұрап көріңіз.'}
        b=json.dumps(out,ensure_ascii=False).encode(); self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.end_headers(); self.wfile.write(b)
print('UstazLit AI Hydrogen v4', flush=True)
ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),Handler).serve_forever()
