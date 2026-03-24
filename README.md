# Flashcard App

A simple flashcard web app built with Flask and SQLite. Create decks, add cards, and study them with score tracking.

## Features

- Create, edit, and delete decks
- Add front/back flashcards to any deck
- Study sessions with randomized card order and configurable deck size
- Retry only cards you got wrong
- Score history per deck (last 10 sessions)

## Running with Docker

Build the image first, then run it:

```bash
docker build -t flashcard-app .
```

```bash
# Without persistence (data lost on container removal)
docker run -p 5000:5000 flashcard-app

# With persistence
docker run -v flashcard-data:/data -p 5000:5000 flashcard-app
```

Open http://localhost:5000 in your browser.

## Running locally

```bash
pip install -r requirements.txt
export DB_PATH=./flashcards.db
python app.py
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `/data/flashcards.db` | Path to the SQLite database file |
| `SECRET_KEY` | `change-me-in-production` | Flask session secret key |

## Tech Stack

- Python / Flask
- SQLite
- Docker
