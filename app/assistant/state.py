"""金融助手进程内会话状态。"""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any


@dataclass
class ConversationState:
    """保存槽位、最近消息和待补参数，不保存金融数据库记录。"""

    slots: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, str]] = field(default_factory=list)
    pending_intent: str | None = None
    pending_slots: list[str] = field(default_factory=list)


class ConversationStore:
    """提供线程安全的进程内会话存储；重启持久化尚未实现。"""

    def __init__(self) -> None:
        self._states: dict[str, ConversationState] = {}
        self._lock = Lock()

    def get(self, sender_id: str) -> ConversationState:
        """获取会话，不存在时创建空会话。"""
        with self._lock:
            return self._states.setdefault(sender_id, ConversationState())

    def save_turn(self, sender_id: str, user_message: str, reply: str) -> None:
        """记录最近一轮对话，仅用于后续上下文，不作为业务事实来源。"""
        with self._lock:
            state = self._states.setdefault(sender_id, ConversationState())
            state.history.extend((
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": reply},
            ))
            # 限制上下文长度，避免进程内存无限增长。
            state.history = state.history[-20:]
