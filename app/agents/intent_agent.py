from app.schemas.models import UserIntent
from app.prompts.intent_prompt import INTENT_PROMPT
from openai import OpenAI
import json

client = OpenAI()

def extract_user_intent(
    user_input: str,
    system_prompt: str = INTENT_PROMPT,
    session_context: list[dict] | None = None
) -> UserIntent:

    context = {
        "current_request": user_input,
        "recent_session": session_context or [],
    }

    response = client.responses.parse(
        model="gpt-4o-mini",
        input=[
            {
                "role": "system",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content": json.dumps(context),
            },
        ],
        text_format=UserIntent,
    )

    if response.output_parsed is None:
        raise ValueError(
            "Failed to parse UserIntent."
        )

    return response.output_parsed
