"""模型适配层：隔离供应商 SDK，便于离线测试替换为脚本模型。"""

import os


class DeepSeekModel:
    def __init__(self):
        from openai import OpenAI

        key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        if not key or key == "replace_with_your_key":
            raise RuntimeError("请先把 .env.example 复制为 .env，并填写 DEEPSEEK_API_KEY")
        self.model = os.getenv("MODEL_NAME", "deepseek-chat").strip() or "deepseek-chat"
        self.client = OpenAI(
            api_key=key,
            base_url="https://api.deepseek.com",
            timeout=30.0,
            max_retries=0,
        )

    def complete(self, messages, tools):
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            extra_body={"thinking": {"type": "disabled"}},
        )
        return response.choices[0].message.model_dump(
            exclude_none=True, include={"role", "content", "tool_calls"}
        )


class ScriptedModel:
    """按预设顺序返回回复，用于单元测试与离线回归。"""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append(list(messages))
        if not self.replies:
            return {"role": "assistant", "content": "（脚本已结束）"}
        return self.replies.pop(0)
