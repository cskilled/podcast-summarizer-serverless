import json
import os
import sys
import jwt
import hashlib
import secrets
import base64
from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import get_db, User

JWT_SECRET = os.environ.get("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRATION_MINUTES = 60


def hash_password(password: str) -> str:
    """Hash password using SHA256."""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash."""
    return hash_password(password) == password_hash


def generate_refresh_token() -> str:
    """Generate a secure random refresh token."""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("utf-8")


def hash_token(token: str) -> str:
    """Hash a token for secure storage."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_tokens(user_id: str, email: str) -> Tuple[str, str]:
    """Create both access and refresh tokens."""
    # Create short-lived access token
    access_payload = {
        "sub": email,
        "user_id": user_id,
        "type": "access",
        "exp": datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRATION_MINUTES),
        "iat": datetime.utcnow(),
    }
    access_token = jwt.encode(access_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

    # Create long-lived refresh token
    refresh_token = generate_refresh_token()

    return access_token, refresh_token


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for auth operations."""
    try:
        path = event.get("rawPath", "/")
        method = event.get("requestContext", {}).get("http", {}).get("method", "POST")

        # Route handling - simplified to just login and register
        if path.endswith("/auth/login") and method == "POST":
            return login(event)
        elif path.endswith("/auth/register") and method == "POST":
            return register(event)
        else:
            return {
                "statusCode": 404,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Not found"}),
            }
    except Exception as e:
        print(f"Error in lambda_handler: {str(e)}")
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Internal server error"}),
        }


def login(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user login."""
    try:
        body = json.loads(event.get("body", "{}"))
        email = body.get("email", "").lower().strip()
        password = body.get("password", "")

        if not email or not password:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Email and password are required"}),
            }

        with get_db() as db:
            # Get user from database
            user = db.query(User).filter_by(email=email).first()

            if not user or not verify_password(password, user.password_hash):
                return {
                    "statusCode": 401,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Invalid credentials"}),
                }

            # Create access token
            access_token, _ = create_tokens(str(user.id), user.email)

            return {
                "statusCode": 200,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({
                    "access_token": access_token,
                    "token_type": "Bearer",
                    "expires_in": ACCESS_TOKEN_EXPIRATION_MINUTES * 60,
                    "user": {"user_id": str(user.id), "email": user.email}
                })
            }

    except Exception as e:
        print(f"Error in login: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Internal server error"}),
        }


def register(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user registration."""
    try:
        body = json.loads(event.get("body", "{}"))
        email = body.get("email", "").lower().strip()
        password = body.get("password", "")

        if not email or not password:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Email and password are required"}),
            }

        if len(password) < 6:
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Password must be at least 6 characters"}),
            }

        with get_db() as db:
            # Check if user exists
            existing_user = db.query(User).filter_by(email=email).first()
            if existing_user:
                return {
                    "statusCode": 409,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "User already exists"}),
                }

            # Create new user
            password_hash = hash_password(password)
            user = User(email=email, password_hash=password_hash)
            db.add(user)
            db.flush()  # Get the ID without committing

            # Create access token
            access_token, _ = create_tokens(str(user.id), user.email)

            return {
                "statusCode": 201,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({
                    "access_token": access_token,
                    "token_type": "Bearer",
                    "expires_in": ACCESS_TOKEN_EXPIRATION_MINUTES * 60,
                    "user": {"user_id": str(user.id), "email": user.email}
                })
            }

    except Exception as e:
        print(f"Error in register: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Internal server error"}),
        }
