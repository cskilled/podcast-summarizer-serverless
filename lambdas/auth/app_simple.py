import json
import os
import jwt
import hashlib
import time
from typing import Dict, Any
from datetime import datetime, timedelta

JWT_SECRET = os.environ.get('JWT_SECRET_KEY', 'your-secret-key')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24

# Simple in-memory user store for demo (replace with real database in production)
DEMO_USERS = {
    "demo@example.com": {
        "password_hash": "5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",  # "password"
        "user_id": "1",
        "email": "demo@example.com"
    }
}

def hash_password(password: str) -> str:
    """Simple password hashing using SHA256."""
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash."""
    return hash_password(password) == password_hash

def create_jwt_token(user_data: dict) -> str:
    """Create JWT token for user."""
    payload = {
        'user_id': user_data['user_id'],
        'email': user_data['email'],
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for auth operations."""
    try:
        path = event.get('rawPath', '/')
        method = event.get('requestContext', {}).get('http', {}).get('method', 'POST')

        # Route handling - handle both with and without stage prefix
        if path.endswith('/auth/login') and method == 'POST':
            return login(event)
        elif path.endswith('/auth/register') and method == 'POST':
            return register(event)
        else:
            return {
                'statusCode': 404,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({
                    'error': 'Not found',
                    'path': path,
                    'method': method,
                    'available_endpoints': [
                        'POST /auth/login',
                        'POST /auth/register'
                    ]
                })
            }
    except Exception as e:
        print(f"Error in lambda_handler: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'error': 'Internal server error',
                'exception': str(e),
                'path': event.get('rawPath', '/'),
                'method': event.get('requestContext', {}).get('http', {}).get('method', 'UNKNOWN')
            })
        }

def login(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user login."""
    try:
        body = json.loads(event.get('body', '{}'))
        email = body.get('email', '').lower().strip()
        password = body.get('password', '')

        if not email or not password:
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Email and password are required'})
            }

        # Check if user exists in demo store
        user = DEMO_USERS.get(email)
        if not user or not verify_password(password, user['password_hash']):
            return {
                'statusCode': 401,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Invalid credentials'})
            }

        # Create JWT token
        token = create_jwt_token(user)

        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'token': token,
                'user': {
                    'user_id': user['user_id'],
                    'email': user['email']
                }
            })
        }

    except Exception as e:
        print(f"Error in login: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def register(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user registration (simplified demo version)."""
    try:
        body = json.loads(event.get('body', '{}'))
        email = body.get('email', '').lower().strip()
        password = body.get('password', '')

        if not email or not password:
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Email and password are required'})
            }

        if len(password) < 6:
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Password must be at least 6 characters'})
            }

        # Check if user already exists
        if email in DEMO_USERS:
            return {
                'statusCode': 409,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'User already exists'})
            }

        # Create new user (in demo store)
        user_id = str(len(DEMO_USERS) + 1)
        new_user = {
            'password_hash': hash_password(password),
            'user_id': user_id,
            'email': email
        }
        DEMO_USERS[email] = new_user

        # Create JWT token
        token = create_jwt_token(new_user)

        return {
            'statusCode': 201,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'token': token,
                'user': {
                    'user_id': user_id,
                    'email': email
                }
            })
        }

    except Exception as e:
        print(f"Error in register: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

