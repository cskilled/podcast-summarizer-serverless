import os
import json
import sys
import jwt
from typing import Dict, Any, Optional
import hashlib
import time
import requests

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared import (
    get_db, User, UserSubscription, Podcast, EpisodeSummary,
    Category, EpisodeSummaryCategory, UserEpisodeInteraction, UserPreferredCategory
)

# Environment variables
JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'demo-secret-key-change-in-production')
PODCAST_INDEX_API_KEY = os.environ.get('PODCAST_INDEX_API_KEY')
PODCAST_INDEX_API_SECRET = os.environ.get('PODCAST_INDEX_API_SECRET')


def validate_jwt_token(auth_header: str) -> Optional[str]:
    """Validate JWT token and return user email."""
    if not auth_header or not auth_header.startswith('Bearer '):
        return None

    try:
        token = auth_header.replace('Bearer ', '')
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=['HS256'])
        return payload.get('email') or payload.get('sub')
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


def get_or_create_user(db, email: str) -> int:
    """Get or create user and return user ID."""
    user = db.query(User).filter_by(email=email).first()
    if user:
        return user.id

    new_user = User(email=email, is_active=True)
    db.add(new_user)
    db.flush()
    return new_user.id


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
        "https://api.podcastindex.org/api/1.0/podcasts/byfeedid",
        params={'id': podcast_id},
        headers=headers,
        timeout=10
    )

    if response.status_code == 200:
        data = response.json()
        if data.get('status') == 'true' and data.get('feed'):
            return data['feed']
    return None


def get_episodes_with_summaries(podcast_index_id: int, episode_id: Optional[int] = None, page: int = 1, limit: int = 10) -> Optional[Dict]:
    """Fetch episodes from Podcast Index API and attach summaries from database."""
    headers = create_podcast_index_headers()

    # Build API URL and params
    if episode_id:
        url = "https://api.podcastindex.org/api/1.0/episodes/byid"
        params = {'id': episode_id}
    else:
        url = "https://api.podcastindex.org/api/1.0/episodes/byfeedid"
        params = {'id': podcast_index_id, 'max': limit}

    response = requests.get(url, params=params, headers=headers, timeout=10)

    if response.status_code != 200:
        return None

    data = response.json()

    with get_db() as db:
        # Get podcast from DB
        podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()
        podcast_db_id = podcast.id if podcast else None

        if episode_id:
            # Single episode
            episode_data = data.get('episode', {})
            if not episode_data:
                return None

            # Get summary from database
            summary_obj = None
            categories_list = []
            if podcast_db_id:
                summary_obj = db.query(EpisodeSummary).filter_by(
                    podcast_id=podcast_db_id,
                    podcast_index_episode_id=episode_id
                ).first()

                if summary_obj:
                    # Get categories
                    category_relations = db.query(EpisodeSummaryCategory, Category).join(
                        Category, EpisodeSummaryCategory.category_id == Category.id
                    ).filter(EpisodeSummaryCategory.episode_summary_id == summary_obj.id).all()

                    categories_list = [cat.name for _, cat in category_relations]

            return {
                'id': episode_data.get('id'),
                'title': episode_data.get('title'),
                'description': episode_data.get('description'),
                'datePublished': episode_data.get('datePublished'),
                'duration': episode_data.get('duration'),
                'enclosureUrl': episode_data.get('enclosureUrl'),
                'image': episode_data.get('image'),
                'has_summary': summary_obj is not None,
                'summary': summary_obj.summary if summary_obj else None,
                'key_topics': summary_obj.key_topics if summary_obj else [],
                'categories': categories_list,
                'status': summary_obj.status if summary_obj else 'NO_SUMMARY',
                'summary_created_at': summary_obj.created_at.isoformat() if summary_obj and summary_obj.created_at else None
            }
        else:
            # Multiple episodes
            episodes = data.get('items', [])
            episode_ids = [ep.get('id') for ep in episodes if ep.get('id')]

            # Fetch all summaries for these episodes
            summaries = {}
            if podcast_db_id and episode_ids:
                summary_objs = db.query(EpisodeSummary).filter(
                    EpisodeSummary.podcast_id == podcast_db_id,
                    EpisodeSummary.podcast_index_episode_id.in_(episode_ids)
                ).all()

                for summary_obj in summary_objs:
                    # Get categories
                    category_relations = db.query(EpisodeSummaryCategory, Category).join(
                        Category, EpisodeSummaryCategory.category_id == Category.id
                    ).filter(EpisodeSummaryCategory.episode_summary_id == summary_obj.id).all()

                    categories_list = [cat.name for _, cat in category_relations]

                    summaries[summary_obj.podcast_index_episode_id] = {
                        'summary': summary_obj.summary,
                        'key_topics': summary_obj.key_topics or [],
                        'categories': categories_list,
                        'status': summary_obj.status,
                        'created_at': summary_obj.created_at
                    }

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
                    'status': summary_data['status'] if summary_data else 'NO_SUMMARY',
                    'summary_created_at': summary_data['created_at'].isoformat() if summary_data and summary_data['created_at'] else None
                })

            return {
                'episodes': items,
                'count': len(items),
                'total_count': data.get('count', len(items))
            }


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for user subscriptions."""

    # Validate authentication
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
    path_params = event.get('pathParameters', {}) or {}
    query_params = event.get('queryStringParameters', {}) or {}

    try:
        with get_db() as db:
            user_id = get_or_create_user(db, email)

        # Handle GET /users/me/subscriptions
        if http_method == 'GET' and path.endswith('/subscriptions'):
            page = int(query_params.get('page', 1))
            limit = min(int(query_params.get('limit', 20)), 100)
            offset = (page - 1) * limit

            with get_db() as db:
                # Get total count
                total_count = db.query(UserSubscription).filter_by(user_id=user_id).count()

                # Get subscriptions
                subscriptions = db.query(UserSubscription, Podcast).join(
                    Podcast, UserSubscription.podcast_id == Podcast.id
                ).filter(UserSubscription.user_id == user_id).order_by(
                    UserSubscription.subscribed_at.desc()
                ).limit(limit).offset(offset).all()

                items = []
                for sub, podcast in subscriptions:
                    # Get completed summaries for this podcast, sorted by duration
                    summaries = db.query(EpisodeSummary).filter_by(
                        podcast_id=podcast.id,
                        status='COMPLETED'
                    ).order_by(EpisodeSummary.duration_seconds.asc()).all()

                    summarized_episodes = []
                    for summary in summaries:
                        # Get categories for this episode
                        category_relations = db.query(EpisodeSummaryCategory, Category).join(
                            Category, EpisodeSummaryCategory.category_id == Category.id
                        ).filter(EpisodeSummaryCategory.episode_summary_id == summary.id).all()

                        categories_list = [cat.name for _, cat in category_relations]

                        summarized_episodes.append({
                            'episodeId': summary.podcast_index_episode_id,
                            'episodeTitle': summary.title,
                            'summary': summary.summary,
                            'keyTopics': summary.key_topics or [],
                            'categories': categories_list,
                            'durationSeconds': summary.duration_seconds,
                            'publishedDate': summary.published_date.isoformat() if summary.published_date else None,
                            'createdAt': summary.created_at.isoformat() if summary.created_at else None
                        })

                    items.append({
                        'podcastId': podcast.podcast_index_id,
                        'title': podcast.title,
                        'description': podcast.description,
                        'author': podcast.author,
                        'imageUrl': podcast.image_url,
                        'subscribedAt': sub.subscribed_at.isoformat() if sub.subscribed_at else None,
                        'summarizedEpisodesCount': len(summarized_episodes),
                        'summarizedEpisodes': summarized_episodes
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
                            'total_pages': (total_count + limit - 1) // limit if total_count > 0 else 0,
                            'has_next': offset + limit < total_count,
                            'has_previous': page > 1
                        }
                    })
                }

        # Handle POST /users/me/subscriptions (subscribe)
        elif http_method == 'POST' and '/subscriptions' in path and 'podcastId' not in path:
            body = json.loads(event.get('body', '{}'))
            podcast_index_id = body.get('podcastId')

            if not podcast_index_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'podcastId is required'})
                }

            with get_db() as db:
                # Get or create podcast
                podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()

                if not podcast:
                    podcast_info = get_podcast_info(podcast_index_id)
                    if not podcast_info:
                        return {
                            'statusCode': 404,
                            'headers': {'Content-Type': 'application/json'},
                            'body': json.dumps({'error': 'Podcast not found'})
                        }

                    podcast = Podcast(
                        podcast_index_id=podcast_index_id,
                        title=podcast_info.get('title', '')[:500],
                        description=podcast_info.get('description', ''),
                        author=podcast_info.get('author', '')[:255],
                        image_url=podcast_info.get('image'),
                        feed_url=podcast_info.get('url')
                    )
                    db.add(podcast)
                    db.flush()

                # Check if already subscribed
                existing_sub = db.query(UserSubscription).filter_by(
                    user_id=user_id,
                    podcast_id=podcast.id
                ).first()

                if existing_sub:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Already subscribed'})
                    }

                # Create subscription
                subscription = UserSubscription(user_id=user_id, podcast_id=podcast.id)
                db.add(subscription)
                db.commit()

                return {
                    'statusCode': 201,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'message': 'Subscribed successfully',
                        'podcastId': podcast_index_id,
                        'subscribedAt': subscription.subscribed_at.isoformat() if subscription.subscribed_at else None
                    })
                }

        # Handle DELETE /users/me/subscriptions/{podcastId}
        elif http_method == 'DELETE' and '/subscriptions/' in path:
            podcast_index_id = path_params.get('podcastId')

            if not podcast_index_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'podcastId is required'})
                }

            with get_db() as db:
                podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()
                if not podcast:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Podcast not found'})
                    }

                deleted = db.query(UserSubscription).filter_by(
                    user_id=user_id,
                    podcast_id=podcast.id
                ).delete()
                db.commit()

                if deleted:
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

        # Handle GET /users/me/subscriptions/{podcastId}/episodes/{episodeId}
        elif http_method == 'GET' and '/subscriptions/' in path and '/episodes/' in path:
            podcast_index_id = int(path_params.get('podcastId'))
            episode_id = int(path_params.get('episodeId'))

            # Check subscription
            with get_db() as db:
                podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()
                if not podcast:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Podcast not found'})
                    }

                subscription = db.query(UserSubscription).filter_by(
                    user_id=user_id,
                    podcast_id=podcast.id
                ).first()

                if not subscription:
                    return {
                        'statusCode': 403,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Not subscribed to this podcast'})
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

        # Handle GET /users/me/subscriptions/{podcastId}/episodes
        elif http_method == 'GET' and '/subscriptions/' in path and '/episodes' in path:
            podcast_index_id = int(path_params.get('podcastId'))
            page = int(query_params.get('page', 1))
            limit = min(int(query_params.get('limit', 10)), 100)

            # Check subscription
            with get_db() as db:
                podcast = db.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()
                if not podcast:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Podcast not found'})
                    }

                subscription = db.query(UserSubscription).filter_by(
                    user_id=user_id,
                    podcast_id=podcast.id
                ).first()

                if not subscription:
                    return {
                        'statusCode': 403,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Not subscribed to this podcast'})
                    }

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

        # Handle GET /users/me/favorites
        elif http_method == 'GET' and '/favorites' in path and 'episodeId' not in path:
            page = int(query_params.get('page', 1))
            limit = min(int(query_params.get('limit', 20)), 100)
            offset = (page - 1) * limit

            with get_db() as db:
                # Get total count
                total_count = db.query(UserEpisodeInteraction).filter_by(
                    user_id=user_id,
                    interaction_type='bookmarked'
                ).count()

                # Get favorites
                favorites = db.query(UserEpisodeInteraction, EpisodeSummary, Podcast).join(
                    EpisodeSummary, UserEpisodeInteraction.episode_summary_id == EpisodeSummary.id
                ).join(
                    Podcast, EpisodeSummary.podcast_id == Podcast.id
                ).filter(
                    UserEpisodeInteraction.user_id == user_id,
                    UserEpisodeInteraction.interaction_type == 'bookmarked'
                ).order_by(
                    UserEpisodeInteraction.interaction_at.desc()
                ).limit(limit).offset(offset).all()

                items = []
                for interaction, episode, podcast in favorites:
                    items.append({
                        'episodeId': episode.podcast_index_episode_id,
                        'episodeTitle': episode.title,
                        'podcastTitle': podcast.title,
                        'podcastId': podcast.podcast_index_id,
                        'summary': episode.summary,
                        'status': episode.status,
                        'favoritedAt': interaction.interaction_at.isoformat() if interaction.interaction_at else None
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

        # Handle POST /users/me/favorites/{episodeId}
        elif http_method == 'POST' and '/favorites/' in path:
            episode_id = int(path_params.get('episodeId'))

            with get_db() as db:
                # Find episode
                episode = db.query(EpisodeSummary).filter_by(
                    podcast_index_episode_id=episode_id
                ).first()

                if not episode:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Episode not found'})
                    }

                # Check if already favorited
                existing = db.query(UserEpisodeInteraction).filter_by(
                    user_id=user_id,
                    episode_summary_id=episode.id,
                    interaction_type='bookmarked'
                ).first()

                if existing:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Episode already in favorites'})
                    }

                # Add to favorites
                interaction = UserEpisodeInteraction(
                    user_id=user_id,
                    episode_summary_id=episode.id,
                    interaction_type='bookmarked'
                )
                db.add(interaction)
                db.commit()

                return {
                    'statusCode': 201,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'message': 'Episode added to favorites',
                        'favoritedAt': interaction.interaction_at.isoformat()
                    })
                }

        # Handle DELETE /users/me/favorites/{episodeId}
        elif http_method == 'DELETE' and '/favorites/' in path:
            episode_id = int(path_params.get('episodeId'))

            with get_db() as db:
                episode = db.query(EpisodeSummary).filter_by(
                    podcast_index_episode_id=episode_id
                ).first()

                if not episode:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Episode not found'})
                    }

                deleted = db.query(UserEpisodeInteraction).filter_by(
                    user_id=user_id,
                    episode_summary_id=episode.id,
                    interaction_type='bookmarked'
                ).delete()
                db.commit()

                if deleted:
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

        # Handle GET /users/me/categories (get user preferred categories)
        elif http_method == 'GET' and path.endswith('/categories'):
            with get_db() as db:
                # Get user's preferred categories
                user_categories = db.query(UserPreferredCategory, Category).join(
                    Category, UserPreferredCategory.category_id == Category.id
                ).filter(UserPreferredCategory.user_id == user_id).all()

                items = [
                    {
                        'id': cat.id,
                        'name': cat.name,
                        'description': cat.description,
                        'addedAt': pref.added_at.isoformat() if pref.added_at else None
                    }
                    for pref, cat in user_categories
                ]

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'categories': items})
                }

        # Handle POST /users/me/categories (add category preference)
        elif http_method == 'POST' and path.endswith('/categories'):
            body = json.loads(event.get('body', '{}'))
            category_id = body.get('categoryId')

            if not category_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'categoryId is required'})
                }

            with get_db() as db:
                # Check if category exists
                category = db.query(Category).filter_by(id=category_id).first()
                if not category:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Category not found'})
                    }

                # Check if already added
                existing = db.query(UserPreferredCategory).filter_by(
                    user_id=user_id,
                    category_id=category_id
                ).first()

                if existing:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Category already in preferences'})
                    }

                # Add category preference
                pref = UserPreferredCategory(
                    user_id=user_id,
                    category_id=category_id
                )
                db.add(pref)
                db.commit()

                return {
                    'statusCode': 201,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'message': 'Category added to preferences',
                        'category': {
                            'id': category.id,
                            'name': category.name
                        }
                    })
                }

        # Handle DELETE /users/me/categories/{categoryId} (remove category preference)
        elif http_method == 'DELETE' and '/categories/' in path:
            category_id = path_params.get('categoryId')

            if not category_id:
                return {
                    'statusCode': 400,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({'error': 'categoryId is required'})
                }

            with get_db() as db:
                deleted = db.query(UserPreferredCategory).filter_by(
                    user_id=user_id,
                    category_id=int(category_id)
                ).delete()
                db.commit()

                if deleted:
                    return {
                        'statusCode': 200,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'message': 'Category removed from preferences'})
                    }
                else:
                    return {
                        'statusCode': 404,
                        'headers': {'Content-Type': 'application/json'},
                        'body': json.dumps({'error': 'Category not in preferences'})
                    }

        # Handle GET /users/me/recommendations
        elif http_method == 'GET' and path.endswith('/recommendations'):
            page = int(query_params.get('page', 1))
            limit = min(int(query_params.get('limit', 20)), 100)
            offset = (page - 1) * limit

            with get_db() as db:
                # Get user's preferred categories
                user_category_ids = db.query(UserPreferredCategory.category_id).filter_by(
                    user_id=user_id
                ).all()
                user_category_ids = [cat_id for (cat_id,) in user_category_ids]

                # Build query based on whether user has preferred categories
                if user_category_ids:
                    # Filter by user's preferred categories
                    # Get episode IDs that have at least one matching category
                    matching_episode_ids = db.query(EpisodeSummaryCategory.episode_summary_id).filter(
                        EpisodeSummaryCategory.category_id.in_(user_category_ids)
                    ).distinct().all()
                    matching_episode_ids = [ep_id for (ep_id,) in matching_episode_ids]

                    if matching_episode_ids:
                        # Get total count
                        total_count = db.query(EpisodeSummary).filter(
                            EpisodeSummary.status == 'COMPLETED',
                            EpisodeSummary.id.in_(matching_episode_ids)
                        ).count()

                        # Get summaries sorted by duration
                        summaries = db.query(EpisodeSummary, Podcast).join(
                            Podcast, EpisodeSummary.podcast_id == Podcast.id
                        ).filter(
                            EpisodeSummary.status == 'COMPLETED',
                            EpisodeSummary.id.in_(matching_episode_ids)
                        ).order_by(
                            EpisodeSummary.duration_seconds.asc()  # Sort by duration ascending
                        ).limit(limit).offset(offset).all()
                    else:
                        total_count = 0
                        summaries = []
                else:
                    # No preferred categories - list all summaries sorted by duration
                    total_count = db.query(EpisodeSummary).filter_by(status='COMPLETED').count()

                    summaries = db.query(EpisodeSummary, Podcast).join(
                        Podcast, EpisodeSummary.podcast_id == Podcast.id
                    ).filter(
                        EpisodeSummary.status == 'COMPLETED'
                    ).order_by(
                        EpisodeSummary.duration_seconds.asc()  # Sort by duration ascending
                    ).limit(limit).offset(offset).all()

                items = []
                for episode, podcast in summaries:
                    # Get categories
                    category_relations = db.query(EpisodeSummaryCategory, Category).join(
                        Category, EpisodeSummaryCategory.category_id == Category.id
                    ).filter(EpisodeSummaryCategory.episode_summary_id == episode.id).all()

                    categories_list = [cat.name for _, cat in category_relations]

                    items.append({
                        'episodeId': episode.podcast_index_episode_id,
                        'podcastId': podcast.podcast_index_id,
                        'podcastTitle': podcast.title,
                        'podcastAuthor': podcast.author,
                        'podcastImage': podcast.image_url,
                        'episodeTitle': episode.title,
                        'summary': episode.summary,
                        'keyTopics': episode.key_topics or [],
                        'categories': categories_list,
                        'durationSeconds': episode.duration_seconds,
                        'createdAt': episode.created_at.isoformat() if episode.created_at else None
                    })

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'recommendations': items,
                        'filtered_by_preferences': len(user_category_ids) > 0,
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

        else:
            return {
                'statusCode': 404,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Endpoint not found'})
            }

    except Exception as e:
        import traceback
        print(f"Error: {e}")
        print(f"Traceback: {traceback.format_exc()}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error', 'detail': str(e)})
        }
