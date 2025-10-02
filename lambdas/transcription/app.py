import os
import json
import boto3
import sys
import uuid
import urllib.parse
from typing import Dict, Any

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import get_db, EpisodeSummary

# AWS Clients
s3_client = boto3.client('s3')
transcribe_client = boto3.client('transcribe')

# Environment variables
TRANSCRIPT_BUCKET = os.environ.get('TRANSCRIPT_BUCKET_NAME', 'podcast-transcripts-1759145268')


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handle S3 event when audio file is uploaded.
    Tries AWS Transcribe first, falls back to episode description if not available.
    """
    try:
        # Parse S3 event
        for record in event['Records']:
            bucket_name = record['s3']['bucket']['name']
            object_key = urllib.parse.unquote_plus(record['s3']['object']['key'])

            print(f"Processing audio file: s3://{bucket_name}/{object_key}")

            # Extract episode_id from object key (format: audio/podcast_id-episode_id.mp3)
            # Remove 'audio/' prefix if present
            filename = object_key.replace('audio/', '')
            base_name = os.path.splitext(filename)[0]
            parts = base_name.split('-')
            if len(parts) >= 2:
                episode_id = parts[-1]
                podcast_id = '-'.join(parts[:-1])
            else:
                print(f"Invalid object key format: {object_key}")
                continue

            # Convert episode_id to int
            try:
                episode_id_int = int(episode_id)
            except ValueError:
                print(f"Invalid episode_id: {episode_id}")
                continue

            # Generate unique job name for Transcribe
            job_name = f"episode-{episode_id}-{uuid.uuid4().hex[:8]}"

            # Output key for transcript
            output_key = f"transcripts/{podcast_id}-{episode_id}.json"

            try:
                # Update database status to TRANSCRIBING
                with get_db() as db:
                    episode_summary = db.query(EpisodeSummary).filter_by(
                        podcast_index_episode_id=episode_id_int
                    ).first()

                    if episode_summary:
                        episode_summary.status = 'TRANSCRIBING'
                        episode_summary.transcription_job_name = job_name
                        episode_summary.s3_transcript_key = output_key
                        db.commit()
                        print(f"Updated episode {episode_id} status to TRANSCRIBING")

                # Try AWS Transcribe first
                try:
                    media_uri = f"s3://{bucket_name}/{object_key}"

                    response = transcribe_client.start_transcription_job(
                        TranscriptionJobName=job_name,
                        Media={'MediaFileUri': media_uri},
                        MediaFormat='mp3',
                        LanguageCode='en-US',
                        OutputBucketName=TRANSCRIPT_BUCKET,
                        OutputKey=output_key,
                        Settings={
                            'ShowSpeakerLabels': True,
                            'MaxSpeakerLabels': 4,
                            'ShowAlternatives': False
                        }
                    )

                    print(f"✅ Started AWS Transcribe job: {job_name}")
                    print(f"Output will be saved to: s3://{TRANSCRIPT_BUCKET}/{output_key}")

                    # AWS Transcribe started successfully - it will handle the rest
                    continue

                except Exception as transcribe_error:
                    error_message = str(transcribe_error)
                    print(f"AWS Transcribe not available: {error_message}")

                    # Check if it's a subscription error
                    if 'SubscriptionRequiredException' in error_message or 'subscription' in error_message.lower():
                        print("Falling back to episode description/title...")

                        # Fall back to episode description/title
                        with get_db() as db:
                            episode_summary = db.query(EpisodeSummary).filter_by(
                                podcast_index_episode_id=episode_id_int
                            ).first()

                            if not episode_summary:
                                print(f"Error: Episode {episode_id} not found in database")
                                continue

                            # Use description if available, otherwise use title
                            transcript_text = episode_summary.description or episode_summary.title or "No content available"

                            print(f"Using episode {'description' if episode_summary.description else 'title'} as transcript")
                            print(f"Transcript length: {len(transcript_text)} characters")

                        # Create AWS Transcribe-compatible JSON format
                        transcript_json = {
                            "jobName": f"description-fallback-{episode_id}",
                            "accountId": "fallback",
                            "status": "COMPLETED",
                            "results": {
                                "transcripts": [
                                    {
                                        "transcript": transcript_text
                                    }
                                ],
                                "items": []
                            }
                        }

                        # Upload transcript to S3 (this will trigger summarization)
                        s3_client.put_object(
                            Bucket=TRANSCRIPT_BUCKET,
                            Key=output_key,
                            Body=json.dumps(transcript_json),
                            ContentType='application/json'
                        )

                        print(f"✅ Uploaded fallback transcript to: s3://{TRANSCRIPT_BUCKET}/{output_key}")
                    else:
                        # Different error - re-raise
                        raise transcribe_error

            except Exception as e:
                print(f"Error during transcription: {e}")
                import traceback
                traceback.print_exc()

                # Update status to FAILED
                with get_db() as db:
                    episode_summary = db.query(EpisodeSummary).filter_by(
                        podcast_index_episode_id=episode_id_int
                    ).first()

                    if episode_summary:
                        episode_summary.status = 'FAILED'
                        episode_summary.error_message = f"Transcription failed: {str(e)}"
                        db.commit()

        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'Transcription job initiated'})
        }

    except Exception as e:
        print(f"Error processing S3 event: {e}")
        import traceback
        traceback.print_exc()
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }
