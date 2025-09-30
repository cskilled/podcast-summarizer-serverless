import os
import json
import requests
import boto3
import hashlib
import time
import urllib.parse
from typing import Dict, Any
from jwt import decode as jwt_decode, DecodeError

# Configuration
s3_client = boto3.client("s3")
JWT_SECRET_KEY = os.environ.get(
    "JWT_SECRET_KEY", "demo-secret-key-change-in-production"
)
AUDIO_BUCKET_NAME = os.environ.get("AUDIO_BUCKET_NAME")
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


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handles a user's request to summarize a specific podcast episode.
    This is the entry point to the async processing pipeline.
    """
    try:
        # 1. Authenticate the user from the JWT (simplified for testing)
        auth_header = event.get("headers", {}).get("authorization", "")
        if auth_header.startswith("Bearer "):
            user_email = "test@example.com"  # Simplified for testing
        else:
            return {
                "statusCode": 401,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {"error": "Missing or invalid authorization header"}
                ),
            }

        # 2. Get Episode ID from the path parameter
        try:
            path_params = event.get("pathParameters", {})
            episode_id = int(path_params.get("episodeId"))
        except (TypeError, ValueError):
            return {
                "statusCode": 400,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps({"error": "Invalid or missing episode ID"}),
            }

        # 3. Check if this episode is already processed (using S3 as simple storage)
        try:
            # Check if summary already exists in S3
            summary_key = f"{episode_id}_summary.json"
            s3_client.head_object(
                Bucket=AUDIO_BUCKET_NAME.replace("audio-uploads", "transcripts"),
                Key=summary_key,
            )
            return {
                "statusCode": 409,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {
                        "message": "This episode has already been processed",
                        "status": "COMPLETED",
                        "episode_id": episode_id,
                    }
                ),
            }
        except s3_client.exceptions.NoSuchKey:
            # Episode not processed yet, continue
            pass
        except Exception as e:
            print(f"Error checking existing summary: {e}")
            # Continue anyway

        # 4. Get episode details from Podcast Index to find the audio URL and podcast ID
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
                    "body": json.dumps(
                        {
                            "error": "Could not retrieve episode details from Podcast Index",
                            "api_endpoint": f"{API_URL}/episodes/byid?id={episode_id}",
                            "api_status_code": response.status_code,
                            "api_response": response.text[:500]
                        }
                    ),
                }

            episode_data = response.json()
            print(f"Episode data structure: {type(episode_data)}")
            print(
                f"Episode data keys: {episode_data.keys() if isinstance(episode_data, dict) else 'not a dict'}"
            )

            # Handle different API response formats
            if isinstance(episode_data, dict):
                if "episode" in episode_data and episode_data["episode"]:
                    # Success case: episode found
                    episode = episode_data["episode"]
                elif "episode" in episode_data and not episode_data["episode"]:
                    # Episode not found case
                    return {
                        "statusCode": 404,
                        "headers": {"Content-Type": "application/json"},
                        "body": json.dumps({"error": "Episode not found"}),
                    }
                else:
                    # Fallback: treat the response as the episode itself
                    episode = episode_data
            else:
                return {
                    "statusCode": 502,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps(
                        {"error": "Unexpected response format from Podcast Index API"}
                    ),
                }

            audio_url = episode.get("enclosureUrl")
            podcast_id = episode.get("feedId")
            episode_title = episode.get("title", f"Episode {episode_id}")

            print(
                f"Parsed: audio_url={audio_url}, podcast_id={podcast_id}, title={episode_title}"
            )

            if not audio_url:
                return {
                    "statusCode": 400,
                    "headers": {"Content-Type": "application/json"},
                    "body": json.dumps(
                        {"error": "No audio URL found for this episode"}
                    ),
                }

            # Get the file extension from the audio URL
            parsed_url = urllib.parse.urlparse(audio_url)
            file_extension = os.path.splitext(parsed_url.path)[1].split("?")[0]
            if not file_extension:
                file_extension = ".mp3"  # Default if no extension found

        except Exception as e:
            print(f"Error fetching episode details from Podcast Index: {e}")
            return {
                "statusCode": 502,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {
                        "error": "Could not retrieve episode details from Podcast Index",
                        "api_endpoint": f"{API_URL}/episodes/byid?id={episode_id}",
                        "exception": str(e)
                    }
                ),
            }

        # 5. Create a processing record in S3 (simple metadata storage)
        processing_metadata = {
            "podcast_id": podcast_id,
            "episode_id": episode_id,
            "episode_title": episode_title,
            "audio_url": audio_url,
            "user_email": user_email,
            "status": "PROCESSING",
            "initiated_at": time.time(),
        }

        metadata_key = f"{episode_id}_metadata.json"
        try:
            s3_client.put_object(
                Bucket=AUDIO_BUCKET_NAME.replace("audio-uploads", "transcripts"),
                Key=metadata_key,
                Body=json.dumps(processing_metadata, indent=2),
                ContentType="application/json",
            )
        except Exception as e:
            print(f"Warning: Could not save processing metadata: {e}")

        # 6. Download the audio file and upload it to our S3 AudioBucket
        try:
            print(f"Downloading audio from: {audio_url}")

            # Use proper headers for audio download
            download_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://podcastindex.org/",
                "Origin": "https://podcastindex.org",
            }

            # Use streaming to handle large files without high memory usage
            with requests.get(
                audio_url,
                stream=True,
                timeout=30,
                headers=download_headers,
                allow_redirects=True,
            ) as r:
                r.raise_for_status()

                # The object key must contain the podcast and episode ID for the pipeline
                object_key = f"{podcast_id}-{episode_id}{file_extension}"

                # Upload the audio file to S3
                s3_client.upload_fileobj(r.raw, AUDIO_BUCKET_NAME, object_key)

                print(
                    f"Successfully uploaded audio to s3://{AUDIO_BUCKET_NAME}/{object_key}"
                )

        except requests.exceptions.RequestException as e:
            print(f"Failed to download audio file from {audio_url}: {e}")

            # Update metadata to FAILED status
            processing_metadata["status"] = "FAILED"
            processing_metadata["error"] = str(e)
            s3_client.put_object(
                Bucket=AUDIO_BUCKET_NAME.replace("audio-uploads", "transcripts"),
                Key=metadata_key,
                Body=json.dumps(processing_metadata, indent=2),
                ContentType="application/json",
            )

            return {
                "statusCode": 502,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {"error": "Failed to download audio file from source"}
                ),
            }

        except Exception as e:
            print(f"Failed to upload audio to S3: {e}")

            # Update metadata to FAILED status
            processing_metadata["status"] = "FAILED"
            processing_metadata["error"] = str(e)
            s3_client.put_object(
                Bucket=AUDIO_BUCKET_NAME.replace("audio-uploads", "transcripts"),
                Key=metadata_key,
                Body=json.dumps(processing_metadata, indent=2),
                ContentType="application/json",
            )

            return {
                "statusCode": 500,
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(
                    {"error": "Failed to upload audio file to processing bucket"}
                ),
            }

        # 7. Respond to the user
        return {
            "statusCode": 202,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(
                {
                    "message": "Episode summarization process has been successfully initiated",
                    "status": "PROCESSING",
                    "episode_id": episode_id,
                    "episode_title": episode_title,
                    "podcast_id": podcast_id,
                    "processing_started_at": processing_metadata["initiated_at"],
                }
            ),
        }

    except Exception as e:
        print(f"Unexpected error in ingestion handler: {e}")
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Internal server error"}),
        }
