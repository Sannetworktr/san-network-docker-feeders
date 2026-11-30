#!/usr/bin/env python3
"""SAN Network adapter for local readsb JSON and AIS-catcher HTTP batches."""
import argparse
import datetime
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 250000
MAX_ROWS = 100

def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def position(v):
    return number(v.get('lat')) and number(v.get('lon')) and abs(v['lat']) <= 90 and abs(v['lon']) <= 180

def stamp(v):
    if number(v):
        return float(v)
    try:
        return datetime.datetime.strptime(v, '%Y%m%d%H%M%S').replace(tzinfo=datetime.timezone.utc).timestamp()
    except (ValueError, TypeError):
        return 0

def aircraft(data, now):
    source_time = data.get('now')
    if not number(source_time) or not -15 <= now - source_time <= 60:
        raise ValueError('stale_source')
    rows = {}
    for a in data.get('aircraft', []):
        # Do not redistribute MLAT or imported/rebroadcast positions by default.
        if a.get('type') in ('mlat', 'tisb_other', 'tisb_trackfile', 'tisb_icao', 'adsc', 'other'):
            continue
        h = a.get('hex', '')
        age = a.get('seen_pos', a.get('seen'))
        if not isinstance(h, str) or not re.fullmatch('[a-fA-F0-9]{6}', h) or not position(a) or not number(age):
            continue
        age += max(0, now - source_time)
        if not 0 <= age <= 60:
            continue
        row = {'hex': h.lower(), 'lat': a['lat'], 'lon': a['lon'], 'seen': age}
        for key in ('alt_baro', 'gs', 'track', 'baro_rate', 'rssi'):
            if number(a.get(key)):
                row[key] = a[key]
        if isinstance(a.get('flight'), str):
            row['flight'] = re.sub('[^A-Za-z0-9 -]', '', a['flight'])[:16]
        rows[h.lower()] = row
    return list(rows.values())

def vessels(data, now):
    if not isinstance(data, dict) or data.get('protocol') != 'jsonaiscatcher' or not isinstance(data.get('msgs'), list):
        raise ValueError('expected_aiscatcher_http_batch')
    if len(data['msgs']) > 5000:
        raise ValueError('too_many_messages')
    rows = {}
    for a in data['msgs']:
        if not isinstance(a, dict) or a.get('scaled') is not True or a.get('type') not in (1, 2, 3, 18, 19, 27):
            continue
        ts = stamp(a.get('rxtime'))
        mmsi = str(a.get('mmsi', ''))
        if not re.fullmatch('[1-9][0-9]{8}', mmsi) or not position(a) or not -15 <= now - ts <= 120:
            continue
        row = {'mmsi': mmsi, 'lat': a['lat'], 'lon': a['lon'], '_received': ts}
        for old, new, upper in [('speed', 'sog', 102.2), ('course', 'cog', 359.999), ('heading', 'heading', 359)]:
            if number(a.get(old)) and 0 <= a[old] <= upper:
                row[new] = a[old]
        if isinstance(a.get('shipname'), str):
            row['name'] = a['shipname'][:80]
        if mmsi not in rows or rows[mmsi]['_received'] <= ts:
            rows[mmsi] = row
    return list(rows.values())

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Bridge:
    def __init__(self, service, endpoint, key_file, source=None, interval=15):
        self.service, self.endpoint, self.source = service, endpoint, source
        self.key = Path(key_file).read_text().strip()
        if not self.key or '\n' in self.key or '\r' in self.key:
            raise ValueError('invalid_key_file')
        self.interval = max(15, interval)
        self.cache, self.lock, self.cursor = {}, threading.Lock(), 0
        self.status = {'service': service, 'last_accepted': 0, 'accepted': 0, 'state': 'waiting_for_positions'}
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def ingest(self, data, now=None):
        now = time.time() if now is None else now
        rows = vessels(data, now)
        with self.lock:
            for row in rows:
                previous = self.cache.get(row['mmsi'])
                if not previous or previous['_received'] <= row['_received']:
                    self.cache[row['mmsi']] = row
            self.cache = {k: v for k, v in self.cache.items() if -15 <= now-v['_received'] <= 120}
            if len(self.cache) > 10000:
                self.cache = dict(sorted(self.cache.items(), key=lambda kv: kv[1]['_received'], reverse=True)[:10000])
        return len(rows)

    def cycle(self):
        now = time.time()
        if self.service == 'adsb':
            with self.opener.open(self.source, timeout=10) as r:
                raw = r.read(4*1024*1024+1)
            if len(raw) > 4*1024*1024:
                raise ValueError('source_too_large')
            rows = aircraft(json.loads(raw), now)
        else:
            with self.lock:
                self.cache = {k: v for k, v in self.cache.items() if -15 <= now-v['_received'] <= 120}
                rows = [{k:v for k,v in r.items() if k != '_received'} for r in self.cache.values()]
        if not rows:
            self.status['state'] = 'waiting_for_positions'
            return
        # Rotate bounded snapshots; never label rejected or empty posts successful.
        start = self.cursor % len(rows)
        rows = (rows[start:]+rows[:start])[:MAX_ROWS]
        body = json.dumps({'now': now, 'aircraft' if self.service == 'adsb' else 'vessels': rows}, allow_nan=False).encode()
        if len(body) > MAX_BODY:
            raise ValueError('payload_too_large')
        req = urllib.request.Request(self.endpoint, data=body, method='POST', headers={
            'Authorization': 'Bearer '+self.key, 'Content-Type': 'application/json', 'User-Agent': 'SAN-Docker-Bridge/1.0'})
        with self.opener.open(req, timeout=20) as r:
            result = json.loads(r.read(8192))
        if result.get('ok') is not True or not number(result.get('accepted')) or result['accepted'] <= 0:
            raise ValueError('no_accepted_positions')
        self.cursor += len(rows)
        self.status.update(state='accepted', last_accepted=time.time(), accepted=result['accepted'])
        print(json.dumps({'service':self.service, 'state':'accepted', 'accepted':result['accepted']}), flush=True)

    def run(self):
        while True:
            delay = self.interval
            try:
                self.cycle()
            except urllib.error.HTTPError as e:
                self.status['state'] = 'upstream_http_'+str(e.code)
                if e.code in (401,403):
                    delay = 300
                elif e.code == 429:
                    try: delay = max(delay, min(3600, int(e.headers.get('Retry-After', '60'))))
                    except ValueError: delay = 60
                print(json.dumps({'service':self.service,'state':self.status['state']}), flush=True)
            except Exception as e:
                self.status['state'] = 'error_'+type(e).__name__
                print(json.dumps({'service':self.service,'state':self.status['state']}), flush=True)
            time.sleep(delay)

def handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def respond(self, code, data):
            raw = json.dumps(data).encode()
            self.send_response(code); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
        def do_GET(self):
            if self.path != '/health':
                return self.respond(404, {'error':'not_found'})
            self.respond(200, bridge.status)
        def do_POST(self):
            if bridge.service != 'ais' or self.path != '/ais':
                return self.respond(404, {'error':'not_found'})
            try:
                length = int(self.headers.get('Content-Length', '-1'))
                if not 0 < length <= MAX_BODY:
                    return self.respond(413, {'error':'invalid_length'})
                self.connection.settimeout(10)
                count = bridge.ingest(json.loads(self.rfile.read(length)))
                self.respond(202, {'queued_positions':count})
            except (ValueError, TypeError, KeyError):
                self.respond(422, {'error':'invalid_ais_batch'})
    return Handler

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--service', choices=['adsb','ais'], required=True)
    p.add_argument('--source-url')
    p.add_argument('--key-file', default='/run/secrets/san_key')
    p.add_argument('--listen', default='0.0.0.0')
    p.add_argument('--port', type=int, default=8088)
    p.add_argument('--interval', type=int, default=15)
    p.add_argument('--test-endpoint', help='Loopback only, for integration tests; never use a real API key')
    a = p.parse_args()
    endpoint = 'https://ingest.sannetwork.net/api/contribute/'+a.service
    if a.test_endpoint:
        u=urllib.parse.urlsplit(a.test_endpoint)
        if u.scheme != 'http' or u.hostname not in ('127.0.0.1','localhost'):
            p.error('test endpoint must be HTTP loopback')
        endpoint=a.test_endpoint
    if a.service == 'adsb' and not a.source_url:
        p.error('--source-url is required for adsb')
    bridge=Bridge(a.service, endpoint, a.key_file, a.source_url, a.interval)
    threading.Thread(target=bridge.run, daemon=True).start()
    server=ThreadingHTTPServer((a.listen,a.port),handler(bridge)); server.daemon_threads=True
    server.serve_forever()

if __name__ == '__main__':
    main()
