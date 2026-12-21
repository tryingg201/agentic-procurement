"""Optional throttling for live ablation experiments."""
import os
import time

from app.procurement.llm import ChatModel


class AblationChatModel(ChatModel):
    def chat(self, messages, tools):
        delay = float(os.getenv("LLM_CALL_DELAY_SECONDS", "0"))
        if delay > 0:
            time.sleep(delay)
        return super().chat(messages, tools)
