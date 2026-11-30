import datetime
import importlib.util
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

spec=importlib.util.spec_from_file_location('bridge',Path(__file__).parent/'bridge.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)

def ais(now, **extra):
    row={'class':'AIS','scaled':True,'type':1,'mmsi':271000001,'lat':39.0,'lon':28.0,'speed':6.8,'course':90.8,'heading':511,
         'rxtime':datetime.datetime.fromtimestamp(now,datetime.timezone.utc).strftime('%Y%m%d%H%M%S')}
    row.update(extra)
    return {'protocol':'jsonaiscatcher','msgs':[row]}

class Tests(unittest.TestCase):
    def test_readsb_age_and_mlat(self):
        data={'now':995,'aircraft':[{'hex':'AbC123','lat':39,'lon':32,'seen':1,'seen_pos':2,'flight':'TEST123 '},
             {'hex':'def456','lat':39,'lon':32,'seen':0,'type':'mlat'},
             {'hex':'abc789','lat':39,'lon':32,'seen_pos':56,'seen':0}]}
        rows=b.aircraft(data,1000)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['seen'],7)
    def test_old_readsb_rejected(self):
        with self.assertRaises(ValueError):b.aircraft({'now':1,'aircraft':[]},1000)
    def test_invalid_positions(self):
        self.assertEqual(b.aircraft({'now':1000,'aircraft':[{'hex':'~123456','lat':39,'lon':32,'seen':0},
            {'hex':'abcdef','lat':float('nan'),'lon':32,'seen':0}]},1000),[])
    def test_ais_units_and_sentinels(self):
        rows=b.vessels(ais(1000),1000)
        self.assertEqual(rows[0]['sog'],6.8);self.assertEqual(rows[0]['cog'],90.8);self.assertNotIn('heading',rows[0])
    def test_ais_stale_unscaled_nonposition(self):
        for data in [ais(1),ais(1000,scaled=False),ais(1000,type=5),ais(1000,lat=91),ais(1000,mmsi=0)]:
            self.assertEqual(b.vessels(data,1000),[])
    def test_latest_ais_message_wins(self):
        data=ais(1000);data['msgs']+=ais(999,lat=40)['msgs']
        self.assertEqual(b.vessels(data,1000)[0]['lat'],39)
    def test_http_end_to_end_both_services(self):
        accepted=[]
        class Upstream(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                raw=json.dumps({'now':time.time(),'aircraft':[{'hex':'abcdef','lat':39,'lon':32,'seen':0}]}).encode()
                self.send_response(200);self.end_headers();self.wfile.write(raw)
            def do_POST(self):
                raw=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                assert self.headers['Authorization']=='Bearer test-key'
                rows=raw.get('aircraft',raw.get('vessels'))
                assert 0<len(rows)<=100 and abs(time.time()-raw['now'])<5
                accepted.append(raw)
                self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'ok':True,'accepted':len(rows)}).encode())
        server=ThreadingHTTPServer(('127.0.0.1',0),Upstream)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url='http://127.0.0.1:'+str(server.server_port)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                key=Path(tmp)/'key';key.write_text('test-key')
                bridge=b.Bridge('adsb',url+'/adsb',key,url+'/data/aircraft.json');bridge.cycle()
                self.assertEqual(bridge.status['state'],'accepted')
                bridge=b.Bridge('ais',url+'/ais',key)
                receiver=ThreadingHTTPServer(('127.0.0.1',0),b.handler(bridge))
                threading.Thread(target=receiver.serve_forever,daemon=True).start()
                try:
                    req=urllib.request.Request('http://127.0.0.1:'+str(receiver.server_port)+'/ais',data=json.dumps(ais(time.time())).encode(),method='POST')
                    with urllib.request.urlopen(req) as response:self.assertEqual(response.status,202)
                    bridge.cycle();self.assertEqual(bridge.status['state'],'accepted')
                    with urllib.request.urlopen('http://127.0.0.1:'+str(receiver.server_port)+'/health') as response:
                        health=response.read();self.assertNotIn(b'test-key',health)
                finally:receiver.shutdown();receiver.server_close()
            self.assertEqual(len(accepted),2)
        finally:server.shutdown();server.server_close()

if __name__=='__main__':unittest.main(verbosity=2)
