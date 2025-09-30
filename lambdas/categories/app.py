import os
import json
import sys
from typing import Dict, Any

# Add shared directory to path for imports
sys.path.insert(0, '/var/task')

from shared.database import get_db
from shared.models import Category, EpisodeSummaryCategory
from sqlalchemy import func

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """Main Lambda handler for categories listing."""
    try:
        with get_db() as db:
            # Query categories with episode counts
            categories_query = db.query(
                Category.id,
                Category.name,
                Category.description,
                func.count(EpisodeSummaryCategory.episode_summary_id).label('episode_count')
            ).outerjoin(
                EpisodeSummaryCategory,
                Category.id == EpisodeSummaryCategory.category_id
            ).group_by(
                Category.id,
                Category.name,
                Category.description
            ).order_by(Category.name)

            categories = categories_query.all()

            # Format response
            formatted_categories = []
            for cat in categories:
                formatted_categories.append({
                    'id': cat.id,
                    'name': cat.name,
                    'description': cat.description,
                    'episode_count': cat.episode_count or 0
                })

            return {
                'statusCode': 200,
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({
                    'categories': formatted_categories,
                    'total_count': len(formatted_categories)
                })
            }

    except Exception as e:
        print(f"Error fetching categories: {e}")
        import traceback
        traceback.print_exc()

        # Try to initialize and seed categories on first run
        try:
            from shared.database import init_db, seed_categories
            init_db()
            seed_categories()

            # Retry the query
            with get_db() as db:
                categories = db.query(Category).order_by(Category.name).all()

                formatted_categories = []
                for cat in categories:
                    formatted_categories.append({
                        'id': cat.id,
                        'name': cat.name,
                        'description': cat.description,
                        'episode_count': 0
                    })

                return {
                    'statusCode': 200,
                    'headers': {'Content-Type': 'application/json'},
                    'body': json.dumps({
                        'categories': formatted_categories,
                        'total_count': len(formatted_categories),
                        'note': 'Database initialized with categories'
                    })
                }
        except Exception as init_error:
            print(f"Initialization error: {init_error}")

        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({'error': 'Internal server error'})
        }