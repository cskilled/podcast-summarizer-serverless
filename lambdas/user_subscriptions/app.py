import os
import json
import sys
import jwt
from typing import Dict, Any, Optional
import hashlib
import time
import requests
import psycopg2
from psycopg2.extras import RealDictCursor

# Environment variables
JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'demo-secret-key-change-in-production')
PODCAST_INDEX_API_KEY = os.environ.get('PODCAST_INDEX_API_KEY')
PODCAST_INDEX_API_SECRET = os.environ.get('PODCAST_INDEX_API_SECRET')

# Database configuration
DB_HOST = os.environ.get('DB_HOST', 'localhost')
DB_NAME = os.environ.get('DB_NAME', 'podcastdb')
DB_USER = os.environ.get('DB_USER', 'podcastadmin')
DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
DB_PORT = os.environ.get('DB_PORT', '5432')

def get_db_connection():
    """Get a raw psycopg2 database connection."""
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        port=DB_PORT,
        cursor_factory=RealDictCursor
    )

def validate_jwt_token(auth_header: str) -> Optional[str]:
    """Validate JWT token and return user email."""
    if not auth_header or not auth_header.startswith('Bearer '):
        return None

    try:
        token = auth_header.replace('Bearer ', '')
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=['HS256'])
        return payload.get('sub')  # sub contains the email
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def get_or_create_user(conn, email: str) -> int:
    """Get user ID by email."""
    with conn.cursor() as cur:
        # Get user by email
        cur.execute("SELECT id FROM users WHERE email = %s", (email,))
        user = cur.fetchone()
        if user:
            return user['id']

        # User not found
        return None

def create_podcast_index_headers() -> Dict[str, str]:
    """Create authentication headers for Podcast Index API."""
    epoch_time = str(int(time.time()))
    auth_string = PODCAST_INDEX_API_KEY + PODCAST_INDEX_API_SECRET + epoch_time
    auth_hash = hashlib.sha1(auth_string.encode()).hexdigest()

    return {
        "X-Auth-Date": epoch_time,
        "X-Auth-Key": PODCAST_INDEX_API_KEY,
        "Authorization": auth_hash,
        "User-Agent": "PodcastSummarizer/1.0"
    }

def get_podcast_info(podcast_id: int) -> Optional[Dict]:
    """Fetch podcast info from Podcast Index API."""
    headers = create_podcast_index_headers()
    response = requests.get(
        f"https://api.podcastindex.org/api/1.0/podcasts/byfeedid",
        params={'id': podcast_id},
        headers=headers,
        timeout=10
    )

    if response.status_code == 200:
        data = response.json()
        if data.get('status') == 'true' and data.get('feed'):
            return data['feed']
    return None

def get_or_create_podcast(conn, podcast_index_id: int) -> Optional[int]:
    """Get or create podcast and return podcast ID."""
    with conn.cursor() as cur:
        # Check if podcast exists
        cur.execute("SELECT id FROM podcasts WHERE podcast_index_id = %s", (podcast_index_id,))
        result = cur.fetchone()

        if result:
            return result['id']

        # Fetch podcast info from Podcast Index
        podcast_info = get_podcast_info(podcast_index_id)
        if not podcast_info:
            return None

        # Create new podcast
        cur.execute("""
            INSERT INTO podcasts (
                podcast_index_id, title, description, author,
                image_url, feed_url
            ) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
        """, (
            podcast_index_id,
            podcast_info.get('title', '')[:500],
            podcast_info.get('description', ''),
            podcast_info.get('author', '')[:255],
            podcast_info.get('image'),
            podcast_info.get('url')
        ))
        conn.commit()
        return cur.fetchone()['id']

def get_episodes_with_summaries(podcast_index_id: int, episode_id: Optional[int] = None, page: int = 1, limit: int = 10) -> Dict:
    """Fetch episodes from Podcast Index API and attach summaries from database."""
    headers = create_podcast_index_headers()

    # Build API URL and params
    if episode_id:
        # Get single episode
        url = "https://api.podcastindex.org/api/1.0/episodes/byid"
        params = {'id': episode_id}
    else:
        # Get episodes list
        url = "https://api.podcastindex.org/api/1.0/episodes/byfeedid"
        params = {
            'id': podcast_index_id,
            'max': limit
        }

    response = requests.get(url, params=params, headers=headers, timeout=10)

    if response.status_code != 200:
        return None

    data = response.json()

    # Get database connection to fetch summaries
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Get podcast_id from database
            cur.execute("SELECT id FROM podcasts WHERE podcast_index_id = %s", (podcast_index_id,))
            podcast_result = cur.fetchone()
            podcast_db_id = podcast_result['id'] if podcast_result else None

            if episode_id:
                # Single episode
                episode_data = data.get('episode', {})
                if not episode_data:
                    return None

                # Check for summary
                summary_data = None
                if podcast_db_id:
                    cur.execute("""
                        SELECT
                            es.summary,
                            es.key_topics,
                            es.transcript_url,
                            es.audio_url,
                            es.created_at,
                            es.updated_at,
                            ARRAY_AGG(c.name) as categories
                        FROM episode_summaries es
                        LEFT JOIN episode_summary_categories esc ON es.id = esc.episode_summary_id
                        LEFT JOIN categories c ON esc.category_id = c.id
                        WHERE es.podcast_id = %s AND es.podcast_index_episode_id = %s
                        GROUP BY es.id, es.summary, es.key_topics, es.transcript_url,
                                 es.audio_url, es.created_at, es.updated_at
                    """, (podcast_db_id, episode_id))
                    summary_data = cur.fetchone()

                # Combine episode and summary
                result = {
                    'id': episode_data.get('id'),
                    'title': episode_data.get('title'),
                    'description': episode_data.get('description'),
                    'datePublished': episode_data.get('datePublished'),
                    'duration': episode_data.get('duration'),
                    'enclosureUrl': episode_data.get('enclosureUrl'),
                    'image': episode_data.get('image'),
                    'has_summary': summary_data is not None,
                    'summary': summary_data['summary'] if summary_data else None,
                    'key_topics': summary_data['key_topics'] if summary_data else [],
                    'categories': summary_data['categories'] if summary_data else [],
                    'transcript_url': summary_data['transcript_url'] if summary_data else None,
                    'audio_url': summary_data['audio_url'] if summary_data else None,
                    'summary_created_at': summary_data['created_at'].isoformat() if summary_data and summary_data['created_at'] else None
                }

                return result
            else:
                # Multiple episodes
                episodes = data.get('items', [])
                episode_ids = [ep.get('id') for ep in episodes if ep.get('id')]

                # Fetch all summaries for these episodes
                summaries = {}
                if podcast_db_id and episode_ids:
                    cur.execute("""
                        SELECT
                            es.podcast_index_episode_id,
                            es.summary,
                            es.key_topics,
                            es.transcript_url,
                            es.audio_url,
                            es.created_at,
                            ARRAY_AGG(c.name) as categories
                        FROM episode_summaries es
                        LEFT JOIN episode_summary_categories esc ON es.id = esc.episode_summary_id
                        LEFT JOIN categories c ON esc.category_id = c.id
                        WHERE es.podcast_id = %s AND es.podcast_index_episode_id = ANY(%s)
                        GROUP BY es.id, es.podcast_index_episode_id, es.summary, es.key_topics,
                                 es.transcript_url, es.audio_url, es.created_at
                    """, (podcast_db_id, episode_ids))

                    for row in cur.fetchall():
                        summaries[row['podcast_index_episode_id']] = row

                # Combine episodes and summaries
                items = []
                for ep in episodes:
                    ep_id = ep.get('id')
                    summary_data = summaries.get(ep_id)

                    items.append({
                        'id': ep_id,
                        'title': ep.get('title'),
                        'description': ep.get('description'),
                        'datePublished': ep.get('datePublished'),
                        'duration': ep.get('duration'),
                        'enclosureUrl': ep.get('enclosureUrl'),
                        'image': ep.get('image'),
                        'has_summary': summary_data is not None,
                        'summary': summary_data['summary'] if summary_data else None,
                        'key_topics': summary_data['key_topics'] if summary_data else [],
                        'categories': summary_data['categories'] if summary_data else [],
                        'transcript_url': summary_data['transcript_url'] if summary_data else None,
                        'audio_url': summary_data['audio_url'] if summary_data else None,
                        'summary_created_at': summary_data['created_at'].isoformat() if summary_data and summary_data['created_at'] else None
                    })

                return {
                    'episodes': items,
                    'count': len(items),
                    'total_count': data.get('count', len(items))
                }
    finally:
        conn.close()

def get_favorite_episodes(user_id: int, conn, query_params: dict) -> Dict[str, Any]:
    """Get user's favorite episodes."""
    try:
        page = int(query_params.get('page', 1))
        limit = min(int(query_params.get('limit', 20)), 100)
        offset = (page - 1) * limit

        with conn.cursor() as cur:
            # Get total count
            cur.execute("""
                SELECT COUNT(*) as total
                FROM user_favorite_episodes
                WHERE user_id = %s
            """, (user_id,))
            total_count = cur.fetchone()['total']

            # Get favorite episodes with details
            cur.execute("""
                SELECT
                    fav.episode_id,
                    fav.created_at as favorited_at,
                    es.title as episode_title,
                    es.podcast_id,
                    es.summary,
                    es.category,
                    es.status,
                    p.title as podcast_title,
                    p.podcast_index_id
                FROM user_favorite_episodes fav
                LEFT JOIN episode_summaries es ON fav.episode_id = es.episode_id
                LEFT JOIN podcasts p ON es.podcast_id = p.id
                WHERE fav.user_id = %s
                ORDER BY fav.created_at DESC
                LIMIT %s OFFSET %s
            """, (user_id, limit, offset))

            favorites = cur.fetchall()

            # Format response
            items = []
            for fav in favorites:
                items.append({
                    'episodeId': fav['episode_id'],
                    'episodeTitle': fav['episode_title'],
                    'podcastTitle': fav['podcast_title'],
                    'podcastId': fav['podcast_index_id'],
                    'summary': fav['summary'],
                    'category': fav['category'],
                    'status': fav['status'] or 'NO_SUMMARY',
                    'favoritedAt': fav['favorited_at'].isoformat() if fav['favorited_at'] else None
                })

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({
                    'favorites': items,
                    'pagination': {
                        'page': page,
                        'limit': limit,
                        'total_count': total_count,
                        'total_pages': (total_count + limit - 1) // limit if total_count > 0 else 0,
                        'has_next': offset + limit < total_count,
                        'has_previous': page > 1
                    }
                })
            }

    except Exception as e:
        print(f"Error getting favorites: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Failed to get favorite episodes'})
        }

def add_favorite_episode(user_id: int, episode_id: int, conn) -> Dict[str, Any]:
    """Add episode to user favorites."""
    try:
        with conn.cursor() as cur:
            # Add to favorites
            cur.execute("""
                INSERT INTO user_favorite_episodes (user_id, episode_id)
                VALUES (%s, %s)
                ON CONFLICT (user_id, episode_id) DO NOTHING
                RETURNING id, created_at
            """, (user_id, episode_id))

            result = cur.fetchone()
            conn.commit()

            if result:
                return {
                    'statusCode': 201,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'message': 'Episode added to favorites',
                        'favoritedAt': result['created_at'].isoformat()
                    })
                }
            else:
                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'message': 'Episode already in favorites'})
                }

    except Exception as e:
        print(f"Error adding favorite: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Failed to add favorite episode'})
        }

def remove_favorite_episode(user_id: int, episode_id: int, conn) -> Dict[str, Any]:
    """Remove episode from user favorites."""
    try:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM user_favorite_episodes
                WHERE user_id = %s AND episode_id = %s
                RETURNING id
            """, (user_id, episode_id))

            result = cur.fetchone()
            conn.commit()

            if result:
                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'message': 'Episode removed from favorites'})
                }
            else:
                return {
                    'statusCode': 404,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Episode not in favorites'})
                }

    except Exception as e:
        print(f"Error removing favorite: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Failed to remove favorite episode'})
        }

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for user subscriptions."""

    # Validate authentication - check both Authorization and authorization headers
    headers = event.get('headers', {})
    auth_header = headers.get('Authorization') or headers.get('authorization', '')
    email = validate_jwt_token(auth_header)

    if not email:
        return {
            'statusCode': 401,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Unauthorized'})
        }

    # Parse request
    http_method = event.get('httpMethod', event.get('requestContext', {}).get('http', {}).get('method'))
    path = event.get('path', event.get('rawPath', ''))
    path_params = event.get('pathParameters', {})
    query_params = event.get('queryStringParameters', {}) or {}

    try:
        conn = get_db_connection()
        user_id = get_or_create_user(conn, email)

        # Check for episode endpoints
        if http_method == 'GET' and '/subscriptions/' in path and '/episodes' in path:
            podcast_index_id = path_params.get('podcastId')

            if not podcast_index_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'podcastId is required'})
                }

            # Convert to int
            try:
                podcast_index_id = int(podcast_index_id)
            except ValueError:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Invalid podcastId'})
                }

            # Check if user is subscribed
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT 1 FROM user_subscriptions us
                    JOIN podcasts p ON us.podcast_id = p.id
                    WHERE us.user_id = %s AND p.podcast_index_id = %s
                """, (user_id, podcast_index_id))

                if not cur.fetchone():
                    return {
                        'statusCode': 403,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Not subscribed to this podcast'})
                    }

            # Check if requesting specific episode
            episode_id = path_params.get('episodeId')

            if episode_id:
                # Get single episode with summary
                try:
                    episode_id = int(episode_id)
                except ValueError:
                    return {
                        'statusCode': 400,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Invalid episodeId'})
                    }

                episode_data = get_episodes_with_summaries(podcast_index_id, episode_id=episode_id)

                if not episode_data:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Episode not found'})
                    }

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps(episode_data)
                }
            else:
                # Get episodes list with summaries
                page = int(query_params.get('page', 1))
                limit = min(int(query_params.get('limit', 10)), 100)

                episodes_data = get_episodes_with_summaries(podcast_index_id, page=page, limit=limit)

                if not episodes_data:
                    return {
                        'statusCode': 500,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Failed to fetch episodes'})
                    }

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps(episodes_data)
                }

        # Route to original handlers
        elif http_method == 'POST' and '/subscriptions' in path and 'podcastId' not in path:
            # Subscribe to podcast
            body = json.loads(event.get('body', '{}'))
            podcast_index_id = body.get('podcastId')

            if not podcast_index_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'podcastId is required'})
                }

            # Get or create podcast
            podcast_id = get_or_create_podcast(conn, podcast_index_id)
            if not podcast_id:
                return {
                    'statusCode': 404,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'Podcast not found'})
                }

            # Create subscription
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO user_subscriptions (user_id, podcast_id)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id, podcast_id) DO NOTHING
                    RETURNING id, subscribed_at
                """, (user_id, podcast_id))
                result = cur.fetchone()
                conn.commit()

                if result:
                    return {
                        'statusCode': 201,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({
                            'message': 'Subscribed successfully',
                            'subscription_id': result['id'],
                            'subscribed_at': result['subscribed_at'].isoformat()
                        })
                    }
                else:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Already subscribed'})
                    }

        elif http_method == 'GET' and '/subscriptions' in path:
            # List user subscriptions
            page = int(query_params.get('page', 1))
            limit = min(int(query_params.get('limit', 20)), 100)
            offset = (page - 1) * limit

            with conn.cursor() as cur:
                # Get total count
                cur.execute("""
                    SELECT COUNT(*) as total
                    FROM user_subscriptions us
                    WHERE us.user_id = %s
                """, (user_id,))
                total_count = cur.fetchone()['total']

                # Get subscriptions with podcast details
                cur.execute("""
                    SELECT
                        p.podcast_index_id,
                        p.title,
                        p.description,
                        p.author,
                        p.image_url,
                        us.subscribed_at,
                        (
                            SELECT COUNT(*)
                            FROM episode_summaries es
                            WHERE es.podcast_id = p.id
                        ) as summarized_episodes_count
                    FROM user_subscriptions us
                    JOIN podcasts p ON us.podcast_id = p.id
                    WHERE us.user_id = %s
                    ORDER BY us.subscribed_at DESC
                    LIMIT %s OFFSET %s
                """, (user_id, limit, offset))

                subscriptions = cur.fetchall()

                # Format response
                items = []
                for sub in subscriptions:
                    items.append({
                        'podcastId': sub['podcast_index_id'],
                        'title': sub['title'],
                        'description': sub['description'],
                        'author': sub['author'],
                        'imageUrl': sub['image_url'],
                        'subscribedAt': sub['subscribed_at'].isoformat(),
                        'summarizedEpisodesCount': sub['summarized_episodes_count']
                    })

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'subscriptions': items,
                        'pagination': {
                            'page': page,
                            'limit': limit,
                            'total_count': total_count,
                            'total_pages': (total_count + limit - 1) // limit,
                            'has_next': offset + limit < total_count,
                            'has_previous': page > 1
                        }
                    })
                }

        elif http_method == 'DELETE' and '/subscriptions/' in path:
            # Unsubscribe from podcast
            podcast_index_id = path_params.get('podcastId')

            if not podcast_index_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'podcastId is required'})
                }

            with conn.cursor() as cur:
                cur.execute("""
                    DELETE FROM user_subscriptions
                    WHERE user_id = %s
                    AND podcast_id = (
                        SELECT id FROM podcasts WHERE podcast_index_id = %s
                    )
                    RETURNING podcast_id
                """, (user_id, podcast_index_id))

                result = cur.fetchone()
                conn.commit()

                if result:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Unsubscribed successfully'})
                    }
                else:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Subscription not found'})
                    }

        # Favorite episodes endpoints
        elif http_method == 'GET' and '/favorites' in path:
            return get_favorite_episodes(user_id, conn, query_params)
        elif http_method == 'POST' and '/favorites/' in path:
            episode_id = path_params.get('episodeId')
            if not episode_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'episodeId is required'})
                }
            return add_favorite_episode(user_id, int(episode_id), conn)
        elif http_method == 'DELETE' and '/favorites/' in path:
            episode_id = path_params.get('episodeId')
            if not episode_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'episodeId is required'})
                }
            return remove_favorite_episode(user_id, int(episode_id), conn)

        else:
            return {
                'statusCode': 404,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Endpoint not found'})
            }

    except Exception as e:
        print(f"Error: {e}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }
    finally:
        if 'conn' in locals():
            conn.close()