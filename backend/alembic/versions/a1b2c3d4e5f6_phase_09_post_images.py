"""phase_09_post_images

Revision ID: a1b2c3d4e5f6
Revises: 84962a814e07
Create Date: 2026-06-24 07:20:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '84962a814e07'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'post_images',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('owner_user_id', sa.UUID(), nullable=False),
        sa.Column('post_id', sa.UUID(), nullable=True),
        sa.Column('conversation_id', sa.UUID(), nullable=True),
        sa.Column('message_id', sa.UUID(), nullable=True),
        sa.Column('storage_key', sa.String(length=255), nullable=False),
        sa.Column('original_filename', sa.String(length=500), nullable=True),
        sa.Column('content_type', sa.String(length=100), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column(
            'scope',
            sa.String(length=50),
            nullable=False,
            server_default='private',
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ['conversation_id'], ['conversations.id'],
            name=op.f('fk_post_images_conversation_id_conversations'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['message_id'], ['messages.id'],
            name=op.f('fk_post_images_message_id_messages'),
            ondelete='SET NULL',
        ),
        sa.ForeignKeyConstraint(
            ['owner_user_id'], ['users.id'],
            name=op.f('fk_post_images_owner_user_id_users'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['post_id'], ['posts.id'],
            name=op.f('fk_post_images_post_id_posts'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_post_images')),
        sa.UniqueConstraint('storage_key', name=op.f('uq_post_images_storage_key')),
    )
    op.create_index(op.f('ix_post_images_conversation_id'), 'post_images', ['conversation_id'], unique=False)
    op.create_index(op.f('ix_post_images_created_at'), 'post_images', ['created_at'], unique=False)
    op.create_index(op.f('ix_post_images_message_id'), 'post_images', ['message_id'], unique=False)
    op.create_index(op.f('ix_post_images_owner_user_id'), 'post_images', ['owner_user_id'], unique=False)
    op.create_index(op.f('ix_post_images_post_id'), 'post_images', ['post_id'], unique=False)
    op.create_index(op.f('ix_post_images_scope'), 'post_images', ['scope'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_post_images_scope'), table_name='post_images')
    op.drop_index(op.f('ix_post_images_post_id'), table_name='post_images')
    op.drop_index(op.f('ix_post_images_owner_user_id'), table_name='post_images')
    op.drop_index(op.f('ix_post_images_message_id'), table_name='post_images')
    op.drop_index(op.f('ix_post_images_created_at'), table_name='post_images')
    op.drop_index(op.f('ix_post_images_conversation_id'), table_name='post_images')
    op.drop_table('post_images')
