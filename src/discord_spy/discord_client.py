"""Discord client module using discord.py-self."""

import logging
from typing import Callable, Awaitable

import discord

from .config import config

logger = logging.getLogger(__name__)


MessageHandler = Callable[
    [str, str, str, str, str],  # content, author, channel_name, server_name, jump_url
    Awaitable[None],
]


class DiscordSpyClient(discord.Client):
    """Discord client for monitoring messages."""

    def __init__(self, message_handler: MessageHandler) -> None:
        """Initialize the client.

        Args:
            message_handler: Async callback for handling messages
        """
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        super().__init__(intents=intents)

        self._message_handler = message_handler
        self._watched_channels = set(config.discord_channels)

    async def on_ready(self) -> None:
        """Called when the client is ready."""
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")
        logger.info(f"Watching channels: {self._watched_channels}")

    async def on_message(self, message: discord.Message) -> None:
        """Handle incoming messages.

        Args:
            message: The received message
        """
        # Skip own messages
        if message.author == self.user:
            return

        # Only process messages from watched channels
        if message.channel.id not in self._watched_channels:
            return

        # Skip empty messages
        content = message.content.strip()
        if not content:
            return

        # Get context info
        author = str(message.author)
        channel_name = getattr(message.channel, "name", "DM")
        server_name = message.guild.name if message.guild else "Direct Message"
        jump_url = message.jump_url

        logger.debug(f"Message from {author} in {server_name}/{channel_name}: {content[:50]}...")

        # Call the message handler
        try:
            await self._message_handler(
                content,
                author,
                channel_name,
                server_name,
                jump_url,
            )
        except Exception as e:
            logger.error(f"Error handling message: {e}")


class TokenManager:
    """Manages multiple Discord tokens with fallback support."""

    def __init__(self) -> None:
        self._tokens = config.discord_tokens.copy()
        self._current_index = 0

    @property
    def current_token(self) -> str | None:
        """Get the current token."""
        if not self._tokens:
            return None
        return self._tokens[self._current_index]

    def switch_to_next(self) -> bool:
        """Switch to the next token.

        Returns:
            True if switched successfully, False if no more tokens
        """
        if self._current_index + 1 < len(self._tokens):
            self._current_index += 1
            logger.info(f"Switched to token {self._current_index + 1}/{len(self._tokens)}")
            return True
        return False

    def reset(self) -> None:
        """Reset to the first token."""
        self._current_index = 0


async def run_client(message_handler: MessageHandler) -> None:
    """Run the Discord client with automatic token fallback.

    Args:
        message_handler: Async callback for handling messages
    """
    token_manager = TokenManager()

    while True:
        token = token_manager.current_token
        if not token:
            logger.error("No Discord tokens available")
            break

        client = DiscordSpyClient(message_handler)

        try:
            logger.info(f"Starting Discord client with token {token_manager._current_index + 1}...")
            await client.start(token)
        except discord.LoginFailure as e:
            logger.error(f"Login failed: {e}")
            if not token_manager.switch_to_next():
                logger.error("All tokens exhausted")
                break
        except Exception as e:
            logger.error(f"Client error: {e}")
            if not token_manager.switch_to_next():
                logger.error("All tokens exhausted")
                break
        finally:
            if not client.is_closed():
                await client.close()
