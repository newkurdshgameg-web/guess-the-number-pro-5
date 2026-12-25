from flask import Flask, render_template, request, jsonify, session
import secrets
import string
import threading
import time
import os

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0").lower() in ("1", "true", "yes")

rooms = {}
lock = threading.Lock()
ROOM_TTL = 60 * 60 * 6

def clean_name(value):
    value = str(value or "").strip()[:18]
    return value or "Player"

def make_code():
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(5))
        if code not in rooms:
            return code

def public_state(room, player_id):
    me = room["players"].get(player_id)
    if not me:
        return None
    opponent_id = next((pid for pid in room["players"] if pid != player_id), None)
    opponent = room["players"].get(opponent_id) if opponent_id else None
    is_setter = room["setter"] == player_id
    return {
        "code": room["code"],
        "me": me["name"],
        "opponent": opponent["name"] if opponent else None,
        "players_count": len(room["players"]),
        "phase": room["phase"],
        "is_setter": is_setter,
        "is_my_turn": room["phase"] == "guessing" and room["guesser"] == player_id,
        "score": me["score"],
        "opponent_score": opponent["score"] if opponent else 0,
        "message": room["message"],
        "last_hint": room["last_hint"] if room["last_hint_for"] == player_id else "",
        "round": room["round"],
        "finished": room["phase"] == "finished"
    }

@app.get("/")
def home():
    return render_template("index.html")

@app.post("/api/create")
def create_room():
    data = request.get_json(silent=True) or {}
    name = clean_name(data.get("name"))
    try:
        secret = int(data.get("secret"))
    except (TypeError, ValueError):
        return jsonify(error="Secret number must be a whole number."), 400
    if not 1 <= secret <= 100:
        return jsonify(error="Choose a secret number from 1 to 100."), 400

    with lock:
        code = make_code()
        player_id = secrets.token_urlsafe(18)
        rooms[code] = {
            "code": code,
            "players": {player_id: {"name": name, "score": 0}},
            "setter": player_id,
            "guesser": None,
            "secret": secret,
            "phase": "waiting",
            "message": "Waiting for the second player to join.",
            "last_hint": "",
            "last_hint_for": None,
            "round": 1,
            "updated": time.time()
        }
    session["room"] = code
    session["player"] = player_id
    return jsonify(code=code, player_id=player_id)

@app.post("/api/join")
def join_room():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "")).strip().upper()
    name = clean_name(data.get("name"))
    with lock:
        room = rooms.get(code)
        if not room:
            return jsonify(error="Room code not found."), 404
        if len(room["players"]) >= 2:
            return jsonify(error="This room already has two players."), 400
        player_id = secrets.token_urlsafe(18)
        room["players"][player_id] = {"name": name, "score": 0}
        room["guesser"] = player_id
        room["phase"] = "guessing"
        room["message"] = f"{name} joined! Guess the secret number."
        room["updated"] = time.time()
    session["room"] = code
    session["player"] = player_id
    return jsonify(code=code, player_id=player_id)

def get_current():
    code = session.get("room")
    player_id = session.get("player")
    room = rooms.get(code)
    if not room or player_id not in room["players"]:
        return None, None
    return room, player_id

@app.get("/api/state")
def state():
    with lock:
        room, player_id = get_current()
        if not room:
            return jsonify(error="Your room session was not found. Create or join a room again."), 401
        room["updated"] = time.time()
        return jsonify(public_state(room, player_id))

@app.post("/api/secret")
def set_secret():
    data = request.get_json(silent=True) or {}
    try:
        secret = int(data.get("secret"))
    except (TypeError, ValueError):
        return jsonify(error="Enter a whole number."), 400
    if not 1 <= secret <= 100:
        return jsonify(error="Choose a number from 1 to 100."), 400
    with lock:
        room, player_id = get_current()
        if not room:
            return jsonify(error="Room session not found."), 401
        if room["phase"] != "waiting_secret" or room["setter"] != player_id:
            return jsonify(error="It is not your turn to set a secret number."), 400
        room["secret"] = secret
        room["phase"] = "guessing"
        room["message"] = "Secret saved. The other player can guess now."
        room["last_hint"] = ""
        room["last_hint_for"] = None
        room["updated"] = time.time()
        return jsonify(ok=True)

@app.post("/api/guess")
def guess():
    data = request.get_json(silent=True) or {}
    try:
        number = int(data.get("guess"))
    except (TypeError, ValueError):
        return jsonify(error="Enter a whole number."), 400
    if not 1 <= number <= 100:
        return jsonify(error="Choose a number from 1 to 100."), 400
    with lock:
        room, player_id = get_current()
        if not room:
            return jsonify(error="Room session not found."), 401
        if room["phase"] != "guessing" or room["guesser"] != player_id:
            return jsonify(error="It is not your turn to guess."), 400
        if number < room["secret"]:
            hint = "TOO LOW — try a higher number."
            room["last_hint"] = hint
            room["last_hint_for"] = player_id
            room["message"] = f"{room['players'][player_id]['name']} guessed too low."
        elif number > room["secret"]:
            hint = "TOO HIGH — try a lower number."
            room["last_hint"] = hint
            room["last_hint_for"] = player_id
            room["message"] = f"{room['players'][player_id]['name']} guessed too high."
        else:
            room["players"][player_id]["score"] += 1
            setter = room["setter"]
            room["setter"] = player_id
            room["guesser"] = setter
            room["phase"] = "waiting_secret"
            room["last_hint"] = "Correct! You won this round."
            room["last_hint_for"] = player_id
            room["message"] = f"{room['players'][player_id]['name']} found the number! Now the players swap roles."
            room["round"] += 1
        room["updated"] = time.time()
        return jsonify(ok=True)

@app.post("/api/leave")
def leave():
    session.pop("room", None)
    session.pop("player", None)
    return jsonify(ok=True)

@app.errorhandler(500)
def server_error(_):
    return jsonify(error="Server error. Please try again."), 500

if __name__ == "__main__":
    # Local test: open http://127.0.0.1:5000 on your computer.
    # For internet play, deploy this app to a Python hosting service.
    app.run(host="0.0.0.0", port=5000, debug=False)
