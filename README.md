# Podcast Summarizer Serverless

A serverless application that automatically transcribes and summarizes podcast episodes using AWS services and AI.

## Overview

This application provides a complete pipeline for podcast processing:

1. **Audio Ingestion** - Downloads podcast audio files from various sources
2. **Transcription** - Converts audio to text using AWS Transcribe
3. **AI Summarization** - Generates summaries using Amazon Bedrock (Claude 3.5 Sonnet)
4. **API Access** - REST API for searching podcasts, managing subscriptions, and retrieving summaries

## Architecture

### AWS Services Used

- **AWS Lambda** - Serverless compute for all processing
- **Amazon API Gateway** - HTTP API endpoints
- **AWS Transcribe** - Speech-to-text conversion
- **Amazon Bedrock** - AI-powered summarization with Claude
- **Amazon S3** - Storage for audio files and transcripts
- **Amazon RDS (PostgreSQL)** - Database for summaries and user data
- **Amazon VPC** - Network isolation for database access

### Lambda Functions

| Function | Purpose |
|----------|---------|
| `podcast-search` | Search and browse podcasts from Podcast Index API |
| `ingestion` | Download podcast audio and initiate processing |
| `transcription` | Trigger AWS Transcribe jobs for audio files |
| `summarization` | Generate AI summaries using Bedrock |
| `auth` | User authentication with JWT tokens |
| `user-subscriptions` | Manage podcast subscriptions and favorites |
| `categories` | Podcast category management |
| `docs` | API documentation endpoints |
| `db-init` | Database initialization and migrations |

## Prerequisites

- AWS Account with appropriate permissions
- AWS CLI configured
- AWS SAM CLI installed
- Python 3.11+
- PostgreSQL database (RDS)
- Podcast Index API credentials ([Get them here](https://podcastindex.org/))

## Environment Variables

The following environment variables are required:

```bash
# Podcast Index API
PODCAST_INDEX_API_KEY=your_api_key
PODCAST_INDEX_API_SECRET=your_api_secret

# Database
DB_HOST=your-db-host.rds.amazonaws.com
DB_NAME=podcastdb
DB_USER=podcastadmin
DB_PASSWORD=your_secure_password

# Authentication
JWT_SECRET_KEY=your_jwt_secret

# S3 Buckets
AUDIO_BUCKET_NAME=podcast-audio-uploads-{random}
TRANSCRIPT_BUCKET=podcast-transcripts-{random}
```

## Deployment

### 1. Build the application

```bash
sam build
```

### 2. Deploy to AWS

```bash
sam deploy --guided
```

Follow the prompts and provide:
- Stack name: `podcast-summarizer-serverless`
- AWS Region: `us-west-2` (or your preferred region)
- Podcast Index API credentials
- Database connection details

### 3. Configure S3 Event Notifications

After deployment, configure S3 event notifications to trigger Lambda functions:

**Audio Bucket → Transcription Lambda:**
```bash
aws s3api put-bucket-notification-configuration \
  --bucket podcast-audio-uploads-{random} \
  --notification-configuration file://events/audio-bucket-notification.json
```

**Transcript Bucket → Summarization Lambda:**
```bash
aws s3api put-bucket-notification-configuration \
  --bucket podcast-transcripts-{random} \
  --notification-configuration file://events/transcript-bucket-notification.json
```

### 4. Initialize the Database

```bash
aws lambda invoke \
  --function-name podcast-summarizer-serverless-db-init \
  --region us-west-2 \
  response.json
```

## API Endpoints

Base URL: `https://{api-id}.execute-api.{region}.amazonaws.com/prod`

### Authentication

```bash
# Register
POST /auth/register
{
  "email": "user@example.com",
  "password": "password123"
}

# Login
POST /auth/login
{
  "email": "user@example.com",
  "password": "password123"
}
```

### Podcast Search

```bash
# Search podcasts
GET /podcasts/search?q=javascript

# Get trending podcasts
GET /podcasts/trending

# Get podcast details
GET /podcasts/{podcastId}

# Get podcast episodes
GET /podcasts/{podcastId}/episodes
```

### Episode Summarization

```bash
# Initiate summarization (POST)
POST /episodes/{episodeId}/summary
Authorization: Bearer {token}

# Get summary status/result (GET)
GET /episodes/{episodeId}/summary
Authorization: Bearer {token}
```

### User Subscriptions

```bash
# Subscribe to podcast
POST /users/me/subscriptions
{
  "podcast_id": 12345
}

# List subscriptions
GET /users/me/subscriptions

# Unsubscribe
DELETE /users/me/subscriptions/{podcastId}
```

## Processing Pipeline

1. **User initiates summarization** via POST request with episode ID
2. **Ingestion Lambda** downloads audio from podcast source
3. **Audio uploaded to S3** triggers Transcription Lambda
4. **AWS Transcribe** converts audio to text (5-10 minutes for typical episode)
5. **Transcript uploaded to S3** triggers Summarization Lambda
6. **Bedrock Claude** generates AI summary and categorizes episode
7. **Summary saved** to database and S3
8. **User retrieves summary** via GET request

## Database Schema

### Tables

- `users` - User accounts and authentication
- `episode_summaries` - Generated summaries and transcripts
- `user_subscriptions` - Podcast subscriptions per user
- `favorite_episodes` - User's favorite episodes
- `categories` - Podcast categories

### Migrations

Database migrations are managed with Alembic:

```bash
# Create new migration
alembic revision -m "description"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Local Development

### Setup

```bash
# Install dependencies
pip install -r lambdas/requirements.txt

# Set environment variables
cp .env.example .env
# Edit .env with your credentials

# Initialize database
python init_db.py
```

### Testing Lambda Functions Locally

```bash
# Test podcast search
sam local invoke PodcastSearchLambda -e events/search_podcasts.json

# Test ingestion
sam local invoke IngestionLambda -e events/create_summary.json
```

## Troubleshooting

### Audio Download Fails (403 Forbidden)

Some podcast CDNs block requests without proper headers. The ingestion Lambda uses browser-like headers to avoid this.

### Transcription Not Triggering

Check S3 event notification configuration and Lambda permissions.

### Summarization Fails

- Verify Bedrock model access (`anthropic.claude-3-5-sonnet-20241022-v2:0`)
- Check Lambda has `bedrock:InvokeModel` permission
- Ensure database credentials are correct

### Summary Shows "PROCESSING" Forever

The ingestion Lambda GET endpoint reads from S3. Ensure the summarization Lambda is saving the summary file to S3 after completion.

## Cost Estimates

Approximate costs per episode (US East):

- AWS Transcribe: $0.024 per minute (~$0.72 for 30-min episode)
- Bedrock Claude: ~$0.02 per summary
- Lambda: ~$0.0001 per invocation
- S3 Storage: Minimal (<$0.01 per episode)
- **Total: ~$0.75 per episode**

## Security Considerations

- All database connections use VPC and security groups
- JWT tokens for API authentication
- API keys stored as environment variables
- Database credentials never exposed in code
- S3 buckets use private access only

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## License

MIT License - See LICENSE file for details

## Credits

- [Podcast Index](https://podcastindex.org/) for podcast metadata API
- Amazon Web Services for serverless infrastructure
- Anthropic Claude for AI summarization

## Support

For issues and questions:
- Open an issue on GitHub
- Check existing documentation
- Review CloudWatch logs for debugging