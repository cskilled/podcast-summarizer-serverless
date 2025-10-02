# Podcast Summarizer - Deployment Guide

## Prerequisites

Before deploying, ensure you have:

1. **AWS Account** with appropriate permissions
   - Sign up at: https://aws.amazon.com/
   - Free tier available for first 12 months

2. **AWS CLI** installed and configured
   - Install: https://aws.amazon.com/cli/
   - Configure: `aws configure` (or use .env file)

3. **AWS SAM CLI** installed
   - Installation: https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html
   - Verify: `sam --version`

4. **Podcast Index API Credentials**
   - Get free API key: https://api.podcastindex.org/

## Quick Start (5 minutes)

### 1. Get AWS Credentials

**Option A: Using AWS CLI (Recommended)**
```bash
aws configure
# Enter your AWS Access Key ID
# Enter your AWS Secret Access Key
# Enter default region: us-west-2
# Enter default output format: json
```

**Option B: Using .env file**
Get your credentials from AWS Console:
1. Go to: https://console.aws.amazon.com/iam/
2. Click: Users → Your Username → Security Credentials
3. Create Access Key → Download credentials
4. Add to `.env` file (next step)

### 2. Clone and Setup

```bash
cd podcast-summarizer-serverless

# Copy environment template
cp .env.example .env

# Edit .env with your values
nano .env  # or use your preferred editor
```

### 3. Configure Environment Variables

Edit `.env` with your actual values:

```bash
# AWS Credentials (if not using aws configure)
AWS_ACCESS_KEY_ID=your_access_key_here
AWS_SECRET_ACCESS_KEY=your_secret_access_key_here
AWS_DEFAULT_REGION=us-west-2

# AWS Session Token (Optional - only for temporary credentials)
AWS_SESSION_TOKEN=

# Podcast Index API (get from https://api.podcastindex.org/)
PODCAST_INDEX_API_KEY=your_key_here
PODCAST_INDEX_API_SECRET=your_secret_here

# JWT Secret Key (generate random 32+ character string)
JWT_SECRET_KEY=your-super-secret-jwt-key-change-in-production

# Database password (min 8 characters, use strong password)
DATABASE_MASTER_PASSWORD=YourSecurePassword123!

# Deployment settings
ENVIRONMENT=prod
AWS_REGION=us-west-2
STACK_NAME=podcast-summarizer-prod
```

### 3. Deploy

```bash
# Make deploy script executable
chmod +x deploy.sh

# Run deployment (takes ~10-15 minutes on first deploy)
./deploy.sh
```

The script will:
- ✅ Validate environment variables
- ✅ Build SAM application
- ✅ Deploy all infrastructure to AWS
- ✅ Create VPC, RDS database, Lambda functions, API Gateway
- ✅ Display API endpoint URL

## Post-Deployment Setup (Required)

After deployment completes, you **MUST** enable AWS services:

### 1. Enable AWS Bedrock (REQUIRED) ⚠️

**AI summaries will NOT work without this step!**

1. Visit: https://console.aws.amazon.com/bedrock/
2. Select your region (us-west-2 by default)
3. Click "Model access" in left sidebar
4. Click "Manage model access" or "Enable specific models"
5. Find and enable:
   - **Claude 3.5 Sonnet v2** (Recommended)
   - OR **Claude 3 Haiku** (Cheaper alternative)
6. Fill out the form (Company name, use case, etc.):
   - **Company**: Your name or "Personal Project"
   - **Website**: Your GitHub or "N/A"
   - **Industry**: Technology / Software Development
   - **Users**: Internal employees
   - **Use case**: "Educational hackathon project for podcast summarization using AI"
7. Submit - **Access is usually granted instantly**

### 2. Enable AWS Transcribe (OPTIONAL)

**Without Transcribe: System uses episode descriptions (works fine!)**
**With Transcribe: Full audio transcription ($0.024/min after free tier)**

1. Visit: https://console.aws.amazon.com/transcribe/
2. Select your region (us-west-2)
3. Click "Get Started" or similar button
4. Accept terms of service

**Free Tier**: 60 minutes/month for first 12 months

## What Gets Deployed

### Infrastructure Components

```
┌─────────────────────────────────────────────────┐
│                  AWS Cloud                       │
├─────────────────────────────────────────────────┤
│  VPC (10.0.0.0/16)                              │
│  ├── Public Subnets (NAT Gateway)               │
│  ├── Private Subnets (Lambdas)                  │
│  └── Security Groups                            │
│                                                  │
│  RDS PostgreSQL Database (Private)              │
│  ├── Auto-backup enabled                        │
│  ├── Categories seeded automatically            │
│  └── Multi-AZ for production                    │
│                                                  │
│  8 Lambda Functions                             │
│  ├── Auth (JWT authentication)                  │
│  ├── Podcast Search (Podcast Index API)         │
│  ├── Ingestion (Audio download)                 │
│  ├── Transcription (AWS Transcribe/Fallback)    │
│  ├── Summarization (Claude 3.5 Sonnet)          │
│  ├── User Subscriptions (Favorites, etc.)       │
│  ├── Categories (Browse by category)            │
│  └── DB Init (One-time database setup)          │
│                                                  │
│  API Gateway (HTTP API)                         │
│  └── All endpoints under /prod/                 │
│                                                  │
│  S3 Buckets (2)                                 │
│  ├── Audio Storage                              │
│  └── Transcript Storage                         │
└─────────────────────────────────────────────────┘
```

### Cost Estimate

**First 12 months (Free Tier):**
- RDS: ~$15-20/month (db.t3.micro)
- Lambda: Free (< 1M requests/month)
- S3: Free (< 5GB)
- NAT Gateway: ~$35/month
- **Total: ~$50-55/month**

**After Free Tier:**
- Add ~$5-10/month for Lambda & S3
- Transcribe: $0.024/minute (only when used)
- Bedrock Claude: ~$0.01 per summary

## Testing Your Deployment

### 1. Check API Health

```bash
# Get your API URL from deployment output
API_URL="https://xxxxx.execute-api.us-west-2.amazonaws.com/prod"

# Test trending podcasts
curl $API_URL/podcasts/trending
```

### 2. Register a User

```bash
curl -X POST $API_URL/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"Test123!"}'
```

Response:
```json
{
  "token": "eyJhbGci...",
  "user": {
    "id": 1,
    "email": "test@example.com"
  }
}
```

### 3. Create Your First Summary

```bash
# Search for a podcast
curl "$API_URL/podcasts/search?q=bbc+news" | jq '.feeds[0].id'

# Get episodes
curl "$API_URL/podcasts/PODCAST_ID/episodes" | jq '.items[0].id'

# Create summary
curl -X POST "$API_URL/episodes/EPISODE_ID/summary"

# Check status (repeat until status=COMPLETED)
curl "$API_URL/episodes/EPISODE_ID/summary"
```

### 4. Get Categories

```bash
curl $API_URL/categories
```

## Complete API Reference

### Authentication Endpoints
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login existing user

### Podcast Discovery
- `GET /podcasts/search?q={query}` - Search podcasts
- `GET /podcasts/trending` - Get trending podcasts
- `GET /podcasts/{id}` - Get podcast details
- `GET /podcasts/{id}/episodes` - Get podcast episodes
- `GET /episodes/recent` - Get recent episodes
- `GET /episodes/{id}` - Get episode details

### Summarization
- `POST /episodes/{id}/summary` - Create episode summary
- `GET /episodes/{id}/summary` - Get episode summary

### Categories
- `GET /categories` - List all categories

### User Management (Requires Auth)
- `GET /users/me/subscriptions` - List subscriptions
- `POST /users/me/subscriptions` - Subscribe to podcast
- `DELETE /users/me/subscriptions/{podcastId}` - Unsubscribe
- `GET /users/me/favorites` - List favorite episodes
- `POST /users/me/favorites/{episodeId}` - Add to favorites
- `DELETE /users/me/favorites/{episodeId}` - Remove from favorites
- `GET /users/me/categories` - Get preferred categories
- `POST /users/me/categories` - Add category preference
- `DELETE /users/me/categories/{categoryId}` - Remove preference
- `GET /users/me/recommendations` - Get personalized recommendations

## Updating Your Deployment

To deploy code changes:

```bash
./deploy.sh
```

Updates take ~2-3 minutes (much faster than initial deployment).

## Troubleshooting

### "No changes to deploy" Error

```bash
# Force rebuild
sam build --use-container
./deploy.sh
```

### Database Connection Errors

Check security groups allow Lambda → RDS on port 5432:
```bash
aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=*Lambda*" \
  --query 'SecurityGroups[].GroupId'
```

### Summaries Return "Unable to generate summary"

1. Check Bedrock model access is enabled
2. Check CloudWatch logs:
```bash
aws logs tail /aws/lambda/podcast-summarizer-prod-summarization \
  --follow --region us-west-2
```

### Lambda Timeout Errors

Increase timeout in `template.yaml`:
```yaml
Timeout: 300  # Increase to 600 for slow operations
```

## Cleanup / Delete Stack

To remove all resources:

```bash
aws cloudformation delete-stack \
  --stack-name podcast-summarizer-prod \
  --region us-west-2
```

**Warning**: This will delete:
- All Lambda functions
- RDS database (and all data)
- S3 buckets (and all stored audio/transcripts)
- VPC and networking

## Security Best Practices

1. **Rotate Secrets**: Change JWT_SECRET_KEY and DATABASE_PASSWORD regularly
2. **Enable MFA**: Enable on your AWS account
3. **VPC Endpoints**: Consider adding VPC endpoints for S3/Bedrock to reduce NAT costs
4. **CloudWatch Alarms**: Set up alarms for Lambda errors and RDS CPU
5. **API Rate Limiting**: Add API Gateway throttling for production

## Support

For issues:
1. Check CloudWatch Logs
2. Review deployment output
3. See README.md for architecture details

## Next Steps

- ✅ Set up CI/CD with GitHub Actions
- ✅ Add API documentation (Swagger/OpenAPI)
- ✅ Implement caching (ElastiCache)
- ✅ Add monitoring dashboard (CloudWatch)
- ✅ Set up custom domain name (Route 53)
