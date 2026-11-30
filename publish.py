from pathlib import Path
import json,gzip,base64,re,subprocess,os,shutil,datetime,time,urllib.request
root=Path(__file__).parent
worker=Path('/srv/san-network/standalone/worker.mjs')
source=worker.read_text()
payload=json.loads((root/'site-assets.json').read_text())
version='docker-feeder-guides-20261130'
modified=[]
def obj(name,fn):
 global source
 a=source.index('const '+name+'=')+len('const '+name+'=');value,n=json.JSONDecoder().raw_decode(source[a:]);fn(value);source=source[:a]+json.dumps(value,ensure_ascii=False,separators=(',',':'))+source[a+n:]
def encode(s):return base64.b64encode(gzip.compress(s.encode(),mtime=0)).decode()
def assets(d):
 d['/docker-feeder-guide.html']=encode(payload['page']);modified.append('/docker-feeder-guide.html')
 targets=['/join.html']+[f'/guide-{proto}-{lang}.html' for proto in ['ads-b','ais'] for lang in ['en','tr','fr','de','es']]
 for key in targets:
  if key not in d:continue
  s=gzip.decompress(base64.b64decode(d[key])).decode()
  if 'id="san-docker-guides"' not in s:
   assert s.count('</main>')==1,key
   s=s.replace('</main>',payload['cards']+'</main>')
  if key=='/join.html':
   s=re.sub(r'/join\.js\?v=[^"\s<>]+','/join.js?v='+version,s)
  d[key]=encode(s);modified.append(key)
 assert '/join.html' in modified
 # Existing member/connection pages are rendered dynamically; update their old
 # ADS-B/AIS GitHub destinations without replacing other guide logic.
 for key in ['/join.js','/member-panel.js']:
  if key not in d:continue
  s=gzip.decompress(base64.b64decode(d[key])).decode()
  for old,anchor in [('adsb-feeder-guide','1-ultrafeeder--ads-b'),('ais-feeder-guide','2-ais-catcher--ais')]:
   s=s.replace('https://github.com/Sannetworktr/'+old,'https://github.com/Sannetworktr/san-network-docker-feeders#'+anchor)
  d[key]=encode(s);modified.append(key)
obj('ASSETS',assets)
obj('STATIC_VERSIONS',lambda d:d.update({key:version for key in modified}))
subprocess.run(['docker','exec','-i','san-main','node','--check','--input-type=module'],input=source.encode(),check=True)
stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S');backup=worker.with_name('worker.mjs.before-docker-guides-'+stamp);shutil.copy2(worker,backup)
staged=worker.with_suffix('.docker-guides.tmp');staged.write_text(source);staged.chmod(worker.stat().st_mode);os.replace(staged,worker)
try:
 subprocess.run(['docker','restart','san-main'],check=True)
 for attempt in range(12):
  try:
   with urllib.request.urlopen('https://www.sannetwork.net/docker-feeder-guide.html',timeout=10) as r:
    assert r.status==200 and b'1-ultrafeeder--ads-b' in r.read()
   break
  except Exception:
   if attempt==11:raise
   time.sleep(2)
except Exception:
 shutil.copy2(backup,worker);subprocess.run(['docker','restart','san-main'],check=False);raise
print('PUBLISHED',', '.join(modified));print('ROLLBACK',backup.name)
