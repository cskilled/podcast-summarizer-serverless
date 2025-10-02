import os
import json
import sys
import boto3
import time
from typing import Dict, Any, List
import urllib.parse

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import get_db, EpisodeSummary, Category, EpisodeSummaryCategory

# Configuration
s3_client = boto3.client('s3')
bedrock_region = os.environ.get('BEDROCK_REGION', 'us-west-2')
bedrock_model_id = os.environ.get('BEDROCK_MODEL_ID', 'amazon.nova-micro-v1:0')
bedrock_client = boto3.client('bedrock-runtime', region_name=bedrock_region)

# Categories for classification
PODCAST_CATEGORIES = [
    "Technology", "Business", "Health", "Education", "Comedy",
    "True Crime", "News", "Sports", "Science", "History",
    "Arts", "Society & Culture", "Personal Development", "Gaming",
    "Music", "Fiction", "Religion & Spirituality", "Food",
    "Travel", "Parenting"
]

def get_transcript_from_s3(bucket: str, key: str) -> str:
    """Download and parse transcript from S3."""
    try:
        response = s3_client.get_object(Bucket=bucket, Key=key)
        transcript_data = json.loads(response['Body'].read())

        # AWS Transcribe format has 'results' -> 'transcripts'
        if 'results' in transcript_data and 'transcripts' in transcript_data['results']:
            # Extract the full transcript text
            transcript_text = transcript_data['results']['transcripts'][0]['transcript']
            return transcript_text
        else:
            # Fallback for different format
            return json.dumps(transcript_data)
    except Exception as e:
        print(f"Error getting transcript from S3: {e}")
        raise

def summarize_with_bedrock(transcript: str) -> Dict[str, str]:
    """Use AWS Bedrock to summarize the transcript and categorize it."""

    # Prepare the prompt for Claude
    prompt = f"""You are an AI assistant that creates concise, informative podcast summaries.

Given the following podcast transcript, please:
1. Create a comprehensive summary (200-300 words) covering the main topics, key insights, and important takeaways
2. Identify the most appropriate category from this list: {', '.join(PODCAST_CATEGORIES)}

Transcript:
{transcript[:8000]}  # Limiting to avoid token limits

Please provide your response in the following JSON format:
{{
    "summary": "Your detailed summary here",
    "category": "The most appropriate category from the list"
}}"""

    try:
        # Call AI model via Bedrock (Claude Haiku format)
        response = bedrock_client.invoke_model(
            modelId=bedrock_model_id,
            contentType='application/json',
            accept='application/json',
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 1000,
                "temperature": 0.3,
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            })
        )

        response_body = json.loads(response['body'].read())

        # Parse Claude response
        content = response_body.get('content', [{}])[0].get('text', '{}')
        result = json.loads(content)

        # Validate category
        if result.get('category') not in PODCAST_CATEGORIES:
            result['category'] = 'Technology'  # Default fallback

        return result

    except Exception as e:
        print(f"Error with Bedrock summarization: {e}")
        # Return a basic summary on error
        return {
            "summary": "Unable to generate summary due to processing error.",
            "category": "Technology"
        }

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Handle S3 event when transcript is uploaded.
    Summarizes the transcript and updates the database.
    """
    try:
        # Parse S3 event
        for record in event['Records']:
            bucket_name = record['s3']['bucket']['name']
            object_key = urllib.parse.unquote_plus(record['s3']['object']['key'])

            print(f"Processing transcript: s3://{bucket_name}/{object_key}")

            # Extract episode_id from object key (format: transcripts/podcast_id-episode_id.json)
            if not object_key.startswith('transcripts/'):
                print(f"Invalid object key format (must start with transcripts/): {object_key}")
                continue

            # Remove 'transcripts/' prefix and '.json' suffix
            filename = object_key.replace('transcripts/', '').replace('.json', '')

            # Split by '-' to get podcast_id and episode_id
            parts = filename.split('-')
            if len(parts) >= 2:
                episode_id = parts[-1]  # Last part is episode ID
                podcast_id = '-'.join(parts[:-1])  # Everything else is podcast ID
            else:
                print(f"Invalid object key format: {object_key}")
                continue

            try:
                # Get transcript from S3
                transcript = get_transcript_from_s3(bucket_name, object_key)

                if not transcript:
                    raise Exception("Empty transcript received")

                print(f"Transcript length: {len(transcript)} characters")

                # Summarize with Bedrock
                result = summarize_with_bedrock(transcript)
                summary = result.get('summary', 'No summary available')
                category = result.get('category', 'Technology')

                print(f"Generated summary for episode {episode_id}, category: {category}")

                # Update or create database record with summary (optional - may fail for large IDs)
                try:
                    with get_db() as db:
                        episode_summary = db.query(EpisodeSummary).filter_by(
                            podcast_index_episode_id=int(episode_id)
                        ).first()

                        if episode_summary:
                            # Update existing record
                            episode_summary.status = 'COMPLETED'
                            episode_summary.summary = summary
                            episode_summary.transcript_text = transcript[:5000]  # Store first 5000 chars
                        else:
                            # Create new record
                            episode_summary = EpisodeSummary(
                                podcast_index_episode_id=int(episode_id),
                                status='COMPLETED',
                                summary=summary,
                                transcript_text=transcript[:5000]
                            )
                            db.add(episode_summary)
                            db.flush()  # Get the ID

                        # Look up category by name
                        category_obj = db.query(Category).filter_by(name=category).first()

                        if category_obj:
                            # Check if category relationship already exists
                            existing_category = db.query(EpisodeSummaryCategory).filter_by(
                                episode_summary_id=episode_summary.id,
                                category_id=category_obj.id
                            ).first()

                            if not existing_category:
                                # Create category relationship
                                episode_category = EpisodeSummaryCategory(
                                    episode_summary_id=episode_summary.id,
                                    category_id=category_obj.id
                                )
                                db.add(episode_category)
                                print(f"Added category relationship: {category}")
                        else:
                            print(f"Warning: Category '{category}' not found in database")

                        db.commit()
                        print(f"Saved episode {episode_id} with summary and category: {category}")

                except Exception as db_error:
                    print(f"Error: Could not save to database: {db_error}")
                    import traceback
                    traceback.print_exc()
                    raise  # Fail the Lambda if DB save fails

                print(f"✅ Successfully saved summary for episode {episode_id} to database")

            except Exception as e:
                print(f"Error processing transcript for episode {episode_id}: {e}")
                import traceback
                traceback.print_exc()

                # Update status to FAILED
                with get_db() as db:
                    episode_summary = db.query(EpisodeSummary).filter_by(
                        podcast_index_episode_id=int(episode_id)
                    ).first()

                    if episode_summary:
                        episode_summary.status = 'FAILED'
                        episode_summary.error_message = f"Summarization failed: {str(e)}"

        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'Summarization completed'})
        }

    except Exception as e:
        print(f"Error processing S3 event: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }