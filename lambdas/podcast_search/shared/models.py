"""
SQLAlchemy Database Models for Podcast Summarizer
"""

from sqlalchemy import Column, Integer, BigInteger, String, Text, Boolean, DateTime, ForeignKey, ARRAY, UniqueConstraint, Index
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(256))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    refresh_tokens = relationship('RefreshToken', back_populates='user', cascade='all, delete-orphan')
    subscriptions = relationship('UserSubscription', back_populates='user', cascade='all, delete-orphan')
    preferences = relationship('UserPreferredCategory', back_populates='user', cascade='all, delete-orphan')
    interactions = relationship('UserEpisodeInteraction', back_populates='user', cascade='all, delete-orphan')

    def __repr__(self):
        return f"<User(id={self.id}, email='{self.email}')>"

class Category(Base):
    __tablename__ = 'categories'

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text)

    # Relationships
    episode_categories = relationship('EpisodeSummaryCategory', back_populates='category')
    user_preferences = relationship('UserPreferredCategory', back_populates='category')

class Podcast(Base):
    __tablename__ = 'podcasts'

    id = Column(Integer, primary_key=True)
    podcast_index_id = Column(Integer, unique=True)
    title = Column(String(500))
    description = Column(Text)
    author = Column(String(255))
    image_url = Column(Text)
    feed_url = Column(Text)
    website_url = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    episodes = relationship('EpisodeSummary', back_populates='podcast')
    subscriptions = relationship('UserSubscription', back_populates='podcast')

class EpisodeSummary(Base):
    __tablename__ = 'episode_summaries'

    id = Column(Integer, primary_key=True)
    podcast_id = Column(Integer, ForeignKey('podcasts.id'))
    podcast_index_episode_id = Column(BigInteger, unique=True, nullable=False)
    title = Column(String(500))
    description = Column(Text)
    audio_url = Column(Text)
    transcript_text = Column(Text)
    summary = Column(Text)
    key_topics = Column(ARRAY(String))
    duration_seconds = Column(Integer)
    published_date = Column(DateTime)

    # Processing status
    status = Column(String(50), default='PENDING')  # PENDING, TRANSCRIBING, SUMMARIZING, COMPLETED, FAILED
    error_message = Column(Text)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime)
    processed_at = Column(DateTime)

    # S3 keys
    s3_audio_key = Column(String(500))
    s3_transcript_key = Column(String(500))
    transcription_job_name = Column(String(255))

    # User who requested this summary
    user_id = Column(Integer, ForeignKey('users.id'))

    # Relationships
    podcast = relationship('Podcast', back_populates='episodes')
    categories = relationship('EpisodeSummaryCategory', back_populates='episode')
    interactions = relationship('UserEpisodeInteraction', back_populates='episode')

    # Indexes
    __table_args__ = (
        Index('idx_episode_summaries_podcast_id', 'podcast_id'),
        Index('idx_episode_summaries_episode_id', 'podcast_index_episode_id'),
        Index('idx_episode_summaries_status', 'status'),
        Index('idx_episode_summaries_user_id', 'user_id'),
    )

    def to_dict(self):
        """Convert to dictionary for API responses"""
        return {
            'id': self.id,
            'podcast_id': self.podcast_id,
            'episode_id': self.podcast_index_episode_id,
            'title': self.title,
            'description': self.description,
            'audio_url': self.audio_url,
            'status': self.status,
            'summary': self.summary,
            'key_topics': self.key_topics,
            'error_message': self.error_message,
            'duration_seconds': self.duration_seconds,
            'published_date': self.published_date.isoformat() if self.published_date else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }

class EpisodeSummaryCategory(Base):
    __tablename__ = 'episode_summary_categories'

    episode_summary_id = Column(Integer, ForeignKey('episode_summaries.id', ondelete='CASCADE'), primary_key=True)
    category_id = Column(Integer, ForeignKey('categories.id'), primary_key=True)

    # Relationships
    episode = relationship('EpisodeSummary', back_populates='categories')
    category = relationship('Category', back_populates='episode_categories')

class UserSubscription(Base):
    __tablename__ = 'user_subscriptions'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'))
    podcast_id = Column(Integer, ForeignKey('podcasts.id', ondelete='CASCADE'))
    subscribed_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship('User', back_populates='subscriptions')
    podcast = relationship('Podcast', back_populates='subscriptions')

    # Constraints
    __table_args__ = (
        UniqueConstraint('user_id', 'podcast_id'),
        Index('idx_user_subscriptions_user_id', 'user_id'),
    )

class UserPreferredCategory(Base):
    __tablename__ = 'user_preferred_categories'

    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    category_id = Column(Integer, ForeignKey('categories.id'), primary_key=True)
    added_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship('User', back_populates='preferences')
    category = relationship('Category', back_populates='user_preferences')

class UserEpisodeInteraction(Base):
    __tablename__ = 'user_episode_interactions'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'))
    episode_summary_id = Column(Integer, ForeignKey('episode_summaries.id', ondelete='CASCADE'))
    interaction_type = Column(String(50))  # 'viewed', 'liked', 'bookmarked', 'recommended'
    interaction_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship('User', back_populates='interactions')
    episode = relationship('EpisodeSummary', back_populates='interactions')

    # Constraints
    __table_args__ = (
        UniqueConstraint('user_id', 'episode_summary_id', 'interaction_type'),
        Index('idx_user_interactions_user_id', 'user_id'),
    )

class RefreshToken(Base):
    __tablename__ = 'refresh_tokens'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'))
    token_hash = Column(String(256), unique=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime)
    is_revoked = Column(Boolean, default=False)
    device_info = Column(Text)
    ip_address = Column(String(45))

    # Relationships
    user = relationship('User', back_populates='refresh_tokens')

    # Indexes
    __table_args__ = (
        Index('idx_refresh_tokens_hash', 'token_hash'),
        Index('idx_refresh_tokens_user_id', 'user_id'),
        Index('idx_refresh_tokens_expires_at', 'expires_at'),
    )