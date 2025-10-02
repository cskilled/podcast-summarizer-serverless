"""fix bigint episode id

Revision ID: fix_bigint_episode_id
Revises: b4d9d4aec1e1
Create Date: 2025-09-30 16:55:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'fix_bigint_episode_id'
down_revision = 'b4d9d4aec1e1'
branch_labels = None
depends_on = None


def upgrade():
    # Change podcast_index_episode_id from Integer to BigInteger
    op.alter_column('episode_summaries', 'podcast_index_episode_id',
                    existing_type=sa.Integer(),
                    type_=sa.BigInteger(),
                    existing_nullable=False)


def downgrade():
    # Revert back to Integer
    op.alter_column('episode_summaries', 'podcast_index_episode_id',
                    existing_type=sa.BigInteger(),
                    type_=sa.Integer(),
                    existing_nullable=False)