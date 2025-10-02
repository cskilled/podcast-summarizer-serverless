# Podcast Summarizer Serverless

A complete serverless application that automatically processes podcast episodes with AI-powered transcription and summarization. Built with AWS Lambda, RDS PostgreSQL, and Claude 3.5 Sonnet.

## ✨ Features

- 🎙️ **Podcast Discovery** - Search and browse 4M+ podcasts via Podcast Index API
- 🤖 **AI Summaries** - Automatic episode summarization using Claude 3.5 Sonnet
- 📝 **Smart Transcription** - AWS Transcribe with intelligent fallback to episode descriptions
- 👤 **User Management** - JWT authentication, favorites, subscriptions, and preferences
- 📊 **Categorization** - Automatic episode categorization across 20+ categories
- 🎯 **Personalized Recommendations** - Based on user preferences and listening history
- ⚡ **Fast Processing** - Complete summary generation in ~15 seconds
- 🔐 **Secure** - VPC-isolated database, encrypted storage, JWT tokens

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────┐
│                  AWS Cloud                       │
├─────────────────────────────────────────────────┤
│  API Gateway (HTTP API)                         │
│    └── 20+ REST endpoints                       │
│                                                  │
│  Lambda Functions (8)                           │
│  ├── Auth (JWT + bcrypt)                        │
│  ├── Podcast Search (Podcast Index)             │
│  ├── Ingestion (Audio download)                 │
│  ├── Transcription (Transcribe/Fallback)        │
│  ├── Summarization (Claude 3.5 Sonnet)          │
│  ├── User Subscriptions (Favorites, etc.)       │
│  ├── Categories (Browse & filter)               │
│  └── DB Init (Schema + seeding)                 │
│                                                  │
│  VPC (10.0.0.0/16)                              │
│  ├── Private Subnets → Lambda + RDS            │
│  ├── Public Subnets → NAT Gateway              │
│  └── Security Groups → Firewall rules          │
│                                                  │
│  RDS PostgreSQL                                 │
│  ├── Users & authentication                    │
│  ├── Episode summaries & transcripts           │
│  ├── Subscriptions & favorites                 │
│  └── Categories & preferences                  │
│                                                  │
│  S3 Buckets (2)                                 │
│  ├── Audio storage (triggers transcription)    │
│  └── Transcript storage (triggers summary)     │
└─────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- AWS Account ([Sign up](https://aws.amazon.com/))
- AWS CLI ([Install](https://aws.amazon.com/cli/))
- AWS SAM CLI ([Install](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html))
- Podcast Index API Key ([Get free key](https://api.podcastindex.org/))

### Deploy in 3 Steps

```bash
# 1. Configure credentials
cp .env.example .env
nano .env  # Add your AWS credentials and API keys

# 2. Deploy (10-15 minutes first time)
chmod +x deploy.sh
./deploy.sh

# 3. Enable Claude in AWS Console (30 seconds)
# Visit: https://console.aws.amazon.com/bedrock/
# Enable: Claude 3.5 Sonnet v2
```

**That's it!** Your API is live. See [DEPLOYMENT.md](DEPLOYMENT.md) for detailed instructions.

## 📋 API Endpoints

Base URL: `https://{api-id}.execute-api.us-west-2.amazonaws.com/prod`

### 🔐 Authentication

```bash
# Register
POST /auth/register
{"email": "user@example.com", "password": "password123"}

# Login
POST /auth/login
{"email": "user@example.com", "password": "password123"}
```

### 🎙️ Podcast Discovery

```bash
# Search podcasts
GET /podcasts/search?q=javascript&limit=10

# Trending podcasts
GET /podcasts/trending?limit=20

# Podcast details with summaries
GET /podcasts/{podcastId}

# Episode listing with summary_info
GET /podcasts/{podcastId}/episodes

# Recent episodes
GET /episodes/recent?limit=10
```

### 🤖 Episode Summarization

```bash
# Create summary
POST /episodes/{episodeId}/summary

# Get summary (includes AI-generated summary, categories, topics)
GET /episodes/{episodeId}/summary

# Response includes:
# - summary: AI-generated 200-300 word summary
# - categories: Auto-assigned categories
# - status: PENDING → TRANSCRIBING → COMPLETED
# - transcript: First 5000 chars
```

### 👤 User Features (Requires Auth)

```bash
# Manage subscriptions
GET /users/me/subscriptions
POST /users/me/subscriptions {"podcast_id": 123}
DELETE /users/me/subscriptions/{podcastId}

# Manage favorites
GET /users/me/favorites
POST /users/me/favorites/{episodeId}
DELETE /users/me/favorites/{episodeId}

# Category preferences
GET /users/me/categories
POST /users/me/categories {"category_id": 1}
DELETE /users/me/categories/{categoryId}

# Personalized recommendations
GET /users/me/recommendations
```

### 📚 Categories

```bash
# List all categories
GET /categories

# Returns 20+ categories: Technology, Business, Health, Comedy,
# True Crime, News, Sports, Science, History, Arts, etc.
```

## 🔄 Processing Flow

```
1. User → POST /episodes/{id}/summary
         ↓
2. Ingestion Lambda → Downloads audio → Uploads to S3
         ↓
3. S3 Event → Triggers Transcription Lambda
         ↓
4. Transcription: Try AWS Transcribe
   ├─ Success → Full audio transcription
   └─ Fail → Use episode description (fallback)
         ↓
5. S3 Event → Triggers Summarization Lambda
         ↓
6. Claude 3.5 Sonnet → Generates summary + categories
         ↓
7. Database → Saves summary + Status: COMPLETED
         ↓
8. User → GET /episodes/{id}/summary → Returns AI summary
```

**Total time: ~15 seconds** (with description fallback)

## 🗄️ Database Schema

### Core Tables

- **users** - Authentication, JWT tokens
- **podcasts** - Podcast metadata, image URLs
- **episode_summaries** - AI summaries, transcripts, categories
- **categories** - 20+ podcast categories
- **user_subscriptions** - Podcast subscriptions per user
- **favorite_episodes** - User's favorite episodes
- **user_category_preferences** - Category preferences
- **episode_summary_categories** - Episode-category mappings

## 💻 Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Setup local database
docker-compose up -d postgres

# Run migrations
alembic upgrade head

# Test Lambda locally
sam local invoke PodcastSearchLambda -e events/search.json
```

## 🔧 Configuration

All configuration via `.env` file:

```bash
# AWS Credentials
AWS_ACCESS_KEY_ID=your_key
AWS_SECRET_ACCESS_KEY=your_secret
AWS_DEFAULT_REGION=us-west-2

# Podcast Index API (free from podcastindex.org)
PODCAST_INDEX_API_KEY=your_key
PODCAST_INDEX_API_SECRET=your_secret

# Application Secrets
JWT_SECRET_KEY=random-32-char-string
DATABASE_MASTER_PASSWORD=secure-password

# Deployment
ENVIRONMENT=prod
STACK_NAME=podcast-summarizer-prod
```

## 💰 Cost Estimate

**First 12 months (Free Tier):**
- RDS db.t3.micro: ~$15-20/month
- NAT Gateway: ~$35/month
- Lambda: Free (< 1M requests)
- S3: Free (< 5GB)
- **Total: ~$50-55/month**

**Per Episode:**
- Transcribe: $0.024/min (or FREE with description fallback)
- Claude summary: ~$0.01
- Lambda + S3: < $0.001

## 🛠️ Troubleshooting

### Summaries show "Unable to generate summary"
→ Enable Claude 3.5 Sonnet in Bedrock console

### Episode status stuck at "TRANSCRIBING"
→ Normal! Using description fallback (no Transcribe needed)
→ Check CloudWatch logs: `/aws/lambda/podcast-summarizer-prod-summarization`

### Authentication errors
→ Verify JWT_SECRET_KEY matches in all Lambda functions

### Database connection errors
→ Check VPC security groups allow Lambda → RDS on port 5432

## 🔒 Security

- ✅ VPC isolation for database
- ✅ Private subnets for Lambda functions
- ✅ Security groups with least privilege
- ✅ JWT tokens with bcrypt password hashing
- ✅ Environment variables for secrets
- ✅ S3 private access only
- ✅ RDS encryption at rest
- ✅ CloudWatch logging enabled

## 📚 Documentation

- [DEPLOYMENT.md](DEPLOYMENT.md) - Complete deployment guide
- [.env.example](.env.example) - Environment variable template
- [deploy.sh](deploy.sh) - Automated deployment script
- CloudWatch Logs - `/aws/lambda/podcast-summarizer-prod-*`

## 🎯 Use Cases

- **Podcast Discovery Apps** - Add AI summaries to your app
- **Content Curation** - Automatically categorize & summarize content
- **Learning Platforms** - Quick episode insights for students
- **Hackathon Projects** - Complete serverless AI demo
- **Portfolio Projects** - Showcase AWS + AI skills

## 🏆 Tech Stack

- **Compute**: AWS Lambda (Python 3.11)
- **Database**: RDS PostgreSQL 14
- **Storage**: S3
- **AI**: Claude 3.5 Sonnet (Bedrock)
- **Transcription**: AWS Transcribe (with fallback)
- **API**: API Gateway HTTP API
- **Infrastructure**: AWS SAM
- **Networking**: VPC, NAT Gateway
- **Auth**: JWT + bcrypt

## 📄 License

MIT License - see [LICENSE](LICENSE) for details

## 🙏 Credits

- [Podcast Index](https://podcastindex.org/) - Podcast metadata API
- [Anthropic](https://anthropic.com/) - Claude 3.5 Sonnet AI
- [AWS](https://aws.amazon.com/) - Serverless infrastructure

## 📞 Support

- 📖 Read [DEPLOYMENT.md](DEPLOYMENT.md) for detailed setup
- 🐛 Check [GitHub Issues](../../issues)
- 📊 Review CloudWatch logs for debugging
- 💬 Open a discussion for questions

---

**Built for hackathons, portfolios, and production use** 🚀
