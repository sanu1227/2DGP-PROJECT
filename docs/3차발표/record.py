"""녹음과 90초 시연 영상을 합쳐 사용자의 동영상 폴더에 저장한다."""
import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import webbrowser

ROOT = Path(__file__).resolve().parent
VIDEO = ROOT / "발표영상.mp4"
OUTPUT = Path.home() / "Videos" / "2DGP 3차 발표"


def cues():
    text = (ROOT / "녹음 대본.md").read_text(encoding="utf-8-sig")
    return [[int(m)*60 + int(s), line] for m, s, line in
            re.findall(r"^\*\*(\d\d):(\d\d)\*\* (.+)$", text, re.M)]


def assemble(recording, folder):
    output = folder / "용사가 지나간 자리 - 3차 발표.mp4"
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(VIDEO), "-i", str(recording),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "160k", "-ar", "48000", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad",
        "-t", "90", "-movflags", "+faststart", str(output)
    ], check=True, timeout=120)
    return output


class RecordingHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_bytes(self, data, mime, code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.send_bytes((ROOT / "recorder.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/cues":
            self.send_bytes(json.dumps(cues(), ensure_ascii=False).encode(), "application/json")
        elif self.path == "/video":
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(VIDEO.stat().st_size))
            self.end_headers()
            try:
                with VIDEO.open("rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                pass
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/record" or self.headers.get("Origin") != self.server.origin:
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= 32 * 1024 * 1024:
            self.send_error(400)
            return
        suffix = ".m4a" if self.headers.get("Content-Type", "").startswith("audio/mp4") else ".webm"
        OUTPUT.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=OUTPUT))
        recording = folder / ("원본 녹음" + suffix)
        recording.write_bytes(self.rfile.read(size))
        try:
            out = assemble(recording, folder)
        except (OSError, subprocess.SubprocessError) as error:
            self.send_bytes(f"영상 합성 실패. 원본 녹음 위치는 {recording}입니다. {error}".encode(),
                            "text/plain; charset=utf-8", 500)
            return
        self.send_bytes(str(out).encode(), "text/plain; charset=utf-8")


def serve():
    if not shutil.which("ffmpeg") or not VIDEO.is_file():
        raise SystemExit("발표영상.mp4와 FFmpeg 설치 경로를 확인하세요.")
    with ThreadingHTTPServer(("127.0.0.1", 0), RecordingHandler) as server:
        server.origin = f"http://127.0.0.1:{server.server_port}"
        print(f"녹음 화면 {server.origin}\n녹음이 끝날 때까지 이 창을 열어 두세요.", flush=True)
        webbrowser.open(server.origin)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    serve()
