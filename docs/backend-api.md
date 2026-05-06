# Backend API

The FastAPI backend is a local-first wrapper around the existing VidCliper pipeline. It adds job submission, SQLite persistence, status lookup, and a Server-Sent Events stream without replacing the current CLI or Streamlit entry points.

## Run

```bash
uvicorn backend.api:app --reload
```

API docs are available at:

```text
http://127.0.0.1:8000/docs
```

The backend creates a local SQLite database at `data/vidcliper.db`. Runtime databases are ignored by git.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Basic API health check |
| `POST` | `/jobs` | Submit a video processing job |
| `GET` | `/jobs` | List recent jobs |
| `GET` | `/jobs/{job_id}` | Get one job and its clips |
| `GET` | `/jobs/{job_id}/events` | Stream job status as SSE |

## Submit A Job

```bash
curl -X POST http://127.0.0.1:8000/jobs \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "https://youtube.com/watch?v=VIDEO_ID",
    "num_clips": 5,
    "min_dur": 30,
    "max_dur": 90,
    "reframe": "face",
    "karaoke": true,
    "hook_overlay": true
  }'
```

Response:

```json
{
  "job_id": "...",
  "status": "queued",
  "status_url": "/jobs/...",
  "events_url": "/jobs/.../events"
}
```

## Job State

Jobs use four states:

| Status | Meaning |
| --- | --- |
| `queued` | Accepted by the API and waiting for background execution |
| `processing` | The existing pipeline is running |
| `completed` | Clips were rendered and persisted |
| `failed` | The pipeline raised an exception; check `error` |

The current backend reports coarse progress because the existing pipeline does not yet expose per-stage callbacks. Detailed stage logs still print in the worker process. A later iteration should add an optional progress callback to `run_pipeline()` and publish exact stages to the job store.

## Output Paths

If `output_dir` and `temp_dir` are not provided, each job uses scoped runtime paths:

```text
output/jobs/<job_id>/
temp/jobs/<job_id>/
```

This keeps API jobs from overwriting CLI or Streamlit outputs.

## Implementation Notes

- `backend/api.py` owns HTTP routes and background execution.
- `backend/job_store.py` owns SQLite schema and persistence.
- The backend imports and calls `main.run_pipeline()` directly, so CLI behavior remains the source of truth.
- This is intentionally not Celery/Redis yet. It is the smallest stable step toward a job-based product layer.
