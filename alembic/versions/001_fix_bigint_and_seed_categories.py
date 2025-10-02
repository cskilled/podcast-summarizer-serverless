"""Fix BIGINT and seed categories

Revision ID: 001
Revises: 
Create Date: 2025-09-30

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Fix BIGINT for episode IDs
    op.execute("ALTER TABLE episode_summaries ALTER COLUMN podcast_index_episode_id TYPE BIGINT")
    
    # Seed categories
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
        op.execute(f"INSERT INTO categories (name, description) VALUES ('{name}', '{description}') ON CONFLICT (name) DO NOTHING")


def downgrade():
    op.execute("ALTER TABLE episode_summaries ALTER COLUMN podcast_index_episode_id TYPE INTEGER")
    op.execute("DELETE FROM categories WHERE name IN ('Technology', 'Business', 'Health', 'Education', 'Comedy', 'True Crime', 'News', 'Sports', 'Science', 'History', 'Arts', 'Society & Culture', 'Personal Development', 'Gaming', 'Music', 'Fiction', 'Religion & Spirituality', 'Food', 'Travel', 'Parenting')")
