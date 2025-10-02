import os
import json
import requests
import boto3
import hashlib
import time
import urllib.parse
import sys
from typing import Dict, Any
from datetime import datetime

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import get_db, EpisodeSummary, Podcast
from jwt import decode as jwt_decode

# AWS Clients
s3_client = boto3.client("s3")

# Environment variables
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "demo-secret-key-change-in-production")
AUDIO_BUCKET_NAME = os.environ.get("AUDIO_BUCKET_NAME", "podcast-audio-uploads-1759145268")
PODCAST_INDEX_API_KEY = os.environ.get("PODCAST_INDEX_API_KEY")
PODCAST_INDEX_API_SECRET = os.environ.get("PODCAST_INDEX_API_SECRET")
API_URL = "https://api.podcastindex.org/api/1.0"


def create_podcast_index_headers() -> Dict[str, str]:
    """Create authentication headers for Podcast Index API."""
    epoch_time = str(int(time.time()))
    auth_string = PODCAST_INDEX_API_KEY + PODCAST_INDEX_API_SECRET + epoch_time
    auth_hash = hashlib.sha1(auth_string.encode()).hexdigest()

    return {
        "X-Auth-Date": epoch_time,
        "X-Auth-Key": PODCAST_INDEX_API_KEY,
        "Authorization": auth_hash,
        "User-Agent": "PodcastSummarizer/1.0",
    }


def get_or_create_podcast(db, podcast_index_id: int, podcast_info: dict) -> Podcast:
    """Get or create podcast in database."""
    podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()

    if podcast:
        return podcast

    # Create new podcast
    podcast = Podcast(
        podcast_index_id=podcast_index_id,
        title=podcast_info.get('title', '')[:500],
        description=podcast_info.get('description', ''),
        author=podcast_info.get('author', '')[:255],
        image_url=podcast_info.get('image'),
        feed_url=podcast_info.get('url'),
        website_url=podcast_info.get('link')
    )
    db.add(podcast)
    db.flush()
    return podcast


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handles a user's request to summarize a specific podcast episode.
    Downloads audio, saves to S3, and creates DB record with PENDING status.
    """
    try:
        # 1. Authenticate the user (optional - can be public endpoint)
        auth_header = event.get("headers", {}).get("authorization", "")
        user_id = None
        if auth_header.startswith("Bearer "):
            try:
                token = auth_header.replace("Bearer ", "")
                payload = jwt_decode(token, JWT_SECRET_KEY, algorithms=['HS256'])
                user_email = payload.get('email') or payload.get('sub')
                # Get user_id from database if needed
            except:
                pass  # Anonymous requests allowed

        # 2. Get Episode ID from path parameter
        try:
            path_params = event.get("pathParameters", {})
            episode_id = int(path_params.get("episodeId"))
        except (TypeError, ValueError):
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Invalid or missing episode ID"}),
            }

        # 3. Check HTTP method
        http_method = event.get("requestContext", {}).get("http", {}).get("method", "POST")

        if http_method == "GET":
            # Get episode summary status from database
            with get_db() as db:
                episode_summary = db.query(EpisodeSummary).filter_by(
                    podcast_index_episode_id=episode_id
                ).first()

                if not episode_summary:
                    return {
                        "statusCode": 404,
                        "headers": {"Content-Type": "application/json"},
                        "body": json.dumps({"error": "Episode not found or not yet processed"}),
                    }

                return {
                    "statusCode": 200,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps(episode_summary.to_dict()),
                }

        # 4. Handle POST - Check if episode is already processed
        with get_db() as db:
            existing_episode = db.query(EpisodeSummary).filter_by(
                podcast_index_episode_id=episode_id
            ).first()

            if existing_episode and existing_episode.status == 'COMPLETED':
                return {
                    "statusCode": 409,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({
                        "message": "This episode has already been processed",
                        "status": "COMPLETED",
                        "episode_id": episode_id,
                        "summary": existing_episode.to_dict()
                    }),
                }
            elif existing_episode and existing_episode.status in ['PENDING', 'TRANSCRIBING', 'SUMMARIZING']:
                return {
                    "statusCode": 202,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({
                        "message": "Episode is already being processed",
                        "status": existing_episode.status,
                        "episode_id": episode_id,
                    }),
                }

        # 5. Get episode details from Podcast Index API
        try:
            headers = create_podcast_index_headers()
            response = requests.get(
                f"{API_URL}/episodes/byid",
                params={"id": episode_id},
                headers=headers,
                timeout=10,
            )

            if response.status_code != 200:
                return {
                    "statusCode": 502,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({
                        "error": "Could not retrieve episode details from Podcast Index",
                        "api_status_code": response.status_code
                    }),
                }

            episode_data = response.json()

            # Handle API response format
            if isinstance(episode_data, dict):
                if "episode" in episode_data and episode_data["episode"]:
                    episode = episode_data["episode"]
                elif "episode" in episode_data and not episode_data["episode"]:
                    return {
                        "statusCode": 404,
                        "headers": {"Content-Type": "application/json"},
                        "body": json.dumps({"error": "Episode not found"}),
                    }
                else:
                    episode = episode_data
            else:
                return {
                    "statusCode": 502,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "Unexpected response format from Podcast Index API"}),
                }

            audio_url = episode.get("enclosureUrl")
            podcast_index_id = episode.get("feedId")
            episode_title = episode.get("title", f"Episode {episode_id}")
            episode_description = episode.get("description", "")
            duration_seconds = episode.get("duration")
            published_timestamp = episode.get("datePublished")

            if not audio_url:
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps({"error": "No audio URL found for this episode"}),
                }

            # Get file extension
            parsed_url = urllib.parse.urlparse(audio_url)
            file_extension = os.path.splitext(parsed_url.path)[1].split("?")[0]
            if not file_extension:
                file_extension = ".mp3"

        except Exception as e:
            print(f"Error fetching episode details: {e}")
            return {
                "statusCode": 502,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({
                    "error": "Could not retrieve episode details",
                    "detail": str(e)
                }),
            }

        # 6. Get or create podcast in database
        try:
            # Fetch podcast info
            headers = create_podcast_index_headers()
            podcast_response = requests.get(
                f"{API_URL}/podcasts/byfeedid",
                params={"id": podcast_index_id},
                headers=headers,
                timeout=10
            )

            podcast_info = {}
            if podcast_response.status_code == 200:
                podcast_data = podcast_response.json()
                if podcast_data.get('status') == 'true' and podcast_data.get('feed'):
                    podcast_info = podcast_data['feed']

            with get_db() as db:
                podcast = get_or_create_podcast(db, podcast_index_id, podcast_info)

                # Create episode summary record with PENDING status
                episode_summary = EpisodeSummary(
                    podcast_id=podcast.id,
                    podcast_index_episode_id=episode_id,
                    title=episode_title,
                    description=episode_description,
                    audio_url=audio_url,
                    duration_seconds=duration_seconds,
                    published_date=datetime.fromtimestamp(published_timestamp) if published_timestamp else None,
                    status='PENDING',
                    user_id=user_id
                )
                db.add(episode_summary)
                db.commit()

                episode_db_id = episode_summary.id

        except Exception as e:
            print(f"Error creating database record: {e}")
            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({
                    "error": "Failed to create processing record",
                    "detail": str(e)
                }),
            }

        # 7. Download and upload audio to S3
        try:
            print(f"Downloading audio from: {audio_url}")

            download_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "*/*",
            }

            with requests.get(
                audio_url,
                stream=True,
                timeout=60,
                headers=download_headers,
                allow_redirects=True,
            ) as r:
                r.raise_for_status()

                # S3 object key format: audio/podcast_id-episode_id.extension
                object_key = f"audio/{podcast_index_id}-{episode_id}{file_extension}"

                # Upload to S3
                s3_client.upload_fileobj(r.raw, AUDIO_BUCKET_NAME, object_key)
                print(f"✅ Uploaded audio to s3://{AUDIO_BUCKET_NAME}/{object_key}")

                # Update DB record with S3 key
                with get_db() as db:
                    episode_summary = db.query(EpisodeSummary).filter_by(id=episode_db_id).first()
                    if episode_summary:
                        episode_summary.s3_audio_key = object_key
                        db.commit()

        except requests.exceptions.RequestException as e:
            print(f"Failed to download audio: {e}")

            # Update status to FAILED
            with get_db() as db:
                episode_summary = db.query(EpisodeSummary).filter_by(id=episode_db_id).first()
                if episode_summary:
                    episode_summary.status = 'FAILED'
                    episode_summary.error_message = f"Failed to download audio: {str(e)}"
                    db.commit()

            return {
                "statusCode": 502,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Failed to download audio file"}),
            }

        except Exception as e:
            print(f"Failed to upload to S3: {e}")

            # Update status to FAILED
            with get_db() as db:
                episode_summary = db.query(EpisodeSummary).filter_by(id=episode_db_id).first()
                if episode_summary:
                    episode_summary.status = 'FAILED'
                    episode_summary.error_message = f"Failed to upload audio: {str(e)}"
                    db.commit()

            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Failed to upload audio to S3"}),
            }

        # 8. Success response
        return {
            "statusCode": 202,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "message": "Episode processing initiated successfully",
                "status": "PENDING",
                "episode_id": episode_id,
                "episode_title": episode_title,
                "podcast_id": podcast_index_id,
            }),
        }

    except Exception as e:
        print(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Internal server error"}),
        }
