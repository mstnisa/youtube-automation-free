"""
Free media service for the YouTube automation workflow.

Free stand-ins for paid AI media services:
  - Kling (image -> video)      -> /animate  (FFmpeg Ken Burns zoom/pan)
  - ElevenLabs (voice)          -> /tts      (edge-tts, free neural voices)
  - fal.ai (video/audio merge)  -> /merge    (FFmpeg concat + audio mux)
  - OpenAI image                -> /image    (Pollinations.ai, free, no API key)
  - Final review                -> /review   (title, captions and render checked together)
"""

import base64
import json
import os
import random
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

import edge_tts
import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
WIDTH, HEIGHT, FPS = 1280, 720, 25

MEDIA_TOKEN = os.environ.get("MEDIA_TOKEN", "").strip()

app = FastAPI(title="Free Media Service")


@app.middleware("http")
async def require_token(request: Request, call_next):
    # When the service is reachable from the internet (tunnel), only callers
    # that send the shared token may use it.
    if MEDIA_TOKEN and request.url.path != "/health":
        if request.headers.get("x-media-token") != MEDIA_TOKEN:
            return JSONResponse({"detail": "invalid or missing X-Media-Token"}, status_code=401)
    return await call_next(request)


def job_dir(job: str) -> Path:
    safe = "".join(c for c in job if c.isalnum() or c in "-_")
    if not safe:
        raise HTTPException(400, "invalid job id")
    d = DATA_DIR / safe
    d.mkdir(parents=True, exist_ok=True)
    return d


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise HTTPException(500, f"ffmpeg failed: {result.stderr[-800:]}")


def media_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


@app.get("/health")
def health():
    return {"ok": True}


# ---------- Text generation (OpenAI chat replacement) ----------
# Pollinations is free. Without a key it allows ~1 reply per 45 s per IP,
# so we wait and retry. A free key from https://enter.pollinations.ai
# (env POLLINATIONS_API_KEY) removes that wait.

POLLINATIONS_KEY = os.environ.get("POLLINATIONS_API_KEY", "").strip()
# One Pollinations request at a time, so parallel calls don't trip the rate limit.
POLLINATIONS_LOCK = threading.Lock()


def pollinations_headers() -> dict:
    return {"Authorization": f"Bearer {POLLINATIONS_KEY}"} if POLLINATIONS_KEY else {}


class LLMRequest(BaseModel):
    system: str
    user: str
    json_mode: bool = True


def pollinations_chat(messages: list, json_mode: bool = True, model: str = "openai"):
    body = {"model": model, "messages": messages}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    # Stay under the tunnel's ~120 s request limit: at most one cooldown wait.
    last_error = ""
    for _ in range(2):
        try:
            with POLLINATIONS_LOCK:
                r = requests.post("https://text.pollinations.ai/openai", json=body,
                                  headers=pollinations_headers(), timeout=60)
            if r.ok:
                content = r.json()["choices"][0]["message"]["content"].strip()
                if json_mode:
                    content = content.removeprefix("```json").removeprefix("```")
                    content = content.removesuffix("```").strip()
                    return json.loads(content)
                return {"text": content}
            last_error = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (402, 429):
                time.sleep(47)  # free-tier cooldown
                continue
        except (requests.RequestException, ValueError, KeyError) as e:
            last_error = str(e)
        time.sleep(5)
    raise HTTPException(502, f"text generation failed: {last_error}")


@app.post("/llm")
def llm(req: LLMRequest):
    return pollinations_chat(
        [{"role": "system", "content": req.system},
         {"role": "user", "content": req.user}],
        req.json_mode,
    )


# ---------- Voiceover (ElevenLabs replacement) ----------

class TTSRequest(BaseModel):
    job: str
    text: str
    voice: str = "en-US-GuyNeural"
    rate: str = "+0%"


@app.post("/tts")
async def tts(req: TTSRequest):
    out = job_dir(req.job) / "voice.mp3"
    communicate = edge_tts.Communicate(req.text, req.voice, rate=req.rate)
    await communicate.save(str(out))
    return {"file": out.name, "duration": round(media_duration(out), 2)}


# ---------- Image generation (OpenAI image replacement) ----------

class ImageRequest(BaseModel):
    job: str
    index: int
    prompt: str


@app.post("/image")
def image(req: ImageRequest):
    out = job_dir(req.job) / f"img_{req.index}.jpg"
    url = (
        "https://image.pollinations.ai/prompt/"
        + urllib.parse.quote(req.prompt[:900])
        + f"?width={WIDTH}&height={HEIGHT}&nologo=true&seed={random.randint(1, 10**6)}"
    )
    last_error = ""
    for _ in range(12):
        try:
            with POLLINATIONS_LOCK:
                r = requests.get(url, headers=pollinations_headers(), timeout=180)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                out.write_bytes(r.content)
                return {"file": out.name}
            last_error = f"HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code in (402, 429):
                time.sleep(47)  # free-tier cooldown: 1 image / 45 s per IP
                continue
        except requests.RequestException as e:
            last_error = str(e)
        time.sleep(10)
    raise HTTPException(502, f"image generation failed: {last_error}")


# ---------- Image -> video clip (Kling replacement) ----------

class AnimateRequest(BaseModel):
    job: str
    index: int
    duration: float = 6.0


@app.post("/animate")
def animate(req: AnimateRequest):
    d = job_dir(req.job)
    src = d / f"img_{req.index}.jpg"
    if not src.exists():
        raise HTTPException(404, f"{src.name} not found, run /image first")
    out = d / f"clip_{req.index}.mp4"
    frames = max(1, int(req.duration * FPS))
    step = 0.25 / frames  # zoom 1.0 -> 1.25 over the clip

    # Alternate camera moves so the clips don't all look the same.
    moves = [
        (f"1+{step}*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),           # zoom in, centre
        (f"1.25-{step}*on", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),        # zoom out
        ("1.2", f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"),            # pan left -> right
        (f"1+{step}*on", "0", "0"),                                          # zoom into top-left
        ("1.2", f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"),        # pan right -> left
    ]
    z, x, y = moves[req.index % len(moves)]
    vf = (
        f"scale={WIDTH * 2}:{HEIGHT * 2},"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        "format=yuv420p"
    )
    run(["ffmpeg", "-y", "-loop", "1", "-i", str(src), "-vf", vf,
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
         "-an", str(out)])
    return {"file": out.name, "duration": req.duration}


# ---------- Merge clips + voice (fal.ai replacement) ----------

class MergeRequest(BaseModel):
    job: str
    clips: int


@app.post("/merge")
def merge(req: MergeRequest):
    d = job_dir(req.job)
    voice = d / "voice.mp3"
    clip_files = [d / f"clip_{i}.mp4" for i in range(req.clips)]
    missing = [c.name for c in clip_files if not c.exists()]
    if missing or not voice.exists():
        raise HTTPException(404, f"missing files: {missing or ['voice.mp3']}")

    concat_list = d / "clips.txt"
    concat_list.write_text("".join(f"file '{c.name}'\n" for c in clip_files))
    silent = d / "video_silent.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
         "-c", "copy", str(silent)])

    final = d / "final.mp4"
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final)])
    return {
        "file": final.name,
        "duration": round(media_duration(final), 2),
        "download_url": f"/files/{d.name}/{final.name}",
    }


# ---------- Async render (start a task, then poll its status) ----------
# Making 5 free images takes several minutes, longer than a tunnel lets one
# HTTP request stay open. So /render starts the work in the background and
# returns at once; n8n then polls /status/{job} until it is "done".

class Scene(BaseModel):
    index: int
    prompt: str
    duration: float


class RenderRequest(BaseModel):
    job: str
    scenes: list[Scene]


def write_status(d: Path, **fields) -> None:
    (d / "status.json").write_text(json.dumps(fields))


def render_worker(req: RenderRequest) -> None:
    d = job_dir(req.job)
    total = len(req.scenes)
    try:
        for i, sc in enumerate(req.scenes):
            write_status(d, status="running", step=f"image {i + 1}/{total}")
            image(ImageRequest(job=req.job, index=sc.index, prompt=sc.prompt))
            write_status(d, status="running", step=f"clip {i + 1}/{total}")
            animate(AnimateRequest(job=req.job, index=sc.index, duration=sc.duration))
        write_status(d, status="running", step="merging")
        result = merge(MergeRequest(job=req.job, clips=total))
        write_status(d, status="done", **result)
    except HTTPException as e:
        write_status(d, status="failed", error=str(e.detail))
    except Exception as e:  # noqa: BLE001 - report anything to n8n
        write_status(d, status="failed", error=repr(e))


@app.post("/render")
def render(req: RenderRequest):
    d = job_dir(req.job)
    write_status(d, status="queued", step="starting")
    threading.Thread(target=render_worker, args=(req,), daemon=True).start()
    return {"job": d.name, "status": "queued"}


@app.get("/status/{job}")
def status(job: str):
    f = job_dir(job) / "status.json"
    if not f.exists():
        raise HTTPException(404, "unknown job")
    return {"job": job, **json.loads(f.read_text())}


# ---------- Final review (title + captions + render checked together) ----------
# Each step can be correct on its own and still not match the others: a title
# that promises something the narration never says, a description about a
# different angle, or a picture that doesn't fit its line. This checkpoint looks
# at all of them side by side before anything is published.

class ReviewScene(BaseModel):
    index: int
    text: str
    prompt: str
    duration: float


class ReviewRequest(BaseModel):
    job: str
    title: str
    description: str
    scenes: list[ReviewScene]


def probe_streams(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def render_checks(d: Path, scenes: list[ReviewScene]) -> list[str]:
    """Hard checks on the rendered file. Any issue here blocks publishing."""
    issues = []
    final, voice = d / "final.mp4", d / "voice.mp3"
    if not final.exists() or not voice.exists():
        return ["final.mp4 or voice.mp3 is missing"]
    info = probe_streams(final)
    kinds = [s.get("codec_type") for s in info.get("streams", [])]
    if "audio" not in kinds:
        issues.append("the final video has no audio track")
    video = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    if (video.get("width"), video.get("height")) != (WIDTH, HEIGHT):
        issues.append(f"video size is {video.get('width')}x{video.get('height')}, expected {WIDTH}x{HEIGHT}")
    final_len, voice_len = float(info["format"]["duration"]), media_duration(voice)
    if final_len < voice_len - 0.5:
        issues.append(f"narration is cut off: video {final_len:.1f}s, voice {voice_len:.1f}s")
    missing = [sc.index for sc in scenes if not (d / f"clip_{sc.index}.mp4").exists()]
    if missing:
        issues.append(f"clips missing for scenes {missing}")
    return issues


def scene_frames(d: Path, scenes: list[ReviewScene]) -> list[Path]:
    """Grab one small frame from the middle of each scene in the FINAL render."""
    frames, start = [], 0.0
    for sc in scenes:
        out = d / f"review_{sc.index}.jpg"
        run(["ffmpeg", "-y", "-ss", f"{start + sc.duration / 2:.2f}", "-i", str(d / "final.mp4"),
             "-frames:v", "1", "-vf", "scale=384:-2", "-q:v", "5", str(out)])
        frames.append(out)
        start += sc.duration
    return frames


# The free text model can't see images, so by default the review reads the
# picture briefs. Set REVIEW_VISION_MODEL (a Pollinations model with image
# input, available with a free key) to review real frames from the render.
REVIEW_VISION_MODEL = os.environ.get("REVIEW_VISION_MODEL", "").strip()

REVIEW_PROMPT = (
    "You are the last reviewer before a short video is published on YouTube. "
    "Check that the title, the description, the narration and the pictures all tell the SAME story. "
    "Flag only real mismatches, for example: the title promises something the narration never covers; "
    "the description talks about a different subject or adds claims the video doesn't make; "
    "hashtags unrelated to the topic; a picture that doesn't fit the line spoken over it; "
    "a different language between title, description and narration. Ignore style preferences. "
    'Return ONLY JSON: {"approved": boolean, "issues": [string]}'
)


@app.post("/review")
def review(req: ReviewRequest):
    d = job_dir(req.job)
    scenes = sorted(req.scenes, key=lambda s: s.index)
    issues = render_checks(d, scenes)

    package = (
        f"TITLE: {req.title}\nDESCRIPTION: {req.description}\n\n"
        + "\n".join(f"SCENE {s.index + 1} narration: {s.text}\nSCENE {s.index + 1} picture brief: {s.prompt}"
                    for s in scenes)
    )

    frames_checked, verdict = False, None
    if not issues:
        # One frame from the middle of each scene of the final video is always
        # saved (review_N.jpg) so a person can glance at what was rendered.
        frames = scene_frames(d, scenes)
        if REVIEW_VISION_MODEL:
            try:
                content = [{"type": "text", "text": package + "\n\nThe images below are frames taken "
                            "from the middle of each scene of the final video, in order."}]
                for f in frames:
                    b64 = base64.b64encode(f.read_bytes()).decode()
                    content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
                verdict = pollinations_chat([{"role": "system", "content": REVIEW_PROMPT},
                                             {"role": "user", "content": content}],
                                            model=REVIEW_VISION_MODEL)
                frames_checked = True
            except HTTPException:
                verdict = None
        if verdict is None:
            verdict = pollinations_chat([{"role": "system", "content": REVIEW_PROMPT},
                                         {"role": "user", "content": package}])
        issues += [str(i) for i in verdict.get("issues", []) if str(i).strip()]
        if not verdict.get("approved", False) and not issues:
            issues.append("reviewer did not approve but gave no reason")

    result = {"job": d.name, "approved": not issues, "issues": issues, "frames_checked": frames_checked}
    (d / "review.json").write_text(json.dumps(result, indent=2))
    return result


@app.get("/files/{job}/{name}")
def files(job: str, name: str):
    path = job_dir(job) / Path(name).name
    if not path.exists():
        raise HTTPException(404, "not found")
    return FileResponse(path)
