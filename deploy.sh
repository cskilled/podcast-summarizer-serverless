#!/bin/bash

# Podcast Summarizer Serverless - Deployment Script
# This script builds and deploys the entire infrastructure to AWS

set -e

echo "🚀 Podcast Summarizer Serverless - Deployment Script"
echo "======================================================"
echo ""

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if .env file exists
if [ ! -f .env ]; then
    echo -e "${RED}❌ Error: .env file not found!${NC}"
    echo "Please create a .env file based on .env.example"
    echo ""
    echo "Steps:"
    echo "  1. cp .env.example .env"
    echo "  2. Edit .env with your actual values"
    echo ""
    exit 1
fi

# Load environment variables from .env
echo -e "${YELLOW}📦 Loading environment variables from .env...${NC}"
set -a  # automatically export all variables
source .env
set +a

# Validate required variables
REQUIRED_VARS=(
    "PODCAST_INDEX_API_KEY"
    "PODCAST_INDEX_API_SECRET"
    "JWT_SECRET_KEY"
    "DATABASE_MASTER_PASSWORD"
    "ENVIRONMENT"
    "AWS_REGION"
    "STACK_NAME"
)

for var in "${REQUIRED_VARS[@]}"; do
    if [ -z "${!var}" ]; then
        echo -e "${RED}❌ Error: $var is not set in .env${NC}"
        exit 1
    fi
done

echo -e "${GREEN}✓ All required environment variables are set${NC}"
echo ""

REGION="$AWS_REGION"

# Display deployment configuration
echo -e "${YELLOW}📋 Deployment Configuration:${NC}"
echo "  Stack Name: $STACK_NAME"
echo "  Region: $REGION"
echo "  Environment: $ENVIRONMENT"
echo ""

# Validate password length
if [ ${#DATABASE_MASTER_PASSWORD} -lt 8 ]; then
    echo -e "${RED}Error: Database password must be at least 8 characters${NC}"
    exit 1
fi

# Validate JWT secret length
if [ ${#JWT_SECRET_KEY} -lt 16 ]; then
    echo -e "${YELLOW}Warning: JWT secret key should be at least 32 characters for production${NC}"
fi

# Ask for confirmation
read -p "Do you want to proceed with deployment? (yes/no): " -r
echo
if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
    echo -e "${YELLOW}Deployment cancelled.${NC}"
    exit 0
fi

echo -e "${GREEN}Step 1: Building SAM application...${NC}"
sam build

if [ $? -ne 0 ]; then
    echo -e "${RED}Build failed!${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}Step 2: Deploying to AWS (this may take 10-15 minutes)...${NC}"
echo "  Stack Name: $STACK_NAME"
echo "  Region: $REGION"
echo "  Environment: $ENVIRONMENT"
echo ""

sam deploy \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --parameter-overrides \
    "PodcastIndexApiKey=$PODCAST_INDEX_API_KEY" \
    "PodcastIndexApiSecret=$PODCAST_INDEX_API_SECRET" \
    "JwtSecretKey=$JWT_SECRET_KEY" \
    "DatabaseMasterPassword=$DATABASE_MASTER_PASSWORD" \
    "Environment=$ENVIRONMENT" \
  --no-confirm-changeset

if [ $? -ne 0 ]; then
    echo -e "${RED}Deployment failed!${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}Step 3: Retrieving deployment outputs...${NC}"

# Get API URL
API_URL=$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" \
  --output text)

# Get Database Endpoint
DB_ENDPOINT=$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='DatabaseEndpoint'].OutputValue" \
  --output text)

echo ""
echo -e "${GREEN}✅ Deployment Complete!${NC}"
echo "======================================================"
echo ""
echo "📝 Deployment Information:"
echo "  API URL: $API_URL"
echo "  Database Endpoint: $DB_ENDPOINT"
echo "  Region: $REGION"
echo "  Environment: $ENVIRONMENT"
echo ""
echo -e "${GREEN}🎉 Your Podcast Summarizer is ready!${NC}"
echo ""
echo -e "${YELLOW}⚠️  Important Next Steps:${NC}"
echo ""
echo "  1️⃣  Enable Bedrock Models (REQUIRED for AI summaries):"
echo "     • Visit: https://console.aws.amazon.com/bedrock/"
echo "     • Go to 'Model access' in left sidebar"
echo "     • Click 'Manage model access'"
echo "     • Enable 'Claude 3.5 Sonnet v2'"
echo ""
echo "  2️⃣  Enable AWS Transcribe (OPTIONAL - for audio transcription):"
echo "     • Visit: https://console.aws.amazon.com/transcribe/"
echo "     • Select region: $REGION"
echo "     • Click 'Get Started' to enable the service"
echo "     • Note: Without Transcribe, system uses episode descriptions"
echo ""
echo "  3️⃣  Test the API:"
echo "     curl ${API_URL}/podcasts/trending"
echo ""
echo "  4️⃣  Register a user:"
echo "     curl -X POST ${API_URL}/auth/register \\"
echo "       -H \"Content-Type: application/json\" \\"
echo "       -d '{\"email\":\"test@example.com\",\"password\":\"Test123!\"}'"
echo ""
echo "  5️⃣  Create a summary:"
echo "     curl -X POST ${API_URL}/episodes/<EPISODE_ID>/summary"
echo ""
echo "📚 For more information, see DEPLOYMENT.md"
echo ""
