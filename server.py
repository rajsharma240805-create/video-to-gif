import http.server
import os
import subprocess
import tempfile
from pathlib import Path

PORT = 8085

def parse_multipart(raw: bytes, content_type: str):
    boundary = None
    for part in content_type.split(";"):
        part = part.strip()
        if part.startswith("boundary="):
            boundary = part.split("=", 1)[1].strip("\"")
    fields = {}
    file_bytes = b""
    if not boundary:
        return fields, file_bytes
    delim = ("--" + boundary).encode()
    for chunk in raw.split(delim)[1:-1]:
        if b"\r\n\r\n" not in chunk:
            continue
        header_blob, body = chunk.split(b"\r\n\r\n", 1)
        body = body.removesuffix(b"\r\n")
        headers = header_blob.decode("utf-8", errors="ignore")
        if "filename=" in headers:
            file_bytes = body
        else:
            for line in headers.split("\r\n"):
                if "name=" in line:
                    name = line.split("name=\"", 1)[1].split("\"", 1)[0]
                    fields[name] = body.decode("utf-8", errors="ignore").strip()
    return fields, file_bytes

def make_gif(video_data: bytes, start: float, duration: float, width: int, fps: int) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        in_path = Path(tmp) / "input_video"
        out_path = Path(tmp) / "clip.gif"
        in_path.write_bytes(video_data)
        vf = f"fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(max(0.0, start)),
            "-t", str(min(15.0, max(0.5, duration))),
            "-i", str(in_path),
            "-vf", vf,
            "-loop", "0",
            str(out_path)
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode != 0 or not out_path.exists():
            return b""
        return out_path.read_bytes()

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory="public", **kwargs)
    def do_POST(self):
        if self.path == "/api/gif":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            fields, video_data = parse_multipart(raw, self.headers.get("Content-Type", ""))
            if not video_data:
                self.send_response(400)
                self.end_headers()
                return
            start = float(fields.get("start", "0") or 0)
            duration = float(fields.get("duration", "3") or 3)
            width = int(fields.get("width", "480") or 480)
            fps = int(fields.get("fps", "12") or 12)
            gif_bytes = make_gif(video_data, start, duration, width, fps)
            if not gif_bytes:
                self.send_response(500)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/gif")
            self.send_header("Content-Disposition", "attachment; filename=\"clip.gif\"")
            self.send_header("Content-Length", str(len(gif_bytes)))
            self.end_headers()
            self.wfile.write(gif_bytes)
        else:
            self.send_response(404)
            self.end_headers()

if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}")
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
