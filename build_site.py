from pathlib import Path
import re, html, json, gzip, base64

root=Path(__file__).parent
repo='https://github.com/Sannetworktr/san-network-docker-feeders'
def inline(s):
    s=html.escape(s)
    s=re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
    s=re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',s)
    s=re.sub(r'\[([^]]+)\]\(([^)]+)\)',lambda m:'<a href="'+(repo+'/blob/main/'+m[2] if m[2]=='TEST-RESULTS.md' else m[2])+'">'+m[1]+'</a>',s)
    s=re.sub(r'(?<!["=])(https://[^\s<]+)',r'<a href="\1">\1</a>',s)
    return s
def markdown(text):
    out=[];code=None;buf=[];listing=None;table=False
    for line in text.splitlines()+['']:
        if line.startswith('```'):
            if code is not None:out.append('<pre><code>'+html.escape('\n'.join(buf))+'</code></pre>');code=None;buf=[]
            else:code=line[3:]
            continue
        if code is not None:buf.append(line);continue
        kind='ol' if re.match(r'^\d+\. ',line) else 'ul' if line.startswith('- ') else None
        if listing and kind!=listing:out.append('</'+listing+'>');listing=None
        if kind:
            if not listing:out.append('<'+kind+'>');listing=kind
            out.append('<li>'+inline(re.sub(r'^(\d+\.|-) ', '',line))+'</li>');continue
        if line.startswith('|'):
            if re.match(r'^\|[-| ]+\|$',line):continue
            if not table:out.append('<div class="table-scroll"><table>');table=True
            out.append('<tr>'+''.join('<td>'+inline(x.strip())+'</td>' for x in line.strip('|').split('|'))+'</tr>');continue
        if table:out.append('</table></div>');table=False
        if line.startswith('#'):
            level=len(line)-len(line.lstrip('#'));title=line[level:].strip()
            anchor=re.sub(r'[^\w -]','',title.lower()).replace(' ','-')
            # Preserve the repository's documented section anchors.
            if title.startswith('1. Ultrafeeder'):anchor='1-ultrafeeder--ads-b'
            if title.startswith('2. AIS-catcher'):anchor='2-ais-catcher--ais'
            out.append(f'<h{level} id="{anchor}">{inline(title)}</h{level}>')
        elif line:out.append('<p>'+inline(line)+'</p>')
    return '\n'.join(out)
css='''body{margin:0;background:#020d18;color:#e6f4fa;font:16px/1.7 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:38px 24px 80px}a{color:#64deed}h1{font-size:clamp(28px,5vw,46px);line-height:1.2}h2{margin-top:52px;line-height:1.35;color:#b6f4fb;scroll-margin-top:25px}pre{padding:20px;background:#092236;border:1px solid #205368;border-radius:10px;overflow:auto;font-size:14px;line-height:1.6}code{font-family:ui-monospace,monospace;overflow-wrap:anywhere}p code,li code,td code{background:#123044;padding:2px 5px;border-radius:4px}nav,.links{display:flex;flex-wrap:wrap;gap:12px}nav a,.links a{padding:9px 14px;border:1px solid #205368;border-radius:8px;text-decoration:none}.kicker{color:#64deed;font-size:12px;letter-spacing:2px}td{padding:12px;border:1px solid #205368;min-width:140px}table{border-collapse:collapse;width:100%}.table-scroll{overflow:auto}li{margin:10px 0}a:focus-visible,button:focus-visible{outline:2px solid #64deed;outline-offset:4px}@media(max-width:600px){main{padding:24px 16px}pre{padding:14px;font-size:12px}}'''
page='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ultrafeeder & AIS-catcher Docker Compose guides | SAN Network</title><meta name="description" content="Connect an existing Ultrafeeder or AIS-catcher receiver to SAN Network using Docker Compose. Setup, private keys, health checks and troubleshooting."><style>'+css+'</style></head><body><main><p class="kicker">SAN NETWORK · RECEIVER CONNECTION GUIDES</p><nav><a href="/join?lang=en">← Feed Data</a><a href="#1-ultrafeeder--ads-b">Ultrafeeder</a><a href="#2-ais-catcher--ais">AIS-catcher</a><a href="#türkçe-kısa-kurulum">Türkçe</a><a href="'+repo+'">GitHub · source & Compose</a></nav>'+markdown((root/'repo/README.md').read_text())+'<p>Updated 30 November 2026 · <a href="'+repo+'/blob/main/TEST-RESULTS.md">Test results</a></p></main></body></html>'
root.joinpath('docker-feeder-guide.html').write_text(page)
cards='''<section id="san-docker-guides" style="max-width:1200px;margin:36px auto;padding:24px;border:1px solid #205368;border-radius:12px;background:#061b2b;color:#e6f4fa"><h2>Docker Compose · Ultrafeeder &amp; AIS-catcher</h2><p>Connect an existing receiver to SAN Network. Keep your current feeds. / Mevcut alıcınızı SAN Network’e bağlayın.</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:16px"><a href="/docker-feeder-guide.html#1-ultrafeeder--ads-b" style="display:block;padding:20px;border:1px solid #296078;border-radius:10px;color:#75e6f3;text-decoration:none"><strong>Ultrafeeder / readsb · ADS-B</strong><p style="color:#b6ced9">Local aircraft.json → SAN HTTPS<br>Docker Compose · setup &amp; verification ↗</p></a><a href="/docker-feeder-guide.html#2-ais-catcher--ais" style="display:block;padding:20px;border:1px solid #296078;border-radius:10px;color:#75e6f3;text-decoration:none"><strong>AIS-catcher · AIS</strong><p style="color:#b6ced9">Native HTTP JSON → SAN HTTPS<br>Docker Compose · setup &amp; verification ↗</p></a></div><p><a href="/docker-feeder-guide.html#türkçe-kısa-kurulum" style="color:#75e6f3">Türkçe kısa kurulum</a> · <a href="'''+repo+'''" style="color:#75e6f3">GitHub / README / Compose</a></p><small>Docker and local integration tests passed. Live receiver-to-production verification is installation-specific. / Docker ve yerel bağlantı testleri geçti; gerçek alıcı bağlantısı kurulumda doğrulanmalıdır.</small></section>'''
root.joinpath('site-assets.json').write_text(json.dumps({'page':page,'cards':cards},ensure_ascii=False))
print('Built guide',len(page),'bytes; cards',len(cards))
