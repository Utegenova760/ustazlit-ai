import json, urllib.request, urllib.error, urllib.parse, os, getpass, webbrowser, threading, re, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
key=os.environ.get('GEMINI_API_KEY','').strip()
if not key: raise SystemExit('Set GEMINI_API_KEY in hosting environment')
base='https://generativelanguage.googleapis.com/v1beta/'
cache = {}
model_cache = (0, [])
lock = threading.Lock()
def call(path, data=None):
    req=urllib.request.Request(base+path+('&' if '?' in path else '?')+'key='+urllib.parse.quote(key,safe=''), data=json.dumps(data, ensure_ascii=False).encode('utf-8') if data else None, headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=15) as r: return json.load(r)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(Path(__file__).resolve().parent / "public"),**kwargs)
    def do_POST(self):
        if self.path!='/api/ask': self.send_error(404); return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if n>20000: raise ValueError('Question too long')
            q=json.loads(self.rfile.read(n))['question'][:5000]
            global model_cache
            cache_key = " ".join(q.casefold().split())
            with lock:
                cached = cache.get(cache_key)
            if cached and time.monotonic()-cached[0]<3600:
                self.reply({"answer":cached[1]})
                return
            if time.monotonic()-model_cache[0]<1800 and model_cache[1]:
                names=model_cache[1]
            else:
                models=[]
                path='models?pageSize=100'
                while path:
                    page=call(path); models.extend(page.get('models',[]))
                    token=page.get('nextPageToken')
                    path='models?pageSize=100&pageToken='+urllib.parse.quote(token) if token else None
                names=[m['name'] for m in models if 'generateContent' in m.get('supportedGenerationMethods',[]) and 'flash' in m['name'] and not any(x in m['name'] for x in ['image','audio','tts','live','robotics','embedding','computer-use'])]
                names.sort(key=lambda m: (m!='models/gemini-2.5-flash', 'preview' in m or 'experimental' in m, 'lite' in m))
                names.sort(key=lambda m: (m != 'models/gemini-2.5-flash-lite', m != 'models/gemini-2.5-flash', 'preview' in m or 'experimental' in m))
                model_cache=(time.monotonic(),names)
            if not names: raise ValueError('No compatible Gemini Flash model')
            for model in names[:3]:
                try:
                    result=call(model+':generateContent',{'systemInstruction':{'parts':[{'text':'Сен UstazLit AI қазақ әдебиеті ұстазысың. Қазақша сауатты жауап бер. Дерекке сенімсіз болсаң ашық айт.'}]},'contents':[{'parts':[{'text':q}]}], 'generationConfig':{'maxOutputTokens':2048}})
                    break
                except (TimeoutError, urllib.error.URLError) as e:
                    last_error=e
                    if not isinstance(e, urllib.error.HTTPError): continue
                    if e.code not in (404, 400, 429, 500, 502, 503, 504): raise
                    if e.code in (429, 500, 502, 503, 504): time.sleep(0.3)
                    print('Model unavailable:',model,e.code,flush=True)
                    last_error=e
            else: raise last_error
            candidates=result.get('candidates',[])
            if not candidates: raise ValueError('Gemini candidates жоқ: '+str(result.get('promptFeedback',{})))
            answer='\n'.join(p.get('text','') for p in candidates[0].get('content',{}).get('parts',[]) if not p.get('thought'))
            if not answer: raise ValueError('Gemini мәтін қайтармады: '+str(candidates[0].get('finishReason','unknown')))
            with lock:
                if len(cache)>=256: cache.pop(next(iter(cache)))
                cache[cache_key]=(time.monotonic(),answer)
            out={'answer':answer}
        except urllib.error.HTTPError as e:
            try:
                detail=json.loads(e.read().decode('utf-8', errors='replace')).get('error',{}).get('message','') if e.fp else ''
            except Exception:
                detail=str(e.reason)
            out={'error':f'Gemini API қатесі: {e.code}. {detail.replace(key, "[hidden]").replace(urllib.parse.quote(key,safe=''), '[hidden]')}'}
        except Exception as e:
            detail=(type(e).__name__+': '+str(e)).replace(key,'[hidden]')
            print(detail,flush=True)
            out={'error':'AI қатесі: '+detail}
        self.reply(out)
    def reply(self,out):
        b=json.dumps(out,ensure_ascii=False).encode(); self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.end_headers(); self.wfile.write(b)
server=ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),Handler)
print('UstazLit AI ready',flush=True)
server.serve_forever()
