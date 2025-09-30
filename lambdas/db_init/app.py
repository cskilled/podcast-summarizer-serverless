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
import hashlib

def lambda_handler(event, context):
    """Initialize database tables and seed data"""

    try:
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
                password_hash = hashlib.sha256('password'.encode()).hexdigest()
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