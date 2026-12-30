{#
  The automatic reply sent AS YOU into the space where someone wrote to you (when one of your auto-replies matches).
  Keep the "🤖" at the very start: it tells people this wasn't typed by you, and the app never answers a
  message that starts with it (so two people using the app don't auto-reply to each other forever).
  Placeholders:
    reply: the text you set for this auto-reply
    sender: who wrote to you (full name)
    first_name: their first name
    is_direct: true in a 1:1 conversation
#}
🤖 **Auto-reply**{% if not is_direct and first_name %} to {{ first_name }}{% endif %}: {{ reply }}
