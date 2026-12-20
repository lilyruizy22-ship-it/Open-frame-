import json, os, uuid
from pathlib import Path
from typing import Any
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()
app = FastAPI(title="OpenFrame")
BASE = Path(__file__).parent
STATIC = BASE / "static"
WORKFLOW = BASE / "workflows" / "workflow_api.json"
COMFY = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
IMAGE_NODE = os.getenv("IMAGE_NODE_ID", "LoadImage")
PROMPT_NODE = os.getenv("PROMPT_NODE_ID", "TextEncode")
OUTPUT_NODE = os.getenv("OUTPUT_NODE_ID", "VideoOutput")
jobs: dict[str, dict[str, Any]] = {}

app.mount("/static", StaticFiles(directory=STATIC), name="static")

@app.get("/", response_class=HTMLResponse)
async def home():
    return (STATIC / "index.html").read_text()

@app.post("/api/generate")
async def generate(image: UploadFile = File(...), prompt: str = Form(...), consent: str = Form(...)):
    if consent != "yes":
        raise HTTPException(400, "Confirm that you have rights and consent for the uploaded image.")
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(400, "Please upload an image.")
    if not WORKFLOW.exists():
        raise HTTPException(503, "No ComfyUI API workflow installed yet. See README.md.")
    data = await image.read()
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(413, "Image must be 15 MB or smaller.")
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            up = await client.post(f"{COMFY}/upload/image", files={"image": (image.filename or "input.png", data, image.content_type)})
            up.raise_for_status()
            uploaded = up.json()["name"]
            workflow = json.loads(WORKFLOW.read_text())
            workflow[IMAGE_NODE]["inputs"]["image"] = uploaded
            workflow[PROMPT_NODE]["inputs"]["text"] = prompt
            prompt_id = str(uuid.uuid4())
            result = await client.post(f"{COMFY}/prompt", json={"prompt": workflow, "client_id": prompt_id})
            result.raise_for_status()
            comfy_id = result.json()["prompt_id"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise HTTPException(502, f"Could not submit workflow to ComfyUI: {e}")
    jobs[prompt_id] = {"comfy_id": comfy_id, "status": "queued"}
    return {"job_id": prompt_id}

@app.get("/api/status/{job_id}")
async def status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found on this server.")
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.get(f"{COMFY}/history/{job['comfy_id']}")
            r.raise_for_status()
            history = r.json().get(job["comfy_id"])
        except httpx.HTTPError as e:
            raise HTTPException(502, f"ComfyUI status check failed: {e}")
    if not history:
        return {"status": "running"}
    outputs = history.get("outputs", {})
    for node in outputs.values():
        for item in node.get("gifs", []) + node.get("videos", []) + node.get("files", []):
            if item.get("filename"):
                job["file"] = item
                job["status"] = "completed"
                return {"status": "completed", "download": f"/api/download/{job_id}"}
    return {"status": "completed", "note": "Workflow finished; configure its output node mapping if no download appears."}

@app.get("/api/download/{job_id}")
async def download(job_id: str):
    job = jobs.get(job_id, {})
    item = job.get("file")
    if not item:
        raise HTTPException(404, "Video output not found.")
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.get(f"{COMFY}/view", params={"filename": item["filename"], "subfolder": item.get("subfolder", ""), "type": item.get("type", "output")})
        r.raise_for_status()
    path = BASE / f"output-{job_id}.mp4"
    path.write_bytes(r.content)
    return FileResponse(path, media_type="video/mp4", filename="openframe-video.mp4")
