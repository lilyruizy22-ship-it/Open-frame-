# OpenFrame

Android-friendly image-to-video web UI with a FastAPI backend that submits workflows to a ComfyUI server.

## Important
This is a starter integration, not a hosted video-generation service. You need a ComfyUI endpoint and a compatible image-to-video workflow exported in API format. Do not expose an unauthenticated ComfyUI server publicly.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn server:app --host 0.0.0.0 --port 8000
```
Open `http://localhost:8000`.

## Configure ComfyUI
1. Export a workflow using ComfyUI's API format.
2. Save it as `workflows/workflow_api.json`.
3. Set `COMFYUI_URL` in `.env`.
4. Set `IMAGE_NODE_ID` and `PROMPT_NODE_ID` to the node IDs in your workflow.
5. Set `OUTPUT_NODE_ID` to the node that produces the video output.

Workflow node layouts differ between models, so these IDs and the workflow must match your chosen model.

## Deployment
Deploy the FastAPI app on a host that supports persistent Python web services. The inference server can be separate. Free hosting tiers may sleep, restrict compute, or not support long-running jobs.
