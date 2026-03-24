from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3
import os
import random

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'flashcard-secret-key')
DB_PATH = os.environ.get('DB_PATH', '/data/flashcards.db')


def get_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS decks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT
            );
            CREATE TABLE IF NOT EXISTS cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deck_id INTEGER NOT NULL,
                front TEXT NOT NULL,
                back TEXT NOT NULL,
                FOREIGN KEY (deck_id) REFERENCES decks(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deck_id INTEGER NOT NULL,
                session_date TEXT DEFAULT (date('now')),
                total INTEGER NOT NULL,
                correct INTEGER NOT NULL,
                FOREIGN KEY (deck_id) REFERENCES decks(id) ON DELETE CASCADE
            );
        ''')


@app.route('/')
def index():
    with get_db() as conn:
        decks = conn.execute('''
            SELECT d.*, COUNT(c.id) as card_count
            FROM decks d LEFT JOIN cards c ON c.deck_id = d.id
            GROUP BY d.id ORDER BY d.name
        ''').fetchall()
    return render_template('index.html', decks=decks)


# --- Deck CRUD ---

@app.route('/decks/new', methods=['GET', 'POST'])
def new_deck():
    if request.method == 'POST':
        name = request.form['name'].strip()
        desc = request.form.get('description', '').strip()
        with get_db() as conn:
            conn.execute('INSERT INTO decks (name, description) VALUES (?, ?)', (name, desc))
        return redirect(url_for('index'))
    return render_template('deck_form.html', deck=None)


@app.route('/decks/<int:deck_id>/edit', methods=['GET', 'POST'])
def edit_deck(deck_id):
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
        if request.method == 'POST':
            conn.execute('UPDATE decks SET name=?, description=? WHERE id=?',
                         (request.form['name'].strip(), request.form.get('description', '').strip(), deck_id))
            return redirect(url_for('deck_detail', deck_id=deck_id))
    return render_template('deck_form.html', deck=deck)


@app.route('/decks/<int:deck_id>/delete', methods=['POST'])
def delete_deck(deck_id):
    with get_db() as conn:
        conn.execute('DELETE FROM decks WHERE id=?', (deck_id,))
    return redirect(url_for('index'))


@app.route('/decks/<int:deck_id>')
def deck_detail(deck_id):
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
        cards = conn.execute('SELECT * FROM cards WHERE deck_id=? ORDER BY id', (deck_id,)).fetchall()
        scores = conn.execute('''
            SELECT * FROM scores WHERE deck_id=? ORDER BY id DESC LIMIT 10
        ''', (deck_id,)).fetchall()
    return render_template('deck_detail.html', deck=deck, cards=cards, scores=scores)


# --- Card CRUD ---

@app.route('/decks/<int:deck_id>/cards/new', methods=['GET', 'POST'])
def new_card(deck_id):
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
        if request.method == 'POST':
            conn.execute('INSERT INTO cards (deck_id, front, back) VALUES (?, ?, ?)',
                         (deck_id, request.form['front'].strip(), request.form['back'].strip()))
            if request.form.get('add_another'):
                return redirect(url_for('new_card', deck_id=deck_id))
            return redirect(url_for('deck_detail', deck_id=deck_id))
    return render_template('card_form.html', deck=deck, card=None)


@app.route('/cards/<int:card_id>/edit', methods=['GET', 'POST'])
def edit_card(card_id):
    with get_db() as conn:
        card = conn.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (card['deck_id'],)).fetchone()
        if request.method == 'POST':
            conn.execute('UPDATE cards SET front=?, back=? WHERE id=?',
                         (request.form['front'].strip(), request.form['back'].strip(), card_id))
            return redirect(url_for('deck_detail', deck_id=card['deck_id']))
    return render_template('card_form.html', deck=deck, card=card)


@app.route('/cards/<int:card_id>/delete', methods=['POST'])
def delete_card(card_id):
    with get_db() as conn:
        card = conn.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        deck_id = card['deck_id']
        conn.execute('DELETE FROM cards WHERE id=?', (card_id,))
    return redirect(url_for('deck_detail', deck_id=deck_id))


# --- Study Session ---

@app.route('/decks/<int:deck_id>/study', methods=['GET', 'POST'])
def study_setup(deck_id):
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
        total_cards = conn.execute('SELECT COUNT(*) FROM cards WHERE deck_id=?', (deck_id,)).fetchone()[0]
    if request.method == 'POST':
        size = int(request.form.get('size', total_cards))
        size = min(size, total_cards)
        failed_only = request.form.get('failed_only') == '1'
        with get_db() as conn:
            if failed_only and session.get(f'failed_{deck_id}'):
                failed_ids = session[f'failed_{deck_id}']
                cards = conn.execute(
                    f'SELECT * FROM cards WHERE id IN ({",".join("?"*len(failed_ids))})',
                    failed_ids
                ).fetchall()
            else:
                cards = conn.execute('SELECT * FROM cards WHERE deck_id=?', (deck_id,)).fetchall()
        cards = random.sample(list(cards), min(size, len(cards)))
        session[f'study_{deck_id}'] = {
            'cards': [dict(c) for c in cards],
            'index': 0,
            'correct': 0,
            'failed': []
        }
        return redirect(url_for('study', deck_id=deck_id))
    has_failed = bool(session.get(f'failed_{deck_id}'))
    failed_count = len(session.get(f'failed_{deck_id}', []))
    return render_template('study_setup.html', deck=deck, total_cards=total_cards,
                           has_failed=has_failed, failed_count=failed_count)


@app.route('/decks/<int:deck_id>/study/card')
def study(deck_id):
    state = session.get(f'study_{deck_id}')
    if not state:
        return redirect(url_for('study_setup', deck_id=deck_id))
    idx = state['index']
    cards = state['cards']
    if idx >= len(cards):
        return redirect(url_for('study_result', deck_id=deck_id))
    card = cards[idx]
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
    return render_template('study_card.html', deck=deck, card=card,
                           idx=idx, total=len(cards))


@app.route('/decks/<int:deck_id>/study/answer', methods=['POST'])
def study_answer(deck_id):
    state = session.get(f'study_{deck_id}')
    if not state:
        return redirect(url_for('study_setup', deck_id=deck_id))
    correct = request.form.get('result') == 'correct'
    card = state['cards'][state['index']]
    if correct:
        state['correct'] += 1
    else:
        state['failed'].append(card['id'])
    state['index'] += 1
    session[f'study_{deck_id}'] = state
    session.modified = True
    return redirect(url_for('study', deck_id=deck_id))


@app.route('/decks/<int:deck_id>/study/result')
def study_result(deck_id):
    state = session.get(f'study_{deck_id}')
    if not state:
        return redirect(url_for('study_setup', deck_id=deck_id))
    total = len(state['cards'])
    correct = state['correct']
    failed_ids = state['failed']
    pct = round((correct / total) * 100) if total else 0

    # Persist score
    with get_db() as conn:
        deck = conn.execute('SELECT * FROM decks WHERE id=?', (deck_id,)).fetchone()
        conn.execute('INSERT INTO scores (deck_id, total, correct) VALUES (?, ?, ?)',
                     (deck_id, total, correct))
        failed_cards = []
        if failed_ids:
            failed_cards = conn.execute(
                f'SELECT * FROM cards WHERE id IN ({",".join("?"*len(failed_ids))})',
                failed_ids
            ).fetchall()

    # Save failed card ids for retry
    session[f'failed_{deck_id}'] = failed_ids
    session.pop(f'study_{deck_id}', None)
    session.modified = True

    return render_template('study_result.html', deck=deck, total=total,
                           correct=correct, pct=pct, failed_cards=failed_cards,
                           failed_count=len(failed_ids))


if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=False)
