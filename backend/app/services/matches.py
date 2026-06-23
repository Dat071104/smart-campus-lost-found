from __future__ import annotations

from datetime import datetime
from uuid import UUID
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.core.errors import ApiException
from app.models.enums import PostStatus, PostType
from app.models.post import Post
from app.models.match_candidate import MatchCandidate
from app.models.match import Match
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.notification import Notification
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.match_confirmation import MatchConfirmation


class MatchService:
    @staticmethod
    def _build_match_started_audit_log(
        actor_user_id: UUID,
        match_id: UUID,
        lost_post_id: UUID,
        found_post_id: UUID,
        candidate_id: UUID,
    ) -> AuditLog:
        return AuditLog(
            actor_user_id=actor_user_id,
            action="start_matching",
            entity_type="match",
            entity_id=match_id,
            metadata_json={
                "lost_post_id": str(lost_post_id),
                "found_post_id": str(found_post_id),
                "candidate_id": str(candidate_id),
            },
        )

    @staticmethod
    def start_match(db: Session, candidate_id: UUID, current_user: User) -> Match:
        candidate = db.get(MatchCandidate, candidate_id)
        if not candidate:
            raise ApiException(
                status_code=404,
                error_code="candidate_not_found",
                message_key="matching.errors.candidate_not_found",
            )

        if candidate.system_status != "active":
            raise ApiException(
                status_code=400,
                error_code="inactive_candidate",
                message_key="matching.errors.inactive_candidate",
            )

        source_post = candidate.source_post
        candidate_post = candidate.candidate_post

        if not source_post or not candidate_post:
            raise ApiException(
                status_code=404,
                error_code="post_not_found",
                message_key="posts.errors.not_found",
            )

        # Require candidate belongs to a source post owned by current user
        if source_post.owner_user_id != current_user.id:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )

        # Require both posts to be ACTIVE
        if source_post.status != PostStatus.ACTIVE or candidate_post.status != PostStatus.ACTIVE:
            raise ApiException(
                status_code=400,
                error_code="post_not_active",
                message_key="matching.errors.post_not_active",
            )

        # Require opposite types
        if source_post.post_type == candidate_post.post_type:
            raise ApiException(
                status_code=400,
                error_code="same_post_type",
                message_key="matching.errors.same_post_type",
            )

        # Reject same owner
        if source_post.owner_user_id == candidate_post.owner_user_id:
            raise ApiException(
                status_code=400,
                error_code="same_owner_match",
                message_key="matching.errors.same_owner",
            )

        # Score below threshold rejected (score < 50)
        if candidate.score < 50.0:
            raise ApiException(
                status_code=400,
                error_code="score_below_threshold",
                message_key="matching.errors.score_below_threshold",
            )

        # Normalize lost/found post ids regardless of source direction
        if source_post.post_type == PostType.LOST:
            lost_post_id = source_post.id
            found_post_id = candidate_post.id
        else:
            lost_post_id = candidate_post.id
            found_post_id = source_post.id

        # Prevent duplicate active match for same post pair
        existing_active = db.query(Match).filter(
            and_(
                Match.lost_post_id == lost_post_id,
                Match.found_post_id == found_post_id,
                Match.status == "active"
            )
        ).first()

        if existing_active:
            raise ApiException(
                status_code=400,
                error_code="duplicate_active_match",
                message_key="matching.errors.duplicate_active_match",
            )

        # Transaction atomic creation
        try:
            match = Match(
                lost_post_id=lost_post_id,
                found_post_id=found_post_id,
                candidate_id=candidate.id,
                status="active",
                created_by_user_id=current_user.id
            )
            db.add(match)
            db.flush()

            conversation = Conversation(
                match_id=match.id,
                status="active"
            )
            db.add(conversation)
            db.flush()

            # Create initial system message (PII-free)
            system_body = (
                "Cuộc trò chuyện được tạo từ đề xuất đã xác thực. "
                "Không chia sẻ CCCD hay MSSV đầy đủ qua chat."
            )
            system_msg = Message(
                conversation_id=conversation.id,
                sender_user_id=None,
                message_type="system",
                body=system_body
            )
            db.add(system_msg)

            # Create notification for the other participant
            recipient_id = candidate_post.owner_user_id
            notification = Notification(
                recipient_user_id=recipient_id,
                actor_user_id=current_user.id,
                notification_type="match_started",
                entity_type="conversation",
                entity_id=conversation.id,
                title_key="notifications.match_started.title",
                message_key="notifications.match_started.message",
                metadata_json={
                    "match_id": str(match.id),
                    "conversation_id": str(conversation.id),
                    "score": candidate.score
                }
            )
            db.add(notification)

            # Create audit log record
            audit = MatchService._build_match_started_audit_log(
                actor_user_id=current_user.id,
                match_id=match.id,
                lost_post_id=lost_post_id,
                found_post_id=found_post_id,
                candidate_id=candidate.id,
            )
            db.add(audit)

            # Update candidate user_action
            candidate.user_action = "started"

            db.commit()
            db.refresh(match)
            return match

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def send_text_message(
        db: Session,
        conversation_id: UUID,
        sender_user: User,
        body: str
    ) -> Message:
        conversation = db.get(Conversation, conversation_id)
        if not conversation:
            raise ApiException(
                status_code=404,
                error_code="conversation_not_found",
                message_key="chat.errors.conversation_not_found",
            )

        if conversation.status != "active":
            raise ApiException(
                status_code=400,
                error_code="conversation_closed",
                message_key="chat.errors.conversation_closed",
            )

        match = conversation.match
        lost_post = match.lost_post
        found_post = match.found_post

        # Verify participant-only access
        is_participant = (
            sender_user.id == lost_post.owner_user_id or
            sender_user.id == found_post.owner_user_id
        )
        if not is_participant:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )

        clean_body = body.strip() if body else ""
        if not clean_body:
            raise ApiException(
                status_code=400,
                error_code="empty_message",
                message_key="chat.errors.empty_message",
            )

        if len(clean_body) > 2000:
            raise ApiException(
                status_code=400,
                error_code="message_too_long",
                message_key="chat.errors.message_too_long",
            )

        try:
            # Create message
            msg = Message(
                conversation_id=conversation.id,
                sender_user_id=sender_user.id,
                message_type="text",
                body=clean_body
            )
            db.add(msg)
            db.flush()

            # Create notification for the other participant
            recipient_id = (
                found_post.owner_user_id
                if sender_user.id == lost_post.owner_user_id
                else lost_post.owner_user_id
            )

            notification = Notification(
                recipient_user_id=recipient_id,
                actor_user_id=sender_user.id,
                notification_type="new_message",
                entity_type="conversation",
                entity_id=conversation.id,
                title_key="notifications.new_message.title",
                message_key="notifications.new_message.message",
                metadata_json={
                    "conversation_id": str(conversation.id),
                    "message_id": str(msg.id)
                }
            )
            db.add(notification)

            db.commit()
            db.refresh(msg)
            return msg

        except Exception:
            db.rollback()
            raise

    @staticmethod
    def get_confirmation_status(db: Session, match_id: UUID, current_user: User) -> list[MatchConfirmation]:
        match = db.get(Match, match_id)
        if not match:
            raise ApiException(
                status_code=404,
                error_code="match_not_found",
                message_key="matching.errors.match_not_found",
            )
        # Participant check
        lost_owner_id = match.lost_post.owner_user_id
        found_owner_id = match.found_post.owner_user_id
        if current_user.id not in [lost_owner_id, found_owner_id]:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )
        return db.query(MatchConfirmation).filter(MatchConfirmation.match_id == match_id).all()

    @staticmethod
    def submit_confirmation(
        db: Session,
        match_id: UUID,
        current_user: User,
        confirmation_type: str
    ) -> Match:
        allowed_types = ["item_identity_confirmed", "handover_completed"]
        if confirmation_type not in allowed_types:
            raise ApiException(
                status_code=400,
                error_code="invalid_confirmation_type",
                message_key="matching.errors.invalid_confirmation_type",
            )

        match = db.get(Match, match_id)
        if not match:
            raise ApiException(
                status_code=404,
                error_code="match_not_found",
                message_key="matching.errors.match_not_found",
            )

        # Only active matches can receive confirmations
        if match.status != "active":
            raise ApiException(
                status_code=400,
                error_code="match_not_active",
                message_key="matching.errors.match_not_active",
            )

        # Participant check
        lost_owner_id = match.lost_post.owner_user_id
        found_owner_id = match.found_post.owner_user_id
        if current_user.id not in [lost_owner_id, found_owner_id]:
            raise ApiException(
                status_code=403,
                error_code="forbidden",
                message_key="posts.errors.forbidden",
            )

        # Check if already exists (idempotent)
        existing = db.query(MatchConfirmation).filter(
            and_(
                MatchConfirmation.match_id == match_id,
                MatchConfirmation.user_id == current_user.id,
                MatchConfirmation.confirmation_type == confirmation_type
            )
        ).first()

        if existing:
            return match

        try:
            # Create confirmation
            conf = MatchConfirmation(
                match_id=match_id,
                user_id=current_user.id,
                confirmation_type=confirmation_type
            )
            db.add(conf)
            db.flush()

            # Create audit log for confirmation
            audit_conf = AuditLog(
                actor_user_id=current_user.id,
                action="submit_confirmation",
                entity_type="match_confirmation",
                entity_id=match.id,
                metadata_json={
                    "confirmation_type": confirmation_type
                }
            )
            db.add(audit_conf)

            # Retrieve all confirmations for this match
            all_confs = db.query(MatchConfirmation).filter(MatchConfirmation.match_id == match_id).all()

            # We need 4 distinct confirmations:
            # - lost_owner: item_identity_confirmed
            # - lost_owner: handover_completed
            # - found_owner: item_identity_confirmed
            # - found_owner: handover_completed
            required = {
                (lost_owner_id, "item_identity_confirmed"),
                (lost_owner_id, "handover_completed"),
                (found_owner_id, "item_identity_confirmed"),
                (found_owner_id, "handover_completed")
            }
            actual = {(c.user_id, c.confirmation_type) for c in all_confs}

            # Check if all required confirmations exist
            is_resolved = required.issubset(actual)

            # Send system message & notification for confirmation event
            conversation = match.conversation
            if not conversation:
                conversation = db.query(Conversation).filter(Conversation.match_id == match.id).first()

            if is_resolved:
                from datetime import timezone
                # Resolve match
                match.status = "resolved"
                match.resolved_at = datetime.now(timezone.utc)

                # Resolve conversation
                if conversation:
                    conversation.status = "resolved"

                # Mark posts returned
                match.lost_post.status = PostStatus.RETURNED
                match.found_post.status = PostStatus.RETURNED

                # System message for match resolved
                if conversation:
                    resolved_msg = Message(
                        conversation_id=conversation.id,
                        sender_user_id=None,
                        message_type="system",
                        body="Xác nhận kép hoàn tất. Kết nối đã được giải quyết thành công và các bài đăng đã tự động đóng."
                    )
                    db.add(resolved_msg)

                # Notifications for both participants
                for recipient_id in [lost_owner_id, found_owner_id]:
                    actor_id = found_owner_id if recipient_id == lost_owner_id else lost_owner_id
                    notif = Notification(
                        recipient_user_id=recipient_id,
                        actor_user_id=actor_id,
                        notification_type="match_resolved",
                        entity_type="match",
                        entity_id=match.id,
                        title_key="notifications.match_resolved.title",
                        message_key="notifications.match_resolved.message",
                        metadata_json={
                            "match_id": str(match.id),
                            "conversation_id": str(conversation.id) if conversation else None
                        }
                    )
                    db.add(notif)

                # Audit log for resolution
                audit_resolve = AuditLog(
                    actor_user_id=None,
                    action="match_resolved",
                    entity_type="match",
                    entity_id=match.id,
                    metadata_json={
                        "lost_post_id": str(match.lost_post_id),
                        "found_post_id": str(match.found_post_id)
                    }
                )
                db.add(audit_resolve)

            else:
                # Add a system message in the chat that this user has submitted a confirmation
                if conversation:
                    type_str = "xác minh đồ vật" if confirmation_type == "item_identity_confirmed" else "xác nhận bàn giao"
                    role_str = "Chủ tin thất lạc" if current_user.id == lost_owner_id else "Chủ tin nhặt được"
                    body_text = f"{role_str} đã gửi {type_str}."
                    event_msg = Message(
                        conversation_id=conversation.id,
                        sender_user_id=None,
                        message_type="system",
                        body=body_text
                    )
                    db.add(event_msg)

                # Send a notification to the other participant
                other_recipient_id = found_owner_id if current_user.id == lost_owner_id else lost_owner_id
                notif = Notification(
                    recipient_user_id=other_recipient_id,
                    actor_user_id=current_user.id,
                    notification_type="confirmation_submitted",
                    entity_type="match",
                    entity_id=match.id,
                    title_key="notifications.confirmation_submitted.title",
                    message_key="notifications.confirmation_submitted.message",
                    metadata_json={
                        "match_id": str(match.id),
                        "confirmation_type": confirmation_type
                    }
                )
                db.add(notif)

            db.commit()
            db.refresh(match)
            return match

        except Exception:
            db.rollback()
            raise
