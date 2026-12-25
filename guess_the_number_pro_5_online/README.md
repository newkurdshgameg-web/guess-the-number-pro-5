# GUESS THE NUMBER PRO 5.0 — Online

This is your Flask two-player online number guessing game. It supports Create Room, Join Room, 5-character room codes, alternating secret-setter/guesser roles, hints, and scores.

## Run locally

1. Install Python 3.10+.
2. In this folder run: `python -m pip install -r requirements.txt`
3. Run: `python app.py`
4. Open `http://127.0.0.1:5000`.

## Deploy publicly with Render

1. Create a GitHub account and a new **public or private repository**.
2. Upload the contents of this folder to the repository (app.py must be at the repository root and templates/index.html inside `templates/`).
3. In Render, choose **New + → Blueprint** and connect that GitHub repository. Render will read `render.yaml` and create the web service.
4. Wait for deployment. Render gives you a public `https://....onrender.com` address. Share that address with both players.

Alternatively, create a Render Web Service manually with:
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --workers 1 --threads 8 --bind 0.0.0.0:$PORT app:app`
- Environment variables: `SECRET_KEY` (a long random secret) and `COOKIE_SECURE=true`.

## Important demo limitations

- Rooms are stored in server memory. They are lost if the service restarts or redeploys.
- Keep exactly one Gunicorn worker; multiple workers would each have separate room memory.
- Free hosting may sleep when idle, so the first visit can take a little time to wake up.
- This is a small demo, not a hardened public gaming service. Add persistent shared storage, rate limits, and stronger abuse protection before a large public launch.
