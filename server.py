import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

KEY = os.environ.get("GEMINI_API_KEY", "").strip()
BASE = "https://generativelanguage.googleapis.com/v1beta/"

if not KEY:
    raise SystemExit("GEMINI_API_KEY is missing")

def call(path, data=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": KEY
        }
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)

def get_models():
    models = []
    path = "models?pageSize=100"
    while path:
        result = call(path)
        for model in result.get("models", []):
            name = model["name"]
            if "generateContent" in model.get("supportedGenerationMethods", []):
                if "gemini" in name and not any(
                    x in name for x in [
                        "image", "audio", "tts", "live",
                        "embedding", "robotics", "computer-use"
                    ]
                ):
                    models.append(name)
        token = result.get("nextPageToken")
        path = "models?pageSize=100&pageToken=" + token if token else None

    models.sort(key=lambda m: (
        "hydrogen" not in m,
        "flash" not in m,
        "preview" in m
    ))
    print("Available models:", models, flush=True)
    return models

def ask_ai(question):
    models = get_models()

    if not models:
        raise RuntimeError("No compatible Gemini models")

    instruction = (
        "Сен UstazLit AI білім беру көмекшісісің. "
        "Әдебиет және басқа тақырыптар бойынша сұрақтарға жауап бер. "
        "Қазақша сұраққа қазақша, орысша сұраққа орысша жауап бер. "
        "Оқушыларға түсінікті, нақты жауап бер. "
        "Егер кейіпкер атынан жауап сұралса, сол рөлді сақта. "
        "Белгісіз ақпаратты ойдан шығарма."
    )

    payload = {
        "systemInstruction": {
            "parts": [{"text": instruction}]
        },
        "contents": [
            {"parts": [{"text": question}]}
        ],
        "generationConfig": {
            "maxOutputTokens": 4096
        }
    }

    for model in models[:6]:
        try:
            print("Trying model:", model, flush=True)
            result = call(model + ":generateContent", payload)

            candidates = result.get("candidates", [])
            if not candidates:
                continue

            parts = candidates[0].get("content", {}).get("parts", [])
            answer = "\n".join(
                p.get("text", "")
                for p in parts
                if not p.get("thought")
            ).strip()

            if answer:
                print("SUCCESS:", model, flush=True)
                return answer

        except urllib.error.HTTPError as e:
            print("Model unavailable:", model, e.code, flush=True)
            if e.code in (401, 403):
                raise RuntimeError("Gemini API access denied")
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(1)

        except (TimeoutError, urllib.error.URLError):
            print("Connection error:", model, flush=True)

    raise RuntimeError(
        "Gemini уақытша қолжетімсіз. Кейін қайталап көріңіз."
    )

class Handler(SimpleHTTPRequestHandler):

    def __init__(self, *args, **kwargs):
        super().__init__(
            *args,
            directory=str(Path(__file__).resolve().parent / "public"),
            **kwargs
        )

    def do_POST(self):
        if self.path != "/api/ask":
            self.send_error(404)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 30000:
                raise ValueError("Question too long")

            data = json.loads(self.rfile.read(length))
            question = str(data.get("question", "")).strip()[:10000]

            if not question:
                raise ValueError("Сұрақ жазыңыз")

            output = {"answer": ask_ai(question)}

        except Exception as e:
            print("AI error:", type(e).__name__, flush=True)
            output = {
                "error": str(e).replace(KEY, "[hidden]")
            }

        body = json.dumps(
            output, ensure_ascii=False
        ).encode("utf-8")

        self.send_response(200)
        self.send_header(
            "Content-Type", "application/json; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

port = int(os.environ.get("PORT", "8765"))

server = ThreadingHTTPServer(("0.0.0.0", port), Handler)

print("USTAZLIT NEW VERSION - HYDROGEN", flush=True)
server.serve_forever()
