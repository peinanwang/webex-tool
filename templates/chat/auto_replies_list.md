{#
  Reply to "/autoreply" or "what are my auto-replies?".
  Placeholders:
    auto_replies: list; each has id, match_type, value, reply, until, ended, enabled
    cooldown_hours: at most one auto-reply per person per space in this many hours
#}
{% if not auto_replies %}
You have no auto-replies. Try: `/autoreply 18:00 Visiting a client today, I'll reply tonight.` (the time is optional: it stops by itself then)
{% else %}
**Your auto-replies** (sent as you, starting with 🤖):
{% for ar in auto_replies %}
- **#{{ ar.id }}** {% include "chat/auto_reply_phrase.md" %}{% if not ar.enabled %} _(paused)_{% endif %}

{% endfor %}

Each person gets at most one auto-reply per space every {{ cooldown_hours }} hours. Remove one: `/autoreply delete N` · pause: `/autoreply off N`
{% endif %}
