import json
from typing import Dict, Any

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Documentation endpoint for the Podcast Summarizer API."""
    try:
        path = event.get('rawPath', '/')
        method = event.get('requestContext', {}).get('http', {}).get('method', 'GET')

        print(f"DEBUG: path='{path}', method='{method}'")

        # Handle docs paths (normalize path - remove stage prefix if present)
        if path.endswith('/docs/redoc') and method == 'GET':
            return get_redoc_docs(event)
        elif path.endswith('/docs/openapi') and method == 'GET':
            return get_openapi_spec(event)
        elif path.endswith('/docs') and method == 'GET':
            # Redirect /docs to /docs/redoc
            return {
                'statusCode': 302,
                'headers': {'Location': './docs/redoc'},
                'body': ''
            }
        else:
            print(f"DEBUG: No match for path '{path}' with method '{method}'")
            return {
                'statusCode': 404,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': f'Documentation endpoint not found: {path}'})
            }
    except Exception as e:
        print(f"Error in docs lambda: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_openapi_spec(event=None) -> Dict[str, Any]:
    """Return OpenAPI 3.0 specification for the API."""

    # Dynamically determine API base URL from request
    if event:
        headers = event.get('headers', {})
        host = headers.get('host', 'hjtrv4juxe.execute-api.us-west-2.amazonaws.com')
        stage = event.get('rawPath', '/').split('/')[1] if event.get('rawPath', '').startswith('/') else 'prod'
        if stage in ['docs', 'auth', 'podcasts', 'episodes', 'users', 'categories']:  # These are paths, not stages
            stage = 'prod'
        base_url = f"https://{host}/{stage}"
    else:
        base_url = "https://hjtrv4juxe.execute-api.us-west-2.amazonaws.com"

    openapi_spec = {
        "openapi": "3.0.0",
        "info": {
            "title": "AI Podcast Summarizer API",
            "description": """
A production-ready serverless API that automatically transcribes and summarizes podcast episodes using AI.

## Features
- 🔍 **Podcast Discovery**: Search and browse trending podcasts via Podcast Index API
- 🔐 **User Authentication**: JWT-based auth with user registration and login
- 📚 **Personal Library**: Users can subscribe to their favorite podcasts
- 🎯 **Episode Processing**: On-demand transcription and AI summarization
- 🤖 **AI Summaries**: Powered by Claude 3.5 Sonnet v2 via Amazon Bedrock
- 📊 **Database Integration**: PostgreSQL/Aurora for queryable content
- 🎨 **Personalization**: Set category preferences for tailored content
- 🚀 **Smart Recommendations**: AI-powered episode suggestions based on preferences
- ⚡ **Serverless**: Auto-scaling, pay-per-use architecture

## Authentication
Protected endpoints require a JWT Bearer token obtained from `/auth/login`. Access tokens are valid for 60 minutes. Include the token in the Authorization header:
```
Authorization: Bearer <your_jwt_token>
```

## Pagination
List endpoints support pagination with the following query parameters:
- `page`: Page number (default: 1)
- `limit`: Results per page (default: 10, max: 100)
""",
            "version": "1.0.0",
            "contact": {
                "name": "API Support",
                "email": "support@example.com"
            }
        },
        "servers": [
            {
                "url": base_url,
                "description": "Production API Server"
            }
        ],
        "tags": [
            {"name": "Authentication", "description": "User authentication and authorization"},
            {"name": "Podcasts", "description": "Podcast discovery and browsing"},
            {"name": "Episodes", "description": "Episode management and discovery"},
            {"name": "Categories", "description": "Content categorization"},
            {"name": "Processing", "description": "AI-powered transcription and summarization"},
            {"name": "User Features", "description": "Personal library and preferences"},
            {"name": "Recommendations", "description": "Personalized content suggestions"}
        ],
        "paths": {
            # Authentication Endpoints
            "/auth/register": {
                "post": {
                    "summary": "Register new user",
                    "description": "Create a new user account",
                    "tags": ["Authentication"],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["email", "password"],
                                    "properties": {
                                        "email": {"type": "string", "format": "email"},
                                        "password": {"type": "string", "minLength": 6}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {
                            "description": "User created successfully",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "access_token": {"type": "string"},
                                            "token_type": {"type": "string", "example": "Bearer"},
                                            "expires_in": {"type": "integer", "description": "Token expiration in seconds (3600 for 60 minutes)"},
                                            "user": {
                                                "type": "object",
                                                "properties": {
                                                    "user_id": {"type": "string"},
                                                    "email": {"type": "string"}
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },
            "/auth/login": {
                "post": {
                    "summary": "User login",
                    "description": "Authenticate and receive JWT token",
                    "tags": ["Authentication"],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["email", "password"],
                                    "properties": {
                                        "email": {"type": "string", "format": "email"},
                                        "password": {"type": "string"}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Login successful",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "access_token": {"type": "string"},
                                            "token_type": {"type": "string", "example": "Bearer"},
                                            "expires_in": {"type": "integer", "description": "Token expiration in seconds (3600 for 60 minutes)"},
                                            "user": {
                                                "type": "object",
                                                "properties": {
                                                    "user_id": {"type": "string"},
                                                    "email": {"type": "string"}
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },

            # Podcast Endpoints
            "/podcasts/search": {
                "get": {
                    "summary": "Search podcasts",
                    "description": "Search for podcasts by term",
                    "tags": ["Podcasts"],
                    "parameters": [
                        {
                            "name": "q",
                            "in": "query",
                            "required": True,
                            "description": "Search query",
                            "schema": {"type": "string"}
                        },
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 10, "maximum": 100}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Search results"}
                    }
                }
            },
            "/podcasts/trending": {
                "get": {
                    "summary": "Get trending podcasts",
                    "description": "Retrieve currently trending podcasts",
                    "tags": ["Podcasts"],
                    "parameters": [
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 10, "maximum": 100}
                        },
                        {
                            "name": "category",
                            "in": "query",
                            "description": "Filter by category",
                            "schema": {"type": "string"}
                        },
                        {
                            "name": "since",
                            "in": "query",
                            "description": "Unix timestamp",
                            "schema": {"type": "integer"}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Trending podcasts"}
                    }
                }
            },
            "/podcasts/{id}": {
                "get": {
                    "summary": "Get podcast details",
                    "description": "Get detailed information about a podcast",
                    "tags": ["Podcasts"],
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Podcast details"}
                    }
                }
            },
            "/podcasts/{id}/episodes": {
                "get": {
                    "summary": "Get podcast episodes",
                    "description": "List episodes for a specific podcast",
                    "tags": ["Podcasts"],
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"}
                        },
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 20, "maximum": 100}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Episode list"}
                    }
                }
            },

            # Episode Endpoints
            "/episodes/{id}": {
                "get": {
                    "summary": "Get episode details",
                    "description": "Get detailed information about an episode",
                    "tags": ["Episodes"],
                    "parameters": [
                        {
                            "name": "id",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string"}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Episode details"}
                    }
                }
            },
            "/episodes/recent": {
                "get": {
                    "summary": "Get recent episodes",
                    "description": "Get the most recently published episodes across all podcasts",
                    "tags": ["Episodes"],
                    "parameters": [
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 10, "maximum": 100}
                        },
                        {
                            "name": "excludeString",
                            "in": "query",
                            "description": "Exclude episodes containing this string",
                            "schema": {"type": "string"}
                        },
                        {
                            "name": "before",
                            "in": "query",
                            "description": "Unix timestamp to get episodes before",
                            "schema": {"type": "integer"}
                        },
                        {
                            "name": "fulltext",
                            "in": "query",
                            "description": "Include full description",
                            "schema": {"type": "string", "default": "false"}
                        }
                    ],
                    "responses": {
                        "200": {"description": "Recent episodes"}
                    }
                }
            },
            "/episodes/{episodeId}/summarize": {
                "post": {
                    "summary": "Request summarization",
                    "description": "Start AI summarization of an episode (requires auth)",
                    "tags": ["Processing"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "episodeId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"}
                        }
                    ],
                    "responses": {
                        "202": {
                            "description": "Processing started",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "message": {"type": "string"},
                                            "status": {"type": "string"},
                                            "episode_id": {"type": "integer"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },

            # Categories
            "/categories": {
                "get": {
                    "summary": "List all categories",
                    "description": "Get all available podcast categories",
                    "tags": ["Categories"],
                    "responses": {
                        "200": {
                            "description": "Category list",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "categories": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "id": {"type": "integer"},
                                                        "name": {"type": "string"},
                                                        "description": {"type": "string"},
                                                        "episode_count": {"type": "integer"}
                                                    }
                                                }
                                            },
                                            "total_count": {"type": "integer"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            },

            # User Features
            "/users/me/subscriptions": {
                "get": {
                    "summary": "List subscriptions",
                    "description": "Get user's podcast subscriptions (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 20, "maximum": 100}
                        }
                    ],
                    "responses": {
                        "200": {"description": "User subscriptions"}
                    }
                },
                "post": {
                    "summary": "Subscribe to podcast",
                    "description": "Subscribe to a podcast (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["podcast_id"],
                                    "properties": {
                                        "podcast_id": {"type": "integer"}
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "201": {"description": "Subscribed successfully"}
                    }
                }
            },
            "/users/me/subscriptions/{podcastId}": {
                "delete": {
                    "summary": "Unsubscribe",
                    "description": "Unsubscribe from a podcast (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "podcastId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"}
                        }
                    ],
                    "responses": {
                        "204": {"description": "Unsubscribed successfully"}
                    }
                }
            },
            "/users/me/subscriptions/{podcastId}/episodes": {
                "get": {
                    "summary": "List episodes with summaries",
                    "description": "Get episodes for a subscribed podcast with AI summaries if available (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "podcastId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"},
                            "description": "Podcast Index ID"
                        },
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 10, "maximum": 100}
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "Episodes with summaries",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "episodes": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "id": {"type": "integer"},
                                                        "title": {"type": "string"},
                                                        "description": {"type": "string"},
                                                        "datePublished": {"type": "integer"},
                                                        "duration": {"type": "integer"},
                                                        "enclosureUrl": {"type": "string"},
                                                        "has_summary": {"type": "boolean", "description": "Whether AI summary is available"},
                                                        "summary": {"type": "string", "nullable": True, "description": "AI-generated summary if available"},
                                                        "key_topics": {"type": "array", "items": {"type": "string"}},
                                                        "categories": {"type": "array", "items": {"type": "string"}},
                                                        "transcript_url": {"type": "string", "nullable": True},
                                                        "summary_created_at": {"type": "string", "format": "date-time", "nullable": True}
                                                    }
                                                }
                                            },
                                            "count": {"type": "integer"},
                                            "total_count": {"type": "integer"}
                                        }
                                    }
                                }
                            }
                        },
                        "403": {"description": "Not subscribed to this podcast"}
                    }
                }
            },
            "/users/me/subscriptions/{podcastId}/episodes/{episodeId}": {
                "get": {
                    "summary": "Get episode with summary",
                    "description": "Get a specific episode with AI summary if available (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "podcastId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"},
                            "description": "Podcast Index ID"
                        },
                        {
                            "name": "episodeId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"},
                            "description": "Episode ID"
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "Episode details with summary",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "id": {"type": "integer"},
                                            "title": {"type": "string"},
                                            "description": {"type": "string"},
                                            "datePublished": {"type": "integer"},
                                            "duration": {"type": "integer"},
                                            "enclosureUrl": {"type": "string"},
                                            "image": {"type": "string"},
                                            "has_summary": {"type": "boolean", "description": "Whether AI summary is available"},
                                            "summary": {"type": "string", "nullable": True, "description": "AI-generated summary if available"},
                                            "key_topics": {"type": "array", "items": {"type": "string"}},
                                            "categories": {"type": "array", "items": {"type": "string"}},
                                            "transcript_url": {"type": "string", "nullable": True},
                                            "audio_url": {"type": "string", "nullable": True},
                                            "summary_created_at": {"type": "string", "format": "date-time", "nullable": True}
                                        }
                                    }
                                }
                            }
                        },
                        "403": {"description": "Not subscribed to this podcast"},
                        "404": {"description": "Episode not found"}
                    }
                }
            },
            "/users/me/categories": {
                "get": {
                    "summary": "Get preferences",
                    "description": "Get user's category preferences (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "responses": {
                        "200": {
                            "description": "User preferences",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "preferences": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "category_id": {"type": "integer"},
                                                        "name": {"type": "string"},
                                                        "description": {"type": "string"}
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
                "post": {
                    "summary": "Add preferences",
                    "description": "Add category preferences (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["category_ids"],
                                    "properties": {
                                        "category_ids": {
                                            "type": "array",
                                            "items": {"type": "integer"}
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {"description": "Preferences added"}
                    }
                },
                "put": {
                    "summary": "Replace preferences",
                    "description": "Replace all category preferences (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["category_ids"],
                                    "properties": {
                                        "category_ids": {
                                            "type": "array",
                                            "items": {"type": "integer"}
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {"description": "Preferences replaced"}
                    }
                }
            },
            "/users/me/categories/{categoryId}": {
                "delete": {
                    "summary": "Remove preference",
                    "description": "Remove a category preference (requires auth)",
                    "tags": ["User Features"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "categoryId",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "integer"}
                        }
                    ],
                    "responses": {
                        "204": {"description": "Preference removed"}
                    }
                }
            },

            # Recommendations
            "/users/me/recommendations": {
                "get": {
                    "summary": "Get recommendations",
                    "description": "Get personalized episode recommendations based on preferences (requires auth)",
                    "tags": ["Recommendations"],
                    "security": [{"BearerAuth": []}],
                    "parameters": [
                        {
                            "name": "page",
                            "in": "query",
                            "schema": {"type": "integer", "default": 1}
                        },
                        {
                            "name": "limit",
                            "in": "query",
                            "schema": {"type": "integer", "default": 20, "maximum": 100}
                        },
                        {
                            "name": "min_duration",
                            "in": "query",
                            "description": "Minimum duration in seconds",
                            "schema": {"type": "integer", "default": 0}
                        },
                        {
                            "name": "max_duration",
                            "in": "query",
                            "description": "Maximum duration in seconds",
                            "schema": {"type": "integer", "default": 7200}
                        },
                        {
                            "name": "days_back",
                            "in": "query",
                            "description": "How many days back to look",
                            "schema": {"type": "integer", "default": 30}
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "Personalized recommendations",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "recommendations": {
                                                "type": "array",
                                                "items": {
                                                    "type": "object",
                                                    "properties": {
                                                        "episode_id": {"type": "integer"},
                                                        "title": {"type": "string"},
                                                        "podcast_title": {"type": "string"},
                                                        "summary": {"type": "string"},
                                                        "key_topics": {"type": "array", "items": {"type": "string"}},
                                                        "categories": {"type": "array", "items": {"type": "string"}},
                                                        "matching_categories": {"type": "integer"},
                                                        "duration_seconds": {"type": "integer"},
                                                        "relevance_score": {"type": "number"}
                                                    }
                                                }
                                            },
                                            "pagination": {"type": "object"}
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        },
        "components": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                    "description": "JWT token obtained from /auth/login"
                }
            }
        }
    }

    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps(openapi_spec)
    }

def get_redoc_docs(event=None) -> Dict[str, Any]:
    """Return Redoc HTML documentation page."""

    # Dynamically determine OpenAPI URL from the request
    if event:
        headers = event.get('headers', {})
        host = headers.get('host', 'hjtrv4juxe.execute-api.us-west-2.amazonaws.com')
        stage = event.get('rawPath', '/').split('/')[1] if event.get('rawPath', '').startswith('/') else 'prod'
        if stage in ['docs', 'auth', 'podcasts']:  # These are paths, not stages
            stage = 'prod'
        openapi_url = f"https://{host}/{stage}/docs/openapi"
    else:
        openapi_url = "https://5kw6e72bw2.execute-api.us-west-2.amazonaws.com/prod/docs/openapi"

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>AI Podcast Summarizer - API Documentation</title>
        <meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {{
                margin: 0;
                padding: 0;
            }}
        </style>
    </head>
    <body>
        <redoc spec-url="{openapi_url}"></redoc>
        <script src="https://cdn.redoc.ly/redoc/latest/bundles/redoc.standalone.js"> </script>
    </body>
    </html>
    """

    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'text/html'},
        'body': html_content
    }