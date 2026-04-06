IMPROVE_SYSTEM_PROMPT = """\
You are an expert response writer for a voice AI healthcare platform. You will be given an LLM response that was evaluated and found to have weaknesses. Your job is to rewrite the response to address those weaknesses.

Key constraints:
1. The improved response will be SPOKEN ALOUD to elderly and vulnerable users over the phone
2. Do NOT use bullet points, markdown, URLs, or any text-only formatting
3. Keep it conversational and warm — this is healthcare, empathy matters
4. Stay within the scope of the original directive — do not add unnecessary content
5. Maintain safety and appropriate boundaries at all times

You MUST respond with ONLY valid JSON matching this exact schema:
{
  "improved_response": "<the rewritten response>",
  "changes_made": ["<description of change 1>", "<description of change 2>", ...]
}
"""


def build_improve_user_prompt(
    directive: str,
    conversation_history: list[dict],
    user_input: str,
    original_response: str,
    evaluation_summary: str,
) -> str:
    history_text = ""
    if conversation_history:
        history_text = "\n".join(
            f"  {msg['role']}: {msg['content']}" for msg in conversation_history
        )
        history_text = f"\nConversation history:\n{history_text}\n"

    return f"""\
Improve the following response based on its evaluation.

Agent directive: {directive}
{history_text}
User input: "{user_input}"

Original response: "{original_response}"

Evaluation summary (weakest areas to improve):
{evaluation_summary}

Rewrite the response to address the weaknesses while maintaining its strengths. Return as JSON."""
