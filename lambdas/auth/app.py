import json
import os
import sys
import jwt
import bcrypt
from typing import Dict, Any
from datetime import datetime, timedelta

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import get_db, User

# Configuration
JWT_SECRET = os.environ.get('JWT_SECRET_KEY', 'your-secret-key')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24


def hash_password(password: str) -> str:
    """Hash password using bcrypt."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
    except Exception:
        return False


def create_jwt_token(user: User) -> str:
    """Create JWT token for user."""
    payload = {
        'user_id': user.id,
        'email': user.email,
        'sub': user.email,  # Add 'sub' claim for compatibility
        'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS),
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for auth operations."""
    try:
        path = event.get('rawPath', event.get('path', '/'))
        method = event.get('requestContext', {}).get('http', {}).get('method',
                           event.get('httpMethod', 'POST'))

        # Route handling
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
            'body': json.dumps({'error': 'Internal server error'})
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

        # Query database for user
        with get_db() as db:
            user = db.query(User).filter_by(email=email).first()

            if not user or not user.password_hash:
                return {
                    'statusCode': 401,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Invalid credentials'})
                }

            # Verify password
            if not verify_password(password, user.password_hash):
                return {
                    'statusCode': 401,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Invalid credentials'})
                }

            # Check if user is active
            if not user.is_active:
                return {
                    'statusCode': 403,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Account is disabled'})
                }

            # Create JWT token
            token = create_jwt_token(user)

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({
                    'token': token,
                    'user': {
                        'id': user.id,
                        'email': user.email
                    }
                })
            }

    except Exception as e:
        print(f"Error in login: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }


def register(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user registration."""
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

        # Basic email validation
        if '@' not in email or '.' not in email:
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Invalid email format'})
            }

        with get_db() as db:
            # Check if user already exists
            existing_user = db.query(User).filter_by(email=email).first()
            if existing_user:
                return {
                    'statusCode': 409,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'User already exists'})
                }

            # Hash password
            password_hash = hash_password(password)

            # Create new user
            new_user = User(
                email=email,
                password_hash=password_hash,
                is_active=True
            )
            db.add(new_user)
            db.commit()

            # Refresh to get ID
            db.refresh(new_user)

            # Create JWT token
            token = create_jwt_token(new_user)

            return {
                'statusCode': 201,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({
                    'token': token,
                    'user': {
                        'id': new_user.id,
                        'email': new_user.email
                    }
                })
            }

    except Exception as e:
        print(f"Error in register: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }
