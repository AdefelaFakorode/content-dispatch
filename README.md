# content-dispatch

A folder-watching agent that schedules social posts to Buffer (Instagram, X,
TikTok, YouTube, LinkedIn) by dropping a media file + matching JSON config
into `drop/pending/`.

## Setup

```powershell
python -m venv venv
./venv/Scripts/Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # then fill in BUFFER_API_KEY
```

## Run

```powershell
python agent.py
```

Drop a pair into `drop/pending/`:

```
drop/pending/launch_clip.mp4
drop/pending/launch_clip.json
```

Where `launch_clip.json` looks like:

```json
{
  "caption": "We're live!",
  "profile_ids": ["buffer_profile_id"],
  "scheduled_at": "2026-05-10T14:00:00Z",
  "platforms": ["instagram", "twitter"]
}
```

On success both files move to `drop/processed/`. All activity is appended to
`logs/activity.log` and streamed to stdout.

## Layout

```
agent.py             # entry point (loads .env, starts watcher)
agents/
  watcher.py         # watchdog observer + pair detection
  poster.py          # Buffer API client
  validator.py       # JSON config + media validation
  logger.py          # rotating file + stdout logger
drop/
  pending/           # drop new posts here
  processed/         # successful posts archived here
logs/activity.log    # rotating run log
```
