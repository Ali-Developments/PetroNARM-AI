from datetime import datetime, timezone
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    role: str
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    tool_events: List[Dict] = Field(default_factory=list)


class ConversationSession(BaseModel):
    conversation_id: str
    user_id: Optional[str] = "engineer_default"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    active_sample_id: Optional[str] = "PW-001"
    target_end_use: str = "subsurface_reinjection"
    messages: List[ConversationMessage] = Field(default_factory=list)
    metadata: Dict = Field(default_factory=dict)


class InMemoryConversationRepository:
    """Thread-safe in-memory conversation storage for PW-ADAPT AI Engineering Agent sessions."""

    def __init__(self):
        self._sessions: Dict[str, ConversationSession] = {}

    def get_by_id(self, conversation_id: str) -> Optional[ConversationSession]:
        return self._sessions.get(conversation_id)

    def save(self, session: ConversationSession) -> ConversationSession:
        session.updated_at = datetime.now(timezone.utc)
        self._sessions[session.conversation_id] = session
        return session

    def list_all(self, limit: int = 50) -> List[ConversationSession]:
        sorted_sessions = sorted(self._sessions.values(), key=lambda s: s.updated_at, reverse=True)
        return sorted_sessions[:limit]

    def delete(self, conversation_id: str) -> bool:
        if conversation_id in self._sessions:
            del self._sessions[conversation_id]
            return True
        return False

