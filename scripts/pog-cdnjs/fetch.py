"""Freeze cdnjs default popularity order and default JS distributions."""
import argparse,concurrent.futures,hashlib,json,time,urllib.request,urllib.parse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--resume',action='store_true');a=p.parse_args();root=a.out;root.mkdir(parents=True,exist_ok=a.resume)
(root/'downloads').mkdir(exist_ok=a.resume);(root/'metadata').mkdir(exist_ok=a.resume)
def fetch(url):
 for attempt in range(3):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ReCall-POG-research/1.0'}),timeout=35) as r:return r.read()
  except Exception:
   if attempt==2:raise
   time.sleep(attempt+1)
def savejson(path,d):path.write_text(json.dumps(d,indent=2)+'\n')
url='https://api.cdnjs.com/libraries?fields=github,fileType,version,filename,license&limit=120'
raw=(root/'ranking.json').read_bytes() if a.resume else fetch(url);(root/'ranking.json').write_bytes(raw);(root/'api-schema.json').write_bytes(fetch('https://api.cdnjs.com/api'))
previous={r['rank']:r for r in json.loads((root/'downloads.json').read_text())['candidates']} if a.resume else {}
data=json.loads(raw)['results']
def download(item):
 rank,entry=item;name=entry['name'];record={'rank':rank,'entry':entry}
 if previous.get(rank,{}).get('status')=='downloaded':return previous[rank]
 if entry.get('fileType') not in ['js','mjs','cjs']:return record|{'status':'excluded','reason':'Default file type is not JavaScript.'}
 try:
  meta_raw=fetch('https://api.cdnjs.com/libraries/'+urllib.parse.quote(name,safe='')+'?fields=name,version,filename,assets,license,repository')
  (root/'metadata'/f'{rank:03d}.json').write_bytes(meta_raw);meta=json.loads(meta_raw)
  version=entry['version'];assets=next((x for x in meta.get('assets',[]) if x['version']==version),None)
  if assets is None:
   v=json.loads(fetch('https://api.cdnjs.com/libraries/'+urllib.parse.quote(name,safe='')+'/'+urllib.parse.quote(version,safe='')));assets=v
  files=assets.get('files',[]);latest=entry['latest'];prefix=f'https://cdnjs.cloudflare.com/ajax/libs/{name}/{version}/';default=urllib.parse.unquote(latest.split(prefix,1)[1])
  readable=default.replace('.min.js','.js').replace('.min.mjs','.mjs').replace('.min.cjs','.cjs')
  filename=readable if readable in files else default
  asset_url=prefix+urllib.parse.quote(filename,safe='/@')
  raw=fetch(asset_url);raw.decode('utf-8')
  if raw.lstrip().startswith(b'<'):raise ValueError('HTML instead of JavaScript')
  dest=root/'downloads'/f'{rank:03d}-{name.replace("/","_")}.js';dest.write_bytes(raw)
  return record|{'status':'downloaded','library':name,'version':version,'filename':filename,'url':asset_url,'file':str(dest.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'readableCompanion':filename!=default}
 except Exception as e:return record|{'status':'failed','reason':str(e)}
# Snapshot enough ordered candidates to replace CSS entries, byte-identical aliases,
# unavailable artifacts or modules without inventoried definitions. No POG result filters.
candidates=list(enumerate(data[:75],1))
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
 results=list(pool.map(download,candidates))
savejson(root/'downloads.json',{'rankingURL':url,'retrievedAtUTC':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'policy':'API default popularity order; first 40 JS entries with a downloadable, parseable default distribution containing definitions; prefer unminified counterpart when listed; exclude byte-identical aliases. No filtering by POG counts or collision outcomes.','candidates':results})
print(json.dumps({'downloaded':sum(r['status']=='downloaded' for r in results),'attempted':len(results),'out':str(root)}))
