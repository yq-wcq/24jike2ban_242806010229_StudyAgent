"""确认闸门：写入草稿的生命周期由程序控制，模型无法自行确认。"""

import uuid
from dataclasses import dataclass


class DraftError(Exception):
    pass


@dataclass
class Draft:
    id: str
    payload: dict
    confirmed: bool = False
    consumed: bool = False


class ConfirmationGate:
    def __init__(self):
        self._drafts = {}

    def propose(self, payload):
        draft = Draft(uuid.uuid4().hex[:8], dict(payload))
        self._drafts[draft.id] = draft
        return draft

    def pending(self):
        return [
            draft for draft in self._drafts.values()
            if not draft.confirmed and not draft.consumed
        ]

    def confirmed(self):
        return [
            draft for draft in self._drafts.values()
            if draft.confirmed and not draft.consumed
        ]

    def confirm_all(self):
        drafts = self.pending()
        for draft in drafts:
            draft.confirmed = True
        return drafts

    def cancel_all(self):
        count = len(self._drafts)
        self._drafts.clear()
        return count

    def require_confirmed(self, draft_id):
        draft = self._drafts.get(draft_id)
        if draft is None:
            raise DraftError("草稿不存在或已失效，请重新生成待确认草稿")
        if draft.consumed:
            raise DraftError("草稿已使用，禁止重复写入")
        if not draft.confirmed:
            raise DraftError("草稿尚未得到用户确认，不能写入数据库")
        return draft

    def mark_consumed(self, draft_id):
        draft = self._drafts.get(draft_id)
        if draft is not None:
            draft.consumed = True


CANCEL_WORDS = ("取消", "不要", "不用", "算了", "拒绝", "先不", "别创建")
CONFIRM_WORDS = ("确认", "确定", "同意", "可以", "执行", "创建吧", "好的", "没问题")


def confirmation_intent(text):
    """识别用户对草稿的意图：confirm / cancel / 空字符串。

    只做关键词判断，且确认语句必须足够短，避免把“帮我创建另一个任务”
    误判为对现有草稿的确认。
    """
    content = text.strip().lower()
    if any(word in content for word in CANCEL_WORDS):
        return "cancel"
    if len(content) <= 12 and any(word in content for word in CONFIRM_WORDS):
        return "confirm"
    return ""
