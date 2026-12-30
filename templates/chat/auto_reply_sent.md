{#
  Notice in your Webex Assistant space and the UI after the app auto-replied for you.
  Placeholders:
    auto_reply_id: which auto-reply was used
    sender: who it answered
    space: the space name
    is_direct: true in a 1:1 conversation
    reply: the text that was sent
#}
🤖 Auto-replied to **{{ sender }}**{% if not is_direct %} in **{{ space }}**{% endif %} (auto-reply #{{ auto_reply_id }}).
