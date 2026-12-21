"""Loopback-only R03 UI adapter. No upload persistence or remote requests."""
import argparse,csv,io,json,threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from .models.two_stage_regoes import analyze,METHODS
LIMIT=512*1024
FIELDS={'group','concentration_mg_l','time_h','log10_cfu_ml','censoring'}
LOCK=threading.Lock()

def parse_csv(text):
    reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff'),newline=''))
    if not reader.fieldnames or len(reader.fieldnames)!=len(FIELDS) or set(reader.fieldnames)!=FIELDS:
        raise ValueError('Expected exactly the five documented CSV columns')
    rows=list(reader)
    if not rows or len(rows)>2000 or any(None in r or any(v is None or not v.strip() for v in r.values()) for r in rows):
        raise ValueError('CSV must have 1–2000 complete rows')
    return rows

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs): super().__init__(*args,directory=str(Path(__file__).resolve().parents[1]/'dist/web'),**kwargs)
    def end_headers(self):
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); super().end_headers()
    def reply(self,status,data):
        body=json.dumps(data,allow_nan=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def allowed(self):
        return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        if not self.allowed(): return self.reply(403,{'error':'Loopback host required'})
        if self.path=='/api/two-stage/health': return self.reply(200,{'version':'6.2.1','local':True})
        return super().do_GET()
    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}': return self.reply(403,{'error':'Same-origin loopback required'})
        if self.path!='/api/two-stage': return self.reply(404,{'error':'Unknown endpoint'})
        if self.headers.get_content_type()!='application/json': return self.reply(415,{'error':'JSON required'})
        try: size=int(self.headers.get('Content-Length','0'))
        except ValueError: size=0
        if not 0<size<=LIMIT: return self.reply(413,{'error':'Request size invalid'})
        if not LOCK.acquire(blocking=False): return self.reply(429,{'error':'Analysis already running'})
        try:
            payload=json.loads(self.rfile.read(size)); method=payload['method']; text=payload['csv']
            if method not in METHODS or not isinstance(text,str): raise ValueError('Invalid method or CSV')
            result=analyze(parse_csv(text),method)
            self.reply(200,result)
        except (ValueError,KeyError,TypeError,OverflowError) as e: self.reply(400,{'error':str(e)})
        except Exception: self.reply(500,{'error':'Analysis failed; inspect local terminal'})
        finally: LOCK.release()

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--port',type=int,default=4173); a=p.parse_args()
    if not (Path(__file__).resolve().parents[1]/'dist/web/index.html').is_file(): p.error('Run npm run build:web first')
    with ThreadingHTTPServer(('127.0.0.1',a.port),Handler) as s:
        print(f'http://127.0.0.1:{s.server_port}/',flush=True); s.serve_forever()
if __name__=='__main__': main()
