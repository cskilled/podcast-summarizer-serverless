import os
import json
import requests
import boto3
import hashlib
import time
import urllib.parse
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Dict, Any
from jwt import decode as jwt_decode, DecodeError

# Configuration
s3_client = boto3.client('s3')
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "demo-secret-key-change-in-production")
AUDIO_BUCKET_NAME = os.environ.get("AUDIO_BUCKET_NAME")
PODCAST_INDEX_API_KEY = os.environ.get("PODCAST_INDEX_API_KEY")
PODCAST_INDEX_API_SECRET = os.environ.get("PODCAST_INDEX_API_SECRET")
API_URL = "https://api.podcastindex.org/api/1.0"

# Database configuration
DB_HOST = os.environ.get('DB_HOST', 'bedrockwsdbinstance.chuow2w8yox8.us-west-2.rds.amazonaws.com')
DB_NAME = os.environ.get('DB_NAME', 'postgres')
DB_USER = os.environ.get('DB_USER', 'postgres')
DB_PASSWORD = os.environ.get('DB_PASSWORD')
DB_PORT = os.environ.get('DB_PORT', '5432')

def get_db_connection():
    """Create a database connection."""
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        port=DB_PORT,
        cursor_factory=RealDictCursor
    )

def create_podcast_index_headers() -> Dict[str, str]:
    """Create authentication headers for Podcast Index API."""
    epoch_time = str(int(time.time()))
    auth_string = PODCAST_INDEX_API_KEY + PODCAST_INDEX_API_SECRET + epoch_time
    auth_hash = hashlib.sha1(auth_string.encode()).hexdigest()

    return {
        "X-Auth-Date": epoch_time,
        "X-Auth-Key": PODCAST_INDEX_API_KEY,
        "Authorization": auth_hash,
        "User-Agent": "PodcastSummarizer/1.0"
    }

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Episode summary handler.
    GET /episodes/{id}/summary - Get existing summary or status
    POST /episodes/{id}/summary - Create/trigger episode summarization
    """
    try:
        # Get HTTP method and path
        method = event.get('requestContext', {}).get('http', {}).get('method', 'GET')

        # 1. Authenticate the user
        headers = event.get('headers', {})
        auth_header = headers.get('authorization') or headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return {
                'statusCode': 401,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Missing or invalid authorization header'})
            }

        # Extract user ID from JWT (simplified for demo)
        user_id = 1  # In production, decode JWT to get actual user_id

        # 2. Get Episode ID from path parameter
        try:
            path_params = event.get('pathParameters', {})
            episode_id = int(path_params.get('episodeId'))
        except (TypeError, ValueError):
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Invalid or missing episode ID'})
            }

        # Route to appropriate handler
        if method == 'GET':
            return get_episode_summary(episode_id)
        elif method == 'POST':
            return create_episode_summary(episode_id, user_id)
        else:
            return {
                'statusCode': 405,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Method not allowed'})
            }

    except Exception as e:
        print(f"Unexpected error: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_episode_summary(episode_id: int) -> Dict[str, Any]:
    """Get episode summary or status."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT status, summary, category, created_at, error_message
                    FROM episode_summaries
                    WHERE podcast_index_episode_id = %s
                """, (episode_id,))
                result = cur.fetchone()

                if not result:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({
                            'error': 'Episode summary not found',
                            'episode_id': episode_id,
                            'message': 'Use POST to create a summary for this episode'
                        })
                    }

                response_data = {
                    'episode_id': episode_id,
                    'status': result['status'],
                    'created_at': result['created_at'].isoformat() if result['created_at'] else None
                }

                if result['status'] == 'COMPLETED':
                    response_data.update({
                        'summary': result['summary'],
                        'category': result['category']
                    })
                elif result['status'] == 'FAILED':
                    response_data['error_message'] = result['error_message']

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps(response_data)
                }
        finally:
            conn.close()

    except Exception as e:
        print(f"Error getting episode summary: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Failed to retrieve episode summary'})
        }

def create_episode_summary(episode_id: int, user_id: int) -> Dict[str, Any]:
    """Create/trigger episode summarization."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                # Check if episode is already processed or processing
                cur.execute("""
                    SELECT status, summary, created_at
                    FROM episode_summaries
                    WHERE podcast_index_episode_id = %s
                """, (episode_id,))
                existing = cur.fetchone()

                if existing:
                    if existing['status'] == 'COMPLETED':
                        return {
                            'statusCode': 200,
                            'headers': {'Content-Type': 'application/json'},
                            'body': json.dumps({
                                'message': 'Episode already summarized',
                                'status': 'COMPLETED',
                                'episode_id': episode_id,
                                'summary': existing['summary'],
                                'completed_at': existing['created_at'].isoformat()
                            })
                        }
                    elif existing['status'] == 'PROCESSING':
                        return {
                            'statusCode': 202,
                            'headers': {'Content-Type': 'application/json'},
                            'body': json.dumps({
                                'message': 'Episode is currently being processed',
                                'status': 'PROCESSING',
                                'episode_id': episode_id,
                                'started_at': existing['created_at'].isoformat()
                            })
                        }

                # Get episode details from Podcast Index
                headers = create_podcast_index_headers()
                response = requests.get(
                    f"{API_URL}/episodes/byid",
                    params={'id': episode_id},
                    headers=headers,
                    timeout=10
                )

                if response.status_code != 200:
                    print(f"Podcast Index API error: status={response.status_code}, response={response.text}")
                    return {
                        'statusCode': 502,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Could not retrieve episode details'})
                    }

                episode_data = response.json()
                episode = episode_data.get('episode', episode_data)

                print(f"Episode data from Podcast Index: {episode}")

                if not episode or not episode.get('enclosureUrl'):
                    print(f"Episode not found or missing audio URL: episode={episode}")
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Episode not found or no audio URL'})
                    }

                audio_url = episode['enclosureUrl']
                podcast_id = episode.get('feedId')
                episode_title = episode.get('title', f'Episode {episode_id}')

                # Create processing record in database
                cur.execute("""
                    INSERT INTO episode_summaries
                    (podcast_index_episode_id, podcast_id, title, audio_url, status, created_at)
                    VALUES (%s, %s, %s, %s, 'PROCESSING', NOW())
                    RETURNING id
                """, (episode_id, podcast_id, episode_title, audio_url))
                conn.commit()

                # Asynchronously download audio to S3 (this will trigger the pipeline)
                try:
                    file_extension = '.mp3'  # Default
                    parsed_url = urllib.parse.urlparse(audio_url)
                    ext = os.path.splitext(parsed_url.path)[1].split('?')[0]
                    if ext:
                        file_extension = ext

                    # Check file size
                    head_response = requests.head(audio_url, timeout=10, allow_redirects=True)
                    content_length = head_response.headers.get('Content-Length')
                    if content_length and int(content_length) > 100_000_000:  # 100MB limit
                        raise Exception(f"Audio file too large: {content_length} bytes")

                    # Stream download to S3
                    download_response = requests.get(audio_url, stream=True, timeout=30, allow_redirects=True)
                    download_response.raise_for_status()

                    object_key = f"{podcast_id}-{episode_id}{file_extension}"
                    s3_client.upload_fileobj(download_response.raw, AUDIO_BUCKET_NAME, object_key)

                    print(f"Successfully uploaded audio to s3://{AUDIO_BUCKET_NAME}/{object_key}")

                except Exception as e:
                    print(f"Error uploading audio: {e}")
                    # Update status to FAILED
                    cur.execute("""
                        UPDATE episode_summaries
                        SET status = 'FAILED', error_message = %s
                        WHERE podcast_index_episode_id = %s
                    """, (str(e), episode_id))
                    conn.commit()

                    return {
                        'statusCode': 500,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Failed to process audio file'})
                    }

                # Return immediately with processing status
                return {
                    'statusCode': 202,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'message': 'Episode summarization initiated successfully',
                        'status': 'PROCESSING',
                        'episode_id': episode_id,
                        'episode_title': episode_title,
                        'podcast_id': podcast_id
                    })
                }

        finally:
            conn.close()

    except Exception as e:
        print(f"Error creating episode summary: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Failed to create episode summary'})
        }