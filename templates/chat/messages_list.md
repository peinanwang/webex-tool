{#
  Reply to a message search ("who talked about the tax app?", "what did Carol say today?").
  Nothing here was sent to the AI.
  Placeholders:
    period: the time range searched, e.g. Mon Oct 26
    count: how many are listed · total: how many matched in all
    terms: the words searched for (may be empty)
    filters: filters.sender / filters.space when narrowed (may be empty)
    messages: list; each has time, sender, space, is_direct, text, category (high/regular/self), matched (words found)
    fetched: if older messages were fetched from Webex first: fetched.spaces, fetched.fetched (count),
             fetched.capped (stopped early), fetched.error; empty otherwise
#}
{% if fetched and fetched.fetched %}
_Fetched {{ fetched.fetched }} older message{{ "s" if fetched.fetched != 1 }} from Webex ({{ fetched.spaces | join(", ") }}){% if fetched.capped %}, stopped early: name one space to go further back{% endif %}._

{% elif fetched and fetched.error %}
_Couldn't fetch older messages from Webex ({{ fetched.error }}), so this only covers what's on this computer._

{% endif %}
{% if count == 0 %}
No messages found{% if terms %} with {{ terms | join(", ") }}{% endif %}{{ " from " ~ filters.get("sender") if filters and filters.get("sender") }}{{ " in " ~ filters.get("space") if filters and filters.get("space") }} ({{ period }}).
{% else %}
**{{ count }}{% if total > count %} of {{ total }}{% endif %} message{{ "" if total == 1 else "s" }}**{% if terms %} about {{ terms | join(", ") }}{% endif %}{{ " from " ~ filters.get("sender") if filters and filters.get("sender") }}{{ " in " ~ filters.get("space") if filters and filters.get("space") }} ({{ period }}):
{% for m in messages %}
- {{ m.time }} · **{{ m.sender }}**{% if not m.is_direct %} in {{ m.space }}{% endif %}: {{ m.text | truncate(160) }}{% if m.category == "self" %} _(you)_{% endif %}

{% endfor %}
{% if terms %}
_Found on this computer; nothing was sent to the AI. Want a short written answer from these? Just ask (that sends them to the AI)._
{% endif %}
{% endif %}
