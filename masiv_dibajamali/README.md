# MASIV Local — 2D/3D Map (Calgary sample)

This repo is a tiny local setup for exploring buildings and related layers in 2D and (optionally) 3D.
The 2D web page talks to a FastAPI backend you run on your machine. It fetches GeoJSON by the
current map view (bbox), lets you dim buildings via a natural‑language filter, and save/load simple
“projects” (map view + layer switches + the last filter).

## What’s inside

- **FastAPI backend** (Python): serves `/api/buildings`, `/api/zoning`, `/api/assessments` and a simple
  `/api/llm_filter` that returns matching building IDs; plus endpoints to save and load projects.
- **index.html**: a Leaflet map UI for 2D viewing, with layer toggles, a free‑text filter, and simple
  project save/load. It assumes the backend lives at `http://localhost:5001` by default.
- **3d.html**: a minimal viewer that reads a bbox & backend URL from the page hash and fetches
  building footprints to extrude (you supply the backend).

## Requirements

- Python 3.11+ (a virtualenv is recommended)
- macOS/Windows/Linux
- Browser (Chrome, Edge, Safari, or Firefox)

Python packages are listed in `requirements.txt`. Install them into your venv with:

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run the backend

```bash
uvicorn app:app --reload --port 5001
```
- If port **5001** is already busy, either stop the old process or pick a different port. On macOS:
  ```bash
  lsof -nP -iTCP:5001 | grep LISTEN
  kill -9 <PID>
  ```

## Open the 2D map

Open `index.html` directly in your browser (double‑click it, or drag into a tab).  
The page defaults to `http://localhost:5001` as the backend, but you can change it at the top‑left
and press **Use** to switch.

### Basic use
1. Pan/zoom to an area. The page requests the visible bbox from the backend.
2. Toggle **Buildings / Zoning / Assessments** as needed.
3. Type a plain‑English filter (e.g., `height > 120 ft`), click **Apply**. Matching buildings stay
   bright; others are dimmed.
4. **Save** a project (view, switches, last filter); **Load…** lists what you’ve saved.

### Open the 3D view
Click **Open 3D View** in the left panel. The 2D page passes the current bbox and backend URL to
`3d.html` via the fragment (`#north=…&south=…&west=…&east=…&backend=…`).

## Troubleshooting

- **2D loads but features look faint**  
  That usually means the LLM filter is still active. Press **Reset** in the filter box to restore
  full opacity.

- **3D says “Use mouse to orbit. Loading…” and stays black**  
  Most commonly: the URL fragment is missing bbox/ backend, or the backend is not reachable. From
  `index.html`, click **Open 3D View** so the fragment is filled in for you. Confirm your backend is
  running and the `/api/buildings` endpoint returns data for your current bbox.

- **Port in use**  
  Free it with the `lsof/kill` snippet above or run the backend on a different port, then update the
  backend URL in the 2D page.

## Notes for reviewers

- Frontend uses Leaflet only—no build step. Open the HTML file directly.
- The 2D page calls: `/api/buildings`, `/api/zoning`, `/api/assessments`, `/api/llm_filter`,
  `/api/save_project`, `/api/list_projects`, `/api/load_project`.
- Data styling is intentionally simple so you can swap in your own styles easily.
