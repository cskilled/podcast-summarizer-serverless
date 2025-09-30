"""
Database connection and session management using SQLAlchemy
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.pool import NullPool
from contextlib import contextmanager

# Database configuration from environment variables
DB_HOST = os.environ.get('DB_HOST', 'bedrockwsdbinstance.chuow2w8yox8.us-west-2.rds.amazonaws.com')
DB_NAME = os.environ.get('DB_NAME', 'postgres')
DB_USER = os.environ.get('DB_USER', 'bedrockuser')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'PodcastDB2024')
DB_PORT = os.environ.get('DB_PORT', '5432')

# Create database URL
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Create engine with connection pooling disabled for Lambda
# Lambda handles connection pooling at the container level
engine = create_engine(
    DATABASE_URL,
    poolclass=NullPool,  # Disable connection pooling for Lambda
    echo=False,  # Set to True for SQL query logging
    connect_args={
        'connect_timeout': 10,
        'options': '-c statement_timeout=30000'  # 30 second statement timeout
    }
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Thread-safe session for Lambda
Session = scoped_session(SessionLocal)

@contextmanager
def get_db():
    """
    Provide a transactional scope for database operations.
    Usage:
        with get_db() as db:
            user = db.query(User).filter_by(email=email).first()
    """
    session = Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

def init_db():
    """Initialize database tables"""
    from .models import Base
    Base.metadata.create_all(bind=engine)

def seed_categories():
    """Seed the categories table with initial data"""
    from .models import Category

    categories_data = [
        ('Technology', 'Technology, programming, software, and innovation'),
        ('Business', 'Business, entrepreneurship, finance, and economics'),
        ('Health', 'Health, wellness, fitness, and medical topics'),
        ('Education', 'Educational content, learning, and skill development'),
        ('Comedy', 'Comedy, humor, and entertainment'),
        ('True Crime', 'True crime stories and investigations'),
        ('News', 'Current events, politics, and world news'),
        ('Sports', 'Sports news, commentary, and analysis'),
        ('Science', 'Science, research, and discoveries'),
        ('History', 'Historical events, figures, and analysis'),
        ('Arts', 'Art, music, literature, and creative content'),
        ('Society & Culture', 'Social issues, culture, and human interest'),
        ('Personal Development', 'Self-improvement, motivation, and productivity'),
        ('Gaming', 'Video games, gaming culture, and esports'),
        ('Music', 'Music discussion, analysis, and interviews'),
        ('Fiction', 'Fiction storytelling and audio dramas'),
        ('Religion & Spirituality', 'Religious and spiritual topics'),
        ('Food', 'Food, cooking, and culinary topics'),
        ('Travel', 'Travel stories, tips, and destinations'),
        ('Parenting', 'Parenting advice and family topics')
    ]

    with get_db() as db:
        for name, description in categories_data:
            # Check if category exists
            existing = db.query(Category).filter_by(name=name).first()
            if not existing:
                category = Category(name=name, description=description)
                db.add(category)

        db.commit()
        print(f"✅ Seeded {len(categories_data)} categories")