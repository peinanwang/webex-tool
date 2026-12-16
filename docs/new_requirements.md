# Implement AI agent for Live Message Triage

## Context

The v1 milestone commit holds the earlier work (a bot-based setup). A field test on a restricted corporate network then showed:

- Limitations and workarounds
  1. The bot is blocked by the network, but a "Webex Integration" works. So messages are relayed through the integration. The integration does not trigger notifications, so the Python code that relays a message also sends a desktop notification to the OS.
  2. The Python server runs locally and localhost can't be exposed as a public URL, so webhooks are out. Polling is used instead: it pulls from Webex every 500 ms and saves messages to the DB.
- A relay channel forwards received messages through the integration.
- A rule-based filter decides which messages are relayed.
- An LLM chat was prototyped in the integration space: the user replies in the chat, the Python server captures it and treats it as a "query". Goal: the user chats with our AI through the Webex integration, as their Webex Assistant, to:
  - Ask for a summary
  - Check current rules
  - Set a new focus rule
  - Turn focus mode on and off
- The actual functions/tools don't exist yet.

## Next Steps / Vision

- I need to implement the actual AI feature.
- Also, i need to add a UI (web-based application). it has several tabs (maybe toggled from side), so user can open a chat interface, which is the exact copy of the Webex interface. Maybe the UI is fancier. The other tab will be triage management, so user can review messages over the day, and review the triage result. The other tab is to manage the rule applied. Other tab can be the list of daily summary
- For the non-Chat feature, I don't yet now what to be displayed and supported. Some idea:
  - user can check if the grouped/catorized chat is accurata and can mark
  - So far, i just want to support two categories (for simplicity) -- High Priority (notify user); Regular (not notifiing).
- The summarization is a tool available in the AI, user can ask for summary all the time. In addition, summary will be auto generated when 1) focus mode is turned off, and 2) at the end of the day (11:59pm) --- the end-of-day summary will be emailed by the user.

## To-Do

Help me re-vision and restructure this playaround project. Break the new project into phases as well.

Assume i have access to OpenAI API, but i might also use Claude's API.

To all response, the response should be supported by template. So later a non-technical teammate can update it to imporve the user exapreince.

Note
