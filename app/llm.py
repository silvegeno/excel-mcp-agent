import httpx


class LLMError(Exception):
    pass


class LLMClient:
    def __init__(self, settings):
        self.settings = settings
        self.client = httpx.AsyncClient(base_url=settings.llm_base_url, proxy=settings.llm_proxy or None, timeout=settings.llm_timeout)

    async def complete(self, messages, tools):
        try:
            response = await self.client.post("chat/completions", headers={"Authorization": f"Bearer {self.settings.llm_api_key}"}, json={"model": self.settings.llm_model, "messages": messages, "tools": tools, "tool_choice": "auto", "temperature": 0, "max_tokens": self.settings.llm_max_tokens})
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            content = message.get("content")
            calls = message.get("tool_calls")
            if content is not None and not isinstance(content, str):
                raise ValueError()
            normalized = []
            for call in calls or []:
                normalized.append({"id": call["id"], "type": "function", "function": {"name": call["function"]["name"], "arguments": call["function"]["arguments"]}})
            return {"role": "assistant", "content": content, "tool_calls": normalized or None}
        except Exception as exc:
            raise LLMError(f"LLM недоступен: {type(exc).__name__}") from None

    async def aclose(self):
        await self.client.aclose()
