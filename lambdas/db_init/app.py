"""
Database initialization Lambda function
This can be invoked to create all tables and seed initial data
"""

import json
import sys
import os

# Add shared directory to path
sys.path.insert(0, '/var/task')

from shared.database import engine, get_db, init_db, seed_categories
from shared.models import Base, User, Category
import bcrypt

def run_migrations():
    """Run database migrations"""
    try:
        from sqlalchemy import text

        print("Running migration: Fix BIGINT for episode IDs and seed categories...")

        with engine.connect() as conn:
            # Fix BIGINT
            print("Altering podcast_index_episode_id to BIGINT...")
            conn.execute(text("ALTER TABLE episode_summaries ALTER COLUMN podcast_index_episode_id TYPE BIGINT"))
            conn.commit()
            print("✅ Column altered to BIGINT")

            # Seed categories
            print("Seeding categories...")
            categories = [
                ('Technology', 'Technology and software development podcasts'),
                ('Business', 'Business, entrepreneurship, and finance podcasts'),
                ('Health', 'Health, fitness, and wellness podcasts'),
                ('Education', 'Educational and learning podcasts'),
                ('Comedy', 'Comedy and humor podcasts'),
                ('True Crime', 'True crime and mystery podcasts'),
                ('News', 'News and current affairs podcasts'),
                ('Sports', 'Sports and athletics podcasts'),
                ('Science', 'Science and research podcasts'),
                ('History', 'History and historical events podcasts'),
                ('Arts', 'Arts, design, and creativity podcasts'),
                ('Society & Culture', 'Society, culture, and philosophy podcasts'),
                ('Personal Development', 'Self-improvement and personal growth podcasts'),
                ('Gaming', 'Gaming and esports podcasts'),
                ('Music', 'Music and music industry podcasts'),
                ('Fiction', 'Fiction and storytelling podcasts'),
                ('Religion & Spirituality', 'Religion, spirituality, and faith podcasts'),
                ('Food', 'Food, cooking, and culinary podcasts'),
                ('Travel', 'Travel and adventure podcasts'),
                ('Parenting', 'Parenting and family podcasts')
            ]

            for name, description in categories:
                conn.execute(text(
                    "INSERT INTO categories (name, description) VALUES (:name, :description) ON CONFLICT (name) DO NOTHING"
                ), {"name": name, "description": description})

            conn.commit()
            print(f"✅ {len(categories)} categories seeded")

        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'message': 'Migrations completed successfully',
                'migrations_applied': [
                    'Fixed podcast_index_episode_id to BIGINT',
                    'Seeded 20 podcast categories'
                ]
            })
        }

    except Exception as e:
        print(f"Migration error: {e}")
        import traceback
        traceback.print_exc()
        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'error': 'Migration failed',
                'details': str(e)
            })
        }

def lambda_handler(event, context):
    """Initialize database tables and seed data"""

    try:
        # Check if we should run migrations
        if event.get('migrate', False):
            print("Running database migrations...")
            return run_migrations()

        print("Starting database initialization...")

        # Check if we should drop existing tables (from event parameter)
        drop_existing = event.get('drop_existing', False)

        if drop_existing:
            print("⚠️  Dropping all existing tables...")
            Base.metadata.drop_all(bind=engine)
            print("✅ All tables dropped")

        # Create all tables using SQLAlchemy models
        print("Creating tables...")
        Base.metadata.create_all(bind=engine)
        print("✅ All tables created successfully from SQLAlchemy models")

        # Seed categories
        print("Seeding categories...")
        seed_categories()

        # Create a demo user for testing
        print("Creating demo user...")
        with get_db() as db:
            # Check if demo user exists
            demo_user = db.query(User).filter_by(email='demo@example.com').first()
            if not demo_user:
                # Use bcrypt to hash password (same as auth Lambda)
                salt = bcrypt.gensalt()
                password_hash = bcrypt.hashpw('password'.encode('utf-8'), salt).decode('utf-8')
                demo_user = User(
                    email='demo@example.com',
                    password_hash=password_hash
                )
                db.add(demo_user)
                db.commit()
                print("✅ Demo user created")
            else:
                print("Demo user already exists")

        # Get statistics
        with get_db() as db:
            user_count = db.query(User).count()
            category_count = db.query(Category).count()

            # Get category list
            categories = db.query(Category).order_by(Category.name).all()
            category_list = [{'id': c.id, 'name': c.name} for c in categories]

        return {
            'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'message': 'Database initialized successfully',
                'statistics': {
                    'users': user_count,
                    'categories': category_count
                },
                'categories': category_list,
                'demo_credentials': {
                    'email': 'demo@example.com',
                    'password': 'password'
                }
            })
        }

    except Exception as e:
        print(f"Error initializing database: {e}")
        import traceback
        traceback.print_exc()

        return {
            'statusCode': 500,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps({
                'error': 'Database initialization failed',
                'details': str(e)
            })
        }