# YouTube Frame Capture

A web app that takes a YouTube video URL, uses sharpness-based selection to pick the clearest frames, and lets you download them as a ZIP.

## Stack

- **Backend:** Python (FastAPI) — downloads video with yt-dlp, extracts frames with OpenCV, selects sharpest frame per time segment, returns ZIP.
- **Frontend:** React (Vite) + Tailwind CSS + Framer Motion — single-page form with animated UI.

## Prerequisites

- **Node.js** (v18+) and **npm**
- **Python** 3.10+
- **FFmpeg** on your PATH (required by yt-dlp for many formats)

## Quick start

### One-command launch (after first-time setup)

- **Windows (PowerShell):** From the project root, run `.\launch.ps1`. This opens two windows (backend on port 8000, frontend on port 5173).
- **macOS / Linux:** From the project root, run `./launch.sh`. Backend runs in the background and frontend in the foreground; press Ctrl+C to stop both.

### First-time setup

**1. Backend**

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

**2. Frontend**

```bash
cd frontend
npm install
```

Then use the launcher above, or start manually:

```bash
# Terminal 1 – backend
cd backend && .venv\Scripts\activate && uvicorn main:app --reload --port 8000

# Terminal 2 – frontend
cd frontend && npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to the backend.

### 3. Production build

- Build frontend: `cd frontend && npm run build`
- Serve backend: `uvicorn main:app --host 0.0.0.0 --port 8000`
- Serve frontend static files from `frontend/dist` (e.g. with nginx or the same host), or set the frontend’s `API_BASE` to your backend URL.

## How it works

1. You paste a YouTube URL and choose how many images (1–30).
2. Backend downloads the video with **yt-dlp** to a temp directory.
3. **OpenCV** samples frames and scores each with Laplacian variance (higher = sharper). If **Prioritize frames with clear faces** is enabled, frames with visible faces are scored higher so you get clear face shots.
4. The timeline is split into N segments; the **best frame in each segment** is kept (by sharpness, or sharpness + face score).
5. Optionally, **Apply style** runs each image through Replicate’s Stable Diffusion img2img to convert to *Minimalist Digital Illustration with a Textured Paper or Vintage Parchment aesthetic* (requires `REPLICATE_API_TOKEN`).
6. Selected frames are zipped and sent back; the browser triggers a download.

## Optional: Style conversion (Apply style)

To use **Apply style** (minimalist illustration / vintage parchment), choose a provider and set its API key. You can define keys in a file instead of environment variables.

### Defining API keys in a file

In the `backend` folder you can use either **`.env`** or **`api_keys.env`** (both are loaded; environment variables override). Copy `api_keys.env.example` to `api_keys.env` and add your keys:

```env
REPLICATE_API_TOKEN=r8_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GEMINI_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

Do not commit `api_keys.env` or `.env` if they contain real keys (they are in `backend/.gitignore`).

### Replicate

1. Sign up at [replicate.com](https://replicate.com) and get an API token.
2. Set `REPLICATE_API_TOKEN` in `backend/.env` or `backend/api_keys.env` (or in the environment).
3. In the UI, enable **Apply style** and select **Replicate**. Each frame is sent to `stability-ai/stable-diffusion-img2img` and replaced with the styled image (PNG). Replicate usage applies.

### Gemini

1. Get an API key from [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Set `GEMINI_API_KEY` in `backend/.env` or `backend/api_keys.env` (or in the environment).
3. In the UI, enable **Apply style** and select **Gemini**. Each frame is sent to Gemini’s image-editing model (`gemini-2.5-flash-image`) and replaced with the styled image (PNG). Google AI usage applies.

## Notes

- First run may be slower while the video is downloaded.
- Very long or high-resolution videos take longer; consider using a short clip for testing.
- Only standard, public YouTube watch URLs are supported (e.g. `youtube.com/watch?v=...`, `youtu.be/...`).
