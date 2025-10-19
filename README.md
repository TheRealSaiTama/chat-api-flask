# Real-Time Chat API with WebSockets

A professional real-time chat backend built with Flask and Flask-SocketIO, featuring user authentication, WebSocket communication, message persistence, and online user tracking.

## Features

- User registration and authentication with JWT tokens
- Real-time messaging using WebSockets (Flask-SocketIO)
- Direct messaging between users
- Chat rooms/group messaging
- Message history persistence in SQLite
- Online/offline user presence tracking
- Message history retrieval

## Installation

1. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Run the application:
```bash
python app.py
```

The server will start on `http://localhost:5000`

## API Endpoints

### Authentication

#### Register
- **POST** `/register`
- Body: `{"username": "string", "email": "string", "password": "string"}`
- Response: `{"message": "User registered successfully", "user_id": int, "token": "string"}`

#### Login
- **POST** `/login`
- Body: `{"username": "string", "password": "string"}`
- Response: `{"message": "Login successful", "user_id": int, "token": "string"}`

### Messages

#### Get Message History
- **GET** `/messages/history?recipient_id=<id>` (for direct messages)
- **GET** `/messages/history?room_id=<id>` (for room messages)
- **GET** `/messages/history?recipient_id=<id>&limit=<number>` (optional limit)
- Headers: `Authorization: Bearer <token>`
- Response: `{"messages": [...]}`

### Users

#### Get Online Users
- **GET** `/users/online`
- Headers: `Authorization: Bearer <token>`
- Response: `{"online_users": [...]}`

### Rooms

#### Create Room
- **POST** `/rooms`
- Headers: `Authorization: Bearer <token>`
- Body: `{"name": "string"}`
- Response: `{"message": "Room created", "room_id": int}`

#### Get All Rooms
- **GET** `/rooms`
- Headers: `Authorization: Bearer <token>`
- Response: `{"rooms": [...]}`

## WebSocket Events

### Connection

Connect to WebSocket with authentication token:
```javascript
const socket = io('http://localhost:5000', {
    query: { token: 'your-jwt-token' }
});
```

### Client Events (Emit)

#### send_message
Send a message to a user or room:
```javascript
socket.emit('send_message', {
    content: 'Hello!',
    recipient_id: 2,
});

socket.emit('send_message', {
    content: 'Hello room!',
    room_id: 1
});
```

#### join_room
Join a chat room:
```javascript
socket.emit('join_room', {
    room_id: 1
});
```

#### leave_room
Leave a chat room:
```javascript
socket.emit('leave_room', {
    room_id: 1
});
```

### Server Events (Listen)

#### user_connected
Triggered when a user comes online:
```javascript
socket.on('user_connected', (data) => {
    console.log(`${data.username} is now online`);
});
```

#### user_disconnected
Triggered when a user goes offline:
```javascript
socket.on('user_disconnected', (data) => {
    console.log(`${data.username} is now offline`);
});
```

#### online_users
Sent on connection with list of currently online users:
```javascript
socket.on('online_users', (data) => {
    console.log('Online users:', data.users);
});
```

#### new_message
Receive a new message:
```javascript
socket.on('new_message', (message) => {
    console.log('New message:', message);
});
```

#### message_sent
Confirmation that your message was sent:
```javascript
socket.on('message_sent', (data) => {
    console.log('Message sent with ID:', data.message_id);
});
```

#### room_joined
User joined a room:
```javascript
socket.on('room_joined', (data) => {
    console.log(`${data.username} joined room ${data.room_id}`);
});
```

#### room_left
User left a room:
```javascript
socket.on('room_left', (data) => {
    console.log(`${data.username} left room ${data.room_id}`);
});
```

#### error
Error events:
```javascript
socket.on('error', (data) => {
    console.error('Error:', data.message);
});
```

## Database Schema

### users
- id (PRIMARY KEY)
- username (UNIQUE)
- email (UNIQUE)
- password_hash
- created_at

### messages
- id (PRIMARY KEY)
- sender_id (FOREIGN KEY -> users.id)
- recipient_id (FOREIGN KEY -> users.id, nullable)
- room_id (FOREIGN KEY -> rooms.id, nullable)
- content
- timestamp

### rooms
- id (PRIMARY KEY)
- name (UNIQUE)
- created_at

## Testing with Python Client

```python
import socketio

sio = socketio.Client()

@sio.on('connect')
def on_connect():
    print('Connected to server')

@sio.on('new_message')
def on_new_message(data):
    print(f"New message from {data['sender_username']}: {data['content']}")

token = 'your-jwt-token'
sio.connect(f'http://localhost:5000?token={token}')

sio.emit('send_message', {
    'content': 'Hello World!',
    'recipient_id': 2
})

sio.wait()
```

## Security Notes

- Change the `SECRET_KEY` in production
- Use HTTPS/WSS in production
- Implement rate limiting for production use
- Add input validation and sanitization
- Consider using environment variables for sensitive configuration

