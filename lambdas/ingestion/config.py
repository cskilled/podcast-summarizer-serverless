"""
Centralized configuration management for the podcast summarizer application

Handles environment variables with validation, defaults, and type conversion.
"""

import os
from dataclasses import dataclass
from typing import Optional
import boto3


@dataclass
class DatabaseConfig:
    """Database configuration"""
    host: str
    port: int
    name: str
    user: str
    password: str

    @property
    def url(self) -> str:
        """Get SQLAlchemy database URL"""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"

    @property
    def psycopg2_params(self) -> dict:
        """Get psycopg2 connection parameters"""
        return {
            'host': self.host,
            'port': self.port,
            'database': self.name,
            'user': self.user,
            'password': self.password
        }


@dataclass
class AWSConfig:
    """AWS services configuration"""
    region: str
    audio_bucket: str
    transcript_bucket: str
    bedrock_model_id: str


@dataclass
class PodcastIndexConfig:
    """Podcast Index API configuration"""
    api_key: str
    api_secret: str
    api_url: str = "https://api.podcastindex.org/api/1.0"


@dataclass
class AuthConfig:
    """Authentication configuration"""
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60


class Config:
    """
    Main configuration class

    Usage:
        from config import get_config

        config = get_config()
        db_url = config.database.url
        api_key = config.podcast_index.api_key
    """

    def __init__(self):
        self.database = self._load_database_config()
        self.aws = self._load_aws_config()
        self.podcast_index = self._load_podcast_index_config()
        self.auth = self._load_auth_config()
        self.environment = os.environ.get('ENVIRONMENT', 'development')

    def _load_database_config(self) -> DatabaseConfig:
        """Load database configuration from environment"""
        return DatabaseConfig(
            host=self._get_required_env('DB_HOST'),
            port=int(os.environ.get('DB_PORT', '5432')),
            name=self._get_required_env('DB_NAME'),
            user=self._get_required_env('DB_USER'),
            password=self._get_required_env('DB_PASSWORD')
        )

    def _load_aws_config(self) -> AWSConfig:
        """Load AWS configuration from environment"""
        # AWS config is optional - only required for ingestion/transcription/summarization
        audio_bucket = os.environ.get('AUDIO_BUCKET_NAME', '')
        transcript_bucket = os.environ.get('TRANSCRIPT_BUCKET', '')
        return AWSConfig(
            region=os.environ.get('AWS_REGION', 'us-west-2'),
            audio_bucket=audio_bucket,
            transcript_bucket=transcript_bucket,
            bedrock_model_id=os.environ.get(
                'BEDROCK_MODEL_ID',
                'anthropic.claude-3-5-sonnet-20241022-v2:0'
            )
        )

    def _load_podcast_index_config(self) -> PodcastIndexConfig:
        """Load Podcast Index API configuration"""
        return PodcastIndexConfig(
            api_key=self._get_required_env('PODCAST_INDEX_API_KEY'),
            api_secret=self._get_required_env('PODCAST_INDEX_API_SECRET')
        )

    def _load_auth_config(self) -> AuthConfig:
        """Load authentication configuration"""
        return AuthConfig(
            jwt_secret_key=self._get_required_env('JWT_SECRET_KEY'),
            jwt_algorithm=os.environ.get('JWT_ALGORITHM', 'HS256'),
            access_token_expire_minutes=int(
                os.environ.get('JWT_EXPIRE_MINUTES', '60')
            )
        )

    @staticmethod
    def _get_required_env(key: str) -> str:
        """
        Get required environment variable

        Raises:
            ValueError: If environment variable is not set
        """
        value = os.environ.get(key)
        if value is None:
            raise ValueError(
                f"Required environment variable {key} is not set. "
                f"Please set it in your environment or .env file."
            )
        return value

    def validate(self) -> None:
        """
        Validate all configuration values

        Raises:
            ValueError: If configuration is invalid
        """
        # Validate database connection
        if self.database.port < 1 or self.database.port > 65535:
            raise ValueError(f"Invalid database port: {self.database.port}")

        # Validate AWS region
        if not self.aws.region:
            raise ValueError("AWS region cannot be empty")

        # Validate JWT secret
        if len(self.auth.jwt_secret_key) < 32:
            raise ValueError("JWT secret key must be at least 32 characters long")

    def to_dict(self) -> dict:
        """Export configuration as dictionary (excluding secrets)"""
        return {
            'environment': self.environment,
            'database': {
                'host': self.database.host,
                'port': self.database.port,
                'name': self.database.name,
                'user': self.database.user
            },
            'aws': {
                'region': self.aws.region,
                'audio_bucket': self.aws.audio_bucket,
                'transcript_bucket': self.aws.transcript_bucket,
                'bedrock_model_id': self.aws.bedrock_model_id
            },
            'podcast_index': {
                'api_url': self.podcast_index.api_url
            },
            'auth': {
                'jwt_algorithm': self.auth.jwt_algorithm,
                'access_token_expire_minutes': self.auth.access_token_expire_minutes
            }
        }


# Singleton instance
_config_instance: Optional[Config] = None


def get_config() -> Config:
    """
    Get configuration singleton

    Returns:
        Config: Configuration instance

    Usage:
        from config import get_config

        config = get_config()
        print(config.database.url)
    """
    global _config_instance
    if _config_instance is None:
        _config_instance = Config()
    return _config_instance


def reset_config():
    """Reset configuration singleton (useful for testing)"""
    global _config_instance
    _config_instance = None


# For backward compatibility, export common values
def get_database_url() -> str:
    """Get database URL"""
    return get_config().database.url


def get_s3_client():
    """Get configured S3 client"""
    config = get_config()
    return boto3.client('s3', region_name=config.aws.region)


def get_bedrock_client():
    """Get configured Bedrock Runtime client"""
    config = get_config()
    return boto3.client('bedrock-runtime', region_name=config.aws.region)


def get_transcribe_client():
    """Get configured Transcribe client"""
    config = get_config()
    return boto3.client('transcribe', region_name=config.aws.region)


if __name__ == '__main__':
    """Test configuration loading"""
    import json

    try:
        config = get_config()
        config.validate()

        print("✅ Configuration loaded successfully")
        print(json.dumps(config.to_dict(), indent=2))

    except ValueError as e:
        print(f"❌ Configuration error: {e}")
        exit(1)