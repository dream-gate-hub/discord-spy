"""AI filter module using pydantic-ai."""

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIModel
from pydantic_ai.providers.openai import OpenAIProvider

from .config import config


class FilterResult(BaseModel):
    """Result of message filtering."""

    matched: bool
    summary: str
    translation: str
    tags: list[str]


def create_filter_agent() -> Agent[None, FilterResult]:
    """Create the AI filter agent."""
    system_prompt = f"""You are a message filter. Analyze the given Discord message and determine if it matches the user's criteria.

User's filter criteria:
{config.filter_prompt}

Based on the message content, return:
- matched: true if the message matches the criteria, false otherwise
- summary: A brief summary of the message in Chinese (1-2 sentences). If matched, highlight why it's relevant.
- translation: A full translation of the message content into Chinese.
- tags: A list of relevant tags (e.g. ['coding', 'bug', 'feature']). Include 'coding' if the content discusses HTML, API, tech, app development, HTML roles, or gameplay mechanics.

Always respond in Chinese for the summary and translation."""

    # Create model with optional base_url
    if config.openai_base_url:
        model = OpenAIModel(
            config.openai_model,
            provider=OpenAIProvider(
                base_url=config.openai_base_url,
                api_key=config.openai_api_key,
            ),
        )
    else:
        model = OpenAIModel(
            config.openai_model,
            provider=OpenAIProvider(api_key=config.openai_api_key),
        )

    return Agent(
        model,
        output_type=FilterResult,
        system_prompt=system_prompt,
    )


async def filter_message(
    agent: Agent[None, FilterResult],
    content: str,
    author: str,
    channel_name: str,
    server_name: str,
) -> FilterResult:
    """Filter a message using the AI agent.

    Args:
        agent: The pydantic-ai agent
        content: Message content
        author: Message author name
        channel_name: Channel name
        server_name: Server/guild name

    Returns:
        FilterResult with matched status and summary
    """
    prompt = f"""Message from Discord:
- Server: {server_name}
- Channel: {channel_name}
- Author: {author}
- Content: {content}"""

    result = await agent.run(prompt)
    return result.output
