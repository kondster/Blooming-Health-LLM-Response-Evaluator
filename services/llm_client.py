import json

from openai import AsyncOpenAI

from config import settings


_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.openai_api_key)
    return _client


class LLMClientError(Exception):
    pass


async def call_llm(
    system_prompt: str,
    user_prompt: str,
    temperature: float | None = None,
) -> dict:
    """Call OpenAI with JSON mode, retry once on invalid JSON."""
    client = get_client()
    temp = temperature if temperature is not None else settings.openai_temperature

    for attempt in range(1 + settings.openai_max_retries):
        try:
            response = await client.chat.completions.create(
                model=settings.openai_model,
                temperature=temp,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = response.choices[0].message.content
            return json.loads(content)
        except json.JSONDecodeError:
            if attempt < settings.openai_max_retries:
                continue
            raise LLMClientError(
                "LLM returned invalid JSON after retries. "
                f"Raw response: {content[:500]}"
            )
        except Exception as e:
            if attempt < settings.openai_max_retries:
                continue
            raise LLMClientError(f"LLM API call failed: {e}") from e
