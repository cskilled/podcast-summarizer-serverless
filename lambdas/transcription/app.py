import os
import json
import boto3
import psycopg2
from psycopg2.extras import RealDictCursor
from typing import Dict, Any
import uuid
import urllib.parse

# Configuration
s3_client = boto3.client('s3')
transcribe_client = boto3.client('transcribe')
TRANSCRIPT_BUCKET = os.environ.get('TRANSCRIPT_BUCKET', 'podcast-transcripts-1759145268')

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

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handle S3 event when audio file is uploaded.
    Triggers AWS Transcribe to convert audio to text.
    """
    try:
        # Parse S3 event
        for record in event['Records']:
            bucket_name = record['s3']['bucket']['name']
            object_key = urllib.parse.unquote_plus(record['s3']['object']['key'])

            print(f"Processing audio file: s3://{bucket_name}/{object_key}")

            # Extract episode_id from object key (format: podcast_id-episode_id.mp3)
            base_name = os.path.splitext(object_key)[0]
            parts = base_name.split('-')
            if len(parts) >= 2:
                episode_id = parts[-1]
                podcast_id = '-'.join(parts[:-1])
            else:
                print(f"Invalid object key format: {object_key}")
                continue

            # Generate unique job name for Transcribe
            job_name = f"episode-{episode_id}-{uuid.uuid4().hex[:8]}"

            # Start transcription job
            media_uri = f"s3://{bucket_name}/{object_key}"
            output_key = f"transcripts/{podcast_id}-{episode_id}.json"

            try:
                response = transcribe_client.start_transcription_job(
                    TranscriptionJobName=job_name,
                    Media={'MediaFileUri': media_uri},
                    MediaFormat='mp3',  # Assuming MP3, but Transcribe auto-detects
                    LanguageCode='en-US',  # Default to English
                    OutputBucketName=TRANSCRIPT_BUCKET,
                    OutputKey=output_key,
                    Settings={
                        'ShowSpeakerLabels': True,
                        'MaxSpeakerLabels': 4,  # Assume up to 4 speakers in podcast
                        'ShowAlternatives': False
                    }
                )

                print(f"Started transcription job: {job_name}")
                print(f"Output will be saved to: s3://{TRANSCRIPT_BUCKET}/{output_key}")

                # Update database status
                conn = get_db_connection()
                try:
                    with conn.cursor() as cur:
                        cur.execute("""
                            UPDATE episode_summaries
                            SET
                                status = 'TRANSCRIBING',
                                transcription_job_name = %s,
                                transcript_s3_key = %s,
                                updated_at = NOW()
                            WHERE episode_id = %s
                        """, (job_name, output_key, int(episode_id)))
                        conn.commit()
                        print(f"Updated episode {episode_id} status to TRANSCRIBING")
                finally:
                    conn.close()

            except transcribe_client.exceptions.ConflictException as e:
                print(f"Transcription job already exists: {e}")
                # Job might already be running, check status
                try:
                    job_status = transcribe_client.get_transcription_job(
                        TranscriptionJobName=job_name
                    )
                    print(f"Existing job status: {job_status['TranscriptionJob']['TranscriptionJobStatus']}")
                except Exception as status_error:
                    print(f"Could not get job status: {status_error}")

            except Exception as e:
                print(f"Error starting transcription: {e}")
                # Update status to FAILED
                conn = get_db_connection()
                try:
                    with conn.cursor() as cur:
                        cur.execute("""
                            UPDATE episode_summaries
                            SET
                                status = 'FAILED',
                                error_message = %s,
                                updated_at = NOW()
                            WHERE episode_id = %s
                        """, (f"Transcription failed: {str(e)}", int(episode_id)))
                        conn.commit()
                finally:
                    conn.close()

        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'Transcription job initiated'})
        }

    except Exception as e:
        print(f"Error processing S3 event: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }