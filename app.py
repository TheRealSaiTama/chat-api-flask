from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect
from functools import wraps
import sqlite3
import bcrypt
import jwt
import eventlet
from datetime import datetime, timedelta

app = Flask(__name__)
app.config['SECRET_KEY'] = 'chalchalkedikha'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='eventlet')

DATABASE = 'chat.db'
online_users = {}

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rooms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            recipient_id INTEGER,
            room_id INTEGER,
            content TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sender_id) REFERENCES users(id),
            FOREIGN KEY (recipient_id) REFERENCES users(id),
            FOREIGN KEY (room_id) REFERENCES rooms(id)
        )
    ''')
    
    conn.commit()
    conn.close()

def generate_token(user_id):
    payload = {
        'user_id': user_id,
        'exp': datetime.utcnow() + timedelta(days=7)
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')

def verify_token(token):
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        return payload['user_id']
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'error': 'Token is missing'}), 401
        
        if token.startswith('Bearer '):
            token = token[7:]
        
        user_id = verify_token(token)
        if not user_id:
            return jsonify({'error': 'Invalid or expired token'}), 401
        
        return f(user_id, *args, **kwargs)
    return decorated

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    
    if not username or not email or not password:
        return jsonify({'error': 'Missing required fields'}), 400
    
    password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            'INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
            (username, email, password_hash)
        )
        conn.commit()
        user_id = cursor.lastrowid
        token = generate_token(user_id)
        
        return jsonify({
            'message': 'User registered successfully',
            'user_id': user_id,
            'token': token
        }), 201
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Username or email already exists'}), 409
    finally:
        conn.close()

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Missing required fields'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, password_hash FROM users WHERE username = ?', (username,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        return jsonify({'error': 'Invalid credentials'}), 401
    
    if bcrypt.checkpw(password.encode('utf-8'), user['password_hash']):
        token = generate_token(user['id'])
        return jsonify({
            'message': 'Login successful',
            'user_id': user['id'],
            'token': token
        }), 200
    else:
        return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/messages/history', methods=['GET'])
@token_required
def get_message_history(user_id):
    recipient_id = request.args.get('recipient_id')
    room_id = request.args.get('room_id')
    limit = request.args.get('limit', 50)
    
    conn = get_db()
    cursor = conn.cursor()
    
    if room_id:
        cursor.execute('''
            SELECT m.id, m.sender_id, m.content, m.timestamp, u.username as sender_username
            FROM messages m
            JOIN users u ON m.sender_id = u.id
            WHERE m.room_id = ?
            ORDER BY m.timestamp DESC
            LIMIT ?
        ''', (room_id, limit))
    elif recipient_id:
        cursor.execute('''
            SELECT m.id, m.sender_id, m.recipient_id, m.content, m.timestamp, u.username as sender_username
            FROM messages m
            JOIN users u ON m.sender_id = u.id
            WHERE (m.sender_id = ? AND m.recipient_id = ?) OR (m.sender_id = ? AND m.recipient_id = ?)
            ORDER BY m.timestamp DESC
            LIMIT ?
        ''', (user_id, recipient_id, recipient_id, user_id, limit))
    else:
        return jsonify({'error': 'recipient_id or room_id required'}), 400
    
    messages = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({'messages': messages}), 200

@app.route('/users/online', methods=['GET'])
@token_required
def get_online_users(user_id):
    return jsonify({'online_users': list(online_users.values())}), 200

@app.route('/rooms', methods=['POST'])
@token_required
def create_room(user_id):
    data = request.get_json()
    room_name = data.get('name')
    
    if not room_name:
        return jsonify({'error': 'Room name is required'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute('INSERT INTO rooms (name) VALUES (?)', (room_name,))
        conn.commit()
        room_id = cursor.lastrowid
        return jsonify({'message': 'Room created', 'room_id': room_id}), 201
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Room name already exists'}), 409
    finally:
        conn.close()

@app.route('/rooms', methods=['GET'])
@token_required
def get_rooms(user_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, name, created_at FROM rooms ORDER BY created_at DESC')
    rooms = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify({'rooms': rooms}), 200

@socketio.on('connect')
def handle_connect():
    token = request.args.get('token')
    
    if not token:
        disconnect()
        return False
    
    user_id = verify_token(token)
    if not user_id:
        disconnect()
        return False
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT username FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        disconnect()
        return False
    
    online_users[request.sid] = {
        'user_id': user_id,
        'username': user['username'],
        'sid': request.sid
    }
    
    emit('user_connected', {
        'user_id': user_id,
        'username': user['username']
    }, broadcast=True)
    
    emit('online_users', {
        'users': list(online_users.values())
    })
    
    return True

@socketio.on('disconnect')
def handle_disconnect():
    if request.sid in online_users:
        user_info = online_users[request.sid]
        del online_users[request.sid]
        
        emit('user_disconnected', {
            'user_id': user_info['user_id'],
            'username': user_info['username']
        }, broadcast=True)

@socketio.on('send_message')
def handle_send_message(data):
    if request.sid not in online_users:
        emit('error', {'message': 'Unauthorized'})
        return
    
    sender_info = online_users[request.sid]
    sender_id = sender_info['user_id']
    content = data.get('content')
    recipient_id = data.get('recipient_id')
    room_id = data.get('room_id')
    
    if not content:
        emit('error', {'message': 'Message content is required'})
        return
    
    if not recipient_id and not room_id:
        emit('error', {'message': 'Either recipient_id or room_id is required'})
        return
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO messages (sender_id, recipient_id, room_id, content) VALUES (?, ?, ?, ?)',
        (sender_id, recipient_id, room_id, content)
    )
    conn.commit()
    message_id = cursor.lastrowid
    
    cursor.execute('SELECT timestamp FROM messages WHERE id = ?', (message_id,))
    timestamp = cursor.fetchone()['timestamp']
    conn.close()
    
    message_data = {
        'id': message_id,
        'sender_id': sender_id,
        'sender_username': sender_info['username'],
        'recipient_id': recipient_id,
        'room_id': room_id,
        'content': content,
        'timestamp': timestamp
    }
    
    if room_id:
        emit('new_message', message_data, room=f'room_{room_id}')
    else:
        emit('new_message', message_data)
        
        for sid, user_info in online_users.items():
            if user_info['user_id'] == recipient_id:
                emit('new_message', message_data, room=sid)
                break
    
    emit('message_sent', {'message_id': message_id, 'timestamp': timestamp})

@socketio.on('join_room')
def handle_join_room(data):
    if request.sid not in online_users:
        emit('error', {'message': 'Unauthorized'})
        return
    
    room_id = data.get('room_id')
    if not room_id:
        emit('error', {'message': 'room_id is required'})
        return
    
    join_room(f'room_{room_id}')
    user_info = online_users[request.sid]
    
    emit('room_joined', {
        'room_id': room_id,
        'user_id': user_info['user_id'],
        'username': user_info['username']
    }, room=f'room_{room_id}')

@socketio.on('leave_room')
def handle_leave_room(data):
    if request.sid not in online_users:
        emit('error', {'message': 'Unauthorized'})
        return
    
    room_id = data.get('room_id')
    if not room_id:
        emit('error', {'message': 'room_id is required'})
        return
    
    leave_room(f'room_{room_id}')
    user_info = online_users[request.sid]
    
    emit('room_left', {
        'room_id': room_id,
        'user_id': user_info['user_id'],
        'username': user_info['username']
    }, room=f'room_{room_id}')

if __name__ == '__main__':
    init_db()
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)
