{#
  A written answer to a question, made by the AI from matching messages ("so what's the status of the tax app?").
  Placeholders:
    question: what the user asked
    period: the time range searched
    count: how many messages were sent to the AI
    answer: the AI's answer (empty if nothing matched)
    cited: the messages it used; each has time, sender, space, is_direct, text
    sources: what was sent (sources.messages, sources.spaces, sources.left_out, sources.redacted)
    fetched: older messages fetched from Webex first (fetched.fetched, fetched.spaces), or empty
#}
{% if not count %}
I found no messages about that ({{ period }}), so there's nothing to answer from.
{% else %}
{{ answer }}

{% if cited %}
**Based on:**
{% for m in cited %}
- {{ m.time }} · **{{ m.sender }}**{% if not m.is_direct %} in {{ m.space }}{% endif %}: {{ m.text | truncate(120) }}
{% endfor %}

{% endif %}
_Sent to the AI: {{ sources.messages }} message{{ "s" if sources.messages != 1 }} from {{ sources.spaces | join(", ") }}{% if sources.left_out %} ({{ sources.left_out }} from excluded spaces left out){% endif %}{% if sources.redacted %}; emails, phone numbers and long numbers hidden{% endif %}._
{% endif %}
