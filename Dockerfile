FROM python:3.13-alpine
WORKDIR /app
COPY bridge.py /app/bridge.py
USER 65532:65532
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 CMD python -c "import json,time,urllib.request; d=json.load(urllib.request.urlopen('http://127.0.0.1:8088/health',timeout=3)); exit(0 if d['state']=='accepted' and time.time()-d['last_accepted']<180 else 1)"
ENTRYPOINT ["python", "-u", "/app/bridge.py"]
