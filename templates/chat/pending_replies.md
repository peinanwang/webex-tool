{#
  Reply to "/pending" or "what do I still need to answer?" (no AI).
  Placeholders:
    days: how many days back
    count: how many are waiting
    messages: list; each has time, sender, space, is_direct, text
#}
{% if not count %}
✅ Nothing waiting: you've answered every 1:1 message and @mention from the last {{ days }} days.
{% else %}
**{{ count }} waiting for your answer** (1:1 messages and @mentions, last {{ days }} days):
{% for m in messages %}
- {{ m.time }} · **{{ m.sender }}**{% if not m.is_direct %} in {{ m.space }}{% endif %}: {{ m.text | truncate(140) }}
{% endfor %}
{% endif %}
