# mina-telegram-bot

Community bot for the Telegram group "Ai".

- Telegram bot: @mina_v_community_bot
- Reads group messages through the Bot API and replies only when it is named.
- Never answers another bot.
- Runs as a long-polling loop on GitHub Actions, restarted every 6 hours.

The bot token lives in the repository secret `BOT_TOKEN` and is never stored in the code.
