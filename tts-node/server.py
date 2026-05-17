import json
import uuid
import requests
import os
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer

VOICEVOX_URL = "http://localhost:50021"
SECRET_TOKEN = "tu-token"
CACHE_DIR = "/data/data/com.termux/files/home/tts-cache"

os.makedirs(CACHE_DIR, exist_ok=True)

lock = False

def get_cache_path(text, speaker):
    key = f"{speaker}:{text}"
    hash = hashlib.md5(key.encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{hash}.wav")

def generate_wav(text, speaker, filename):
    query_resp = requests.post(
        f"{VOICEVOX_URL}/audio_query",
        params={"text": text, "speaker": speaker}
    )
    query_resp.raise_for_status()

    synth_resp = requests.post(
        f"{VOICEVOX_URL}/synthesis",
        params={"speaker": speaker},
        json=query_resp.json(),
        headers={"Content-Type": "application/json"}
    )
    synth_resp.raise_for_status()

    with open(filename, "wb") as f:
        f.write(synth_resp.content)

class Handler(BaseHTTPRequestHandler):
    def check_auth(self):
        token = self.headers.get("Authorization", "")
        return token == f"Bearer {SECRET_TOKEN}"

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        elif self.path == "/cache/stats":
            if not self.check_auth():
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b"unauthorized")
                return
            files = os.listdir(CACHE_DIR)
            total_size = sum(os.path.getsize(os.path.join(CACHE_DIR, f)) for f in files)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({
                "files": len(files),
                "size_mb": round(total_size / 1024 / 1024, 2)
            }).encode())

    def do_POST(self):
        global lock
        if self.path == "/tts":
            if not self.check_auth():
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b"unauthorized")
                return

            length = int(self.headers['Content-Length'])
            body = self.rfile.read(length)
            data = json.loads(body.decode())

            if lock:
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b"busy")
                return

            lock = True
            try:
                speaker = data.get("speaker", 1)
                text = data["text"]
                cache_path = get_cache_path(text, speaker)

                if not os.path.exists(cache_path):
                    generate_wav(text, speaker, cache_path)

                with open(cache_path, "rb") as f:
                    audio_data = f.read()

                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(audio_data)))
                self.end_headers()
                self.wfile.write(audio_data)

            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())
            finally:
                lock = False

        elif self.path == "/cache/clear":
            if not self.check_auth():
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b"unauthorized")
                return
            try:
                files = os.listdir(CACHE_DIR)
                count = 0
                for f in files:
                    os.remove(os.path.join(CACHE_DIR, f))
                    count += 1
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "deleted": count
                }).encode())
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())

    def log_message(self, format, *args):
        pass

HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()