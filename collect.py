"""Import approved HTML pages with one layout per page or approved JSON feeds."""
import json, time, re, io
from pathlib import Path
from urllib.parse import urlparse, urljoin, parse_qs
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from PIL import Image
ROOT=Path(__file__).parent
UA='COCHubBaseIndexer/1.0'
s=requests.Session(); s.headers['User-Agent']=UA
robots={}
def get(url):
    p=urlparse(url)
    if p.scheme!='https' or not p.hostname: raise ValueError('HTTPS required')
    origin=f'https://{p.netloc}'
    if origin not in robots:
        r=s.get(origin+'/robots.txt',timeout=15,allow_redirects=False)
        if r.status_code not in (200,404): raise ValueError('robots unavailable')
        rp=RobotFileParser(); rp.parse(r.text.splitlines() if r.status_code==200 else []); robots[origin]=rp
    if not robots[origin].can_fetch(UA,url): raise ValueError('robots disallows URL')
    time.sleep(1)
    with s.get(url,timeout=20,stream=True,allow_redirects=False) as r:
        if r.status_code!=200: raise ValueError(f'HTTP {r.status_code}')
        data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>8_000_000: raise ValueError('response too large')
        return bytes(data)
def valid_link(u):
    p=urlparse(u); q=parse_qs(p.query)
    return p.scheme=='https' and p.netloc=='link.clashofclans.com' and q.get('action')==['OpenLayout'] and bool(q.get('id'))
def fingerprint(data):
    im=Image.open(io.BytesIO(data)).convert('RGB'); out=[]
    for angle in (0,90,180,270):
        pix=list(im.rotate(angle,expand=True).resize((17,16),Image.Resampling.BILINEAR).getdata())
        out.append(''.join('1' if sum(pix[y*17+x])>sum(pix[y*17+x+1]) else '0' for y in range(16) for x in range(16)))
    return out
def pages(cfg):
    url=cfg['url']; raw=get(url)
    if cfg.get('format')=='json':
        yield from json.loads(raw)[:100]; return
    soup=BeautifulSoup(raw,'html.parser')
    for item in soup.select(cfg['item_selector'])[:100]:
        a=item.select_one(cfg['link_selector']); img=item.select_one(cfg['image_selector'])
        if not a or not img: continue
        src=img.get('data-src') or img.get('src'); href=a.get('href')
        if src and href: yield dict(image=urljoin(url,src),copy=urljoin(url,href),name=cfg.get('name','Published base'),level=cfg.get('level','Unknown'),type=cfg.get('type','Unknown'),source=url)
def main():
    path=ROOT/'base-index.json'; old=json.loads(path.read_text()); records={r['copy']:r for r in old}
    for cfg in json.loads((ROOT/'sources.json').read_text()):
        if cfg.get('permission_confirmed') is not True: continue
        try:
            for row in pages(cfg):
                try:
                    if not valid_link(row['copy']) or row['copy'] in records: continue
                    row={k:row[k] for k in ('image','copy','name','level','type','source')}; row['hashes']=fingerprint(get(row['image'])); records[row['copy']]=row
                except Exception as e: print('Skipped layout:',e)
        except Exception as e: print('Skipped source:',e)
    path.write_text(json.dumps(list(records.values())[-5000:],indent=2)+'\n'); print('Indexed layouts:',len(records))
if __name__=='__main__': main()
