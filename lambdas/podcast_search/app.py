import json
import hashlib
import time
import os
import requests
from typing import Dict, Any, List, Optional

from shared.database import get_db
from shared.models import EpisodeSummary, Podcast, EpisodeSummaryCategory, Category

# Configuration from environment variables
PODCAST_INDEX_API_KEY = os.environ.get('PODCAST_INDEX_API_KEY', '')
PODCAST_INDEX_API_SECRET = os.environ.get('PODCAST_INDEX_API_SECRET', '')
PODCAST_INDEX_API_URL = 'https://api.podcastindex.org/api/1.0'

def get_episode_summaries(episode_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """Fetch summaries for multiple episodes from database using SQLAlchemy."""
    if not episode_ids:
        return {}

    try:
        with get_db() as session:
            summaries_query = session.query(EpisodeSummary).filter(
                EpisodeSummary.podcast_index_episode_id.in_(episode_ids),
                EpisodeSummary.status == 'COMPLETED'
            ).all()

            # Convert to dictionary keyed by episode_id
            summaries = {}
            for summary in summaries_query:
                # Get categories for this episode
                category_relations = session.query(EpisodeSummaryCategory, Category).join(
                    Category, EpisodeSummaryCategory.category_id == Category.id
                ).filter(EpisodeSummaryCategory.episode_summary_id == summary.id).all()

                categories_list = [cat.name for _, cat in category_relations]

                summaries[summary.podcast_index_episode_id] = {
                    'status': summary.status.value if hasattr(summary.status, 'value') else summary.status,
                    'summary': summary.summary,
                    'categories': categories_list,
                    'key_topics': summary.key_topics or [],
                    'has_summary': True,
                    'created_at': summary.created_at.isoformat() if summary.created_at else None,
                    'updated_at': summary.updated_at.isoformat() if summary.updated_at else None
                }

            return summaries
    except Exception as e:
        print(f"Error fetching episode summaries: {e}")
        import traceback
        traceback.print_exc()
        return {}

def attach_summaries_to_episodes(episodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Attach summary information to episode objects."""
    if not episodes:
        return episodes

    # Extract episode IDs
    episode_ids = [ep.get('id') for ep in episodes if ep.get('id')]

    if not episode_ids:
        return episodes

    # Fetch summaries
    summaries = get_episode_summaries(episode_ids)

    # Attach summaries to episodes
    for episode in episodes:
        episode_id = episode.get('id')
        if episode_id and episode_id in summaries:
            episode['summary_info'] = summaries[episode_id]
        else:
            episode['summary_info'] = None

    return episodes

def get_podcast_summaries(podcast_index_id: int) -> List[Dict[str, Any]]:
    """Get all completed episode summaries for a podcast."""
    try:
        with get_db() as session:
            # Get podcast from DB
            podcast = session.query(Podcast).filter_by(podcast_index_id=podcast_index_id).first()

            if not podcast:
                return []

            # Get all completed episode summaries
            summaries = session.query(EpisodeSummary).filter_by(
                podcast_id=podcast.id,
                status='COMPLETED'
            ).order_by(EpisodeSummary.duration_seconds.asc()).all()

            result = []
            for summary in summaries:
                # Get categories
                category_relations = session.query(EpisodeSummaryCategory, Category).join(
                    Category, EpisodeSummaryCategory.category_id == Category.id
                ).filter(EpisodeSummaryCategory.episode_summary_id == summary.id).all()

                categories_list = [cat.name for _, cat in category_relations]

                result.append({
                    'episodeId': summary.podcast_index_episode_id,
                    'episodeTitle': summary.title,
                    'summary': summary.summary,
                    'keyTopics': summary.key_topics or [],
                    'categories': categories_list,
                    'durationSeconds': summary.duration_seconds,
                    'publishedDate': summary.published_date.isoformat() if summary.published_date else None,
                    'createdAt': summary.created_at.isoformat() if summary.created_at else None
                })

            return result
    except Exception as e:
        print(f"Error fetching podcast summaries: {e}")
        import traceback
        traceback.print_exc()
        return []

def create_headers() -> Dict[str, str]:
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

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for podcast search operations."""
    try:
        path = event.get('rawPath', '/')
        method = event.get('requestContext', {}).get('http', {}).get('method', 'GET')

        # Route handling - handle both with and without stage prefix
        if path.endswith('/podcasts/search') and method == 'GET':
            return search_podcasts(event)
        elif path.endswith('/podcasts/trending') and method == 'GET':
            return get_trending(event)
        elif path.endswith('/episodes/recent') and method == 'GET':
            return get_recent_episodes(event)
        elif '/podcasts/' in path and '/episodes' in path and method == 'GET':
            # Extract podcast_id from path like /prod/podcasts/123/episodes or /podcasts/123/episodes
            parts = path.split('/')
            podcast_idx = next(i for i, part in enumerate(parts) if part == 'podcasts')
            podcast_id = parts[podcast_idx + 1]
            return get_podcast_episodes(podcast_id, event)
        elif '/podcasts/' in path and method == 'GET':
            # Extract podcast_id from path like /prod/podcasts/123 or /podcasts/123
            parts = path.split('/')
            podcast_idx = next(i for i, part in enumerate(parts) if part == 'podcasts')
            podcast_id = parts[podcast_idx + 1]
            return get_podcast_details(podcast_id)
        elif '/episodes/' in path and method == 'GET':
            # Extract episode_id from path like /prod/episodes/123 or /episodes/123
            parts = path.split('/')
            episode_idx = next(i for i, part in enumerate(parts) if part == 'episodes')
            episode_id = parts[episode_idx + 1]
            return get_episode_details(episode_id)
        else:
            return {
                'statusCode': 404,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Not found'})
            }
    except Exception as e:
        print(f"Error in lambda_handler: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def search_podcasts(event: Dict[str, Any]) -> Dict[str, Any]:
    """Search for podcasts with pagination."""
    try:
        query_params = event.get('queryStringParameters', {}) or {}
        query = query_params.get('q', '')

        if not query:
            return {
                'statusCode': 400,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Missing search query'})
            }

        # Pagination parameters
        page = max(1, int(query_params.get('page', 1)))
        limit = min(max(1, int(query_params.get('limit', 10))), 100)  # Max 100 per page, default 10

        # Calculate max parameter for the API (Podcast Index uses 'max' not 'limit')
        max_results = limit

        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/search/byterm",
            params={
                'q': query,
                'max': max_results,
                'start': (page - 1) * limit if hasattr(requests.Response, 'start') else None
            },
            headers=create_headers()
        )

        if response.status_code == 200:
            data = response.json()

            # The Podcast Index API doesn't provide total available results
            # So we estimate based on whether we got a full page
            feeds = data.get('feeds', [])
            returned_count = len(feeds)

            # Attach episode summaries to each podcast
            for feed in feeds:
                podcast_id = feed.get('id')
                if podcast_id:
                    summaries = get_podcast_summaries(podcast_id)
                    if summaries:
                        feed['episodeSummaries'] = summaries
                        feed['summarizedEpisodesCount'] = len(summaries)
                    else:
                        feed['episodeSummaries'] = None
                        feed['summarizedEpisodesCount'] = 0

            # If we got fewer results than requested, we're on the last page
            # Otherwise, we estimate there are more results available
            if returned_count < limit:
                # This is likely the last page
                total_count = (page - 1) * limit + returned_count
                has_next = False
            else:
                # We got a full page, assume more results exist
                # For search results, there could be many matches
                estimated_total = max(500, page * limit + 100)  # Conservative estimate for search
                total_count = estimated_total
                has_next = True

            paginated_data = {
                **data,
                'pagination': {
                    'page': page,
                    'limit': limit,
                    'total_count': total_count,
                    'total_pages': (total_count + limit - 1) // limit,
                    'has_next': has_next,
                    'has_previous': page > 1,
                    'returned_count': returned_count
                }
            }

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(paginated_data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Failed to search podcasts'})
            }
    except Exception as e:
        print(f"Error in search_podcasts: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_trending(event) -> Dict[str, Any]:
    """Get trending podcasts with pagination."""
    try:
        query_params = event.get('queryStringParameters', {}) or {}

        # Pagination parameters
        page = max(1, int(query_params.get('page', 1)))
        limit = min(max(1, int(query_params.get('limit', 10))), 100)  # Max 100 per page, default 10

        headers = create_headers()
        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/podcasts/trending",
            params={
                'max': limit,
                'since': query_params.get('since'),  # Optional time filter
                'cat': query_params.get('category')  # Optional category filter
            },
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()

            # The Podcast Index API doesn't provide total available results
            # We estimate based on whether we got a full page of results
            feeds = data.get('feeds', [])
            returned_count = len(feeds)

            # Attach episode summaries to each podcast
            for feed in feeds:
                podcast_id = feed.get('id')
                if podcast_id:
                    summaries = get_podcast_summaries(podcast_id)
                    if summaries:
                        feed['episodeSummaries'] = summaries
                        feed['summarizedEpisodesCount'] = len(summaries)
                    else:
                        feed['episodeSummaries'] = None
                        feed['summarizedEpisodesCount'] = 0

            # If we got fewer results than requested, we're on the last page
            # Otherwise, assume there are more results available
            if returned_count < limit:
                # This is the last page - we got fewer results than requested
                total_count = (page - 1) * limit + returned_count
                has_next = False
            else:
                # We got a full page, assume more results exist
                # For trending podcasts, there are typically many available
                estimated_total = max(1000, page * limit + 200)  # Higher estimate for trending
                total_count = estimated_total
                has_next = True

            paginated_data = {
                **data,
                'pagination': {
                    'page': page,
                    'limit': limit,
                    'total_count': total_count,
                    'total_pages': (total_count + limit - 1) // limit,
                    'has_next': has_next,
                    'has_previous': page > 1,
                    'returned_count': returned_count
                }
            }

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(paginated_data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': f'API returned {response.status_code}'})
            }
    except Exception as e:
        print(f"Error in get_trending: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_recent_episodes(event) -> Dict[str, Any]:
    """Get recent episodes with pagination."""
    try:
        query_params = event.get('queryStringParameters', {}) or {}

        # Pagination parameters
        page = max(1, int(query_params.get('page', 1)))
        limit = min(max(1, int(query_params.get('limit', 10))), 100)  # Max 100 per page, default 10

        headers = create_headers()

        # Podcast Index API provides recent episodes endpoint
        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/recent/episodes",
            params={
                'max': limit,
                'excludeString': query_params.get('excludeString'),  # Optional filter
                'before': query_params.get('before'),  # Optional timestamp filter
                'fulltext': query_params.get('fulltext', 'false')  # Include full description
            },
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()

            # The Podcast Index API doesn't provide total available results
            # We estimate based on whether we got a full page of results
            items = data.get('items', [])

            # Attach summaries to episodes
            items = attach_summaries_to_episodes(items)
            data['items'] = items

            returned_count = len(items)

            # If we got fewer results than requested, we're on the last page
            # Otherwise, assume there are more results available
            if returned_count < limit:
                # This is the last page - we got fewer results than requested
                total_count = (page - 1) * limit + returned_count
                has_next = False
            else:
                # We got a full page, assume more results exist
                # For recent episodes, there are typically many available
                estimated_total = max(10000, page * limit + 500)  # Higher estimate for recent episodes
                total_count = estimated_total
                has_next = True

            paginated_data = {
                **data,
                'pagination': {
                    'page': page,
                    'limit': limit,
                    'total_count': total_count,
                    'total_pages': (total_count + limit - 1) // limit,
                    'has_next': has_next,
                    'has_previous': page > 1,
                    'returned_count': returned_count
                }
            }

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(paginated_data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': f'API returned {response.status_code}'})
            }
    except Exception as e:
        print(f"Error in get_recent_episodes: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_podcast_details(podcast_id: str) -> Dict[str, Any]:
    """Get podcast details by ID."""
    try:
        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/podcasts/byfeedid",
            params={'id': podcast_id},
            headers=create_headers()
        )

        if response.status_code == 200:
            data = response.json()

            # Attach episode summaries to the podcast
            feed = data.get('feed')
            if feed:
                summaries = get_podcast_summaries(int(podcast_id))
                if summaries:
                    feed['episodeSummaries'] = summaries
                    feed['summarizedEpisodesCount'] = len(summaries)
                else:
                    feed['episodeSummaries'] = None
                    feed['summarizedEpisodesCount'] = 0

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Failed to get podcast details'})
            }
    except Exception as e:
        print(f"Error in get_podcast_details: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_podcast_episodes(podcast_id: str, event: Dict[str, Any]) -> Dict[str, Any]:
    """Get episodes for a podcast with pagination."""
    try:
        query_params = event.get('queryStringParameters', {}) or {}

        # Pagination parameters
        page = max(1, int(query_params.get('page', 1)))
        limit = min(max(1, int(query_params.get('limit', 20))), 100)  # Max 100 per page

        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/episodes/byfeedid",
            params={
                'id': podcast_id,
                'max': limit,
                'since': query_params.get('since'),  # Optional time filter
                'start': (page - 1) * limit if 'start' in query_params else None
            },
            headers=create_headers()
        )

        if response.status_code == 200:
            data = response.json()

            # The Podcast Index API doesn't provide total available results
            # So we estimate based on whether we got a full page
            items = data.get('items', [])

            # Attach summaries to episodes
            items = attach_summaries_to_episodes(items)
            data['items'] = items

            returned_count = len(items)

            # If we got fewer results than requested, we're on the last page
            # Otherwise, we estimate there are more results available
            if returned_count < limit:
                # This is likely the last page
                total_count = (page - 1) * limit + returned_count
                has_next = False
            else:
                # We got a full page, assume more results exist
                # For podcast episodes, episodes vary by podcast
                estimated_total = max(200, page * limit + 50)  # Moderate estimate for episodes
                total_count = estimated_total
                has_next = True

            paginated_data = {
                **data,
                'pagination': {
                    'page': page,
                    'limit': limit,
                    'total_count': total_count,
                    'total_pages': (total_count + limit - 1) // limit,
                    'has_next': has_next,
                    'has_previous': page > 1,
                    'returned_count': returned_count
                }
            }

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(paginated_data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Failed to get podcast episodes'})
            }
    except Exception as e:
        print(f"Error in get_podcast_episodes: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }

def get_episode_details(episode_id: str) -> Dict[str, Any]:
    """Get episode details by ID."""
    try:
        response = requests.get(
            f"{PODCAST_INDEX_API_URL}/episodes/byid",
            params={'id': episode_id},
            headers=create_headers()
        )

        if response.status_code == 200:
            data = response.json()

            # Attach summary to single episode
            episode = data.get('episode')
            if episode:
                episodes_list = attach_summaries_to_episodes([episode])
                if episodes_list:
                    data['episode'] = episodes_list[0]

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps(data)
            }
        else:
            return {
                'statusCode': response.status_code,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'error': 'Failed to get episode details'})
            }
    except Exception as e:
        print(f"Error in get_episode_details: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }