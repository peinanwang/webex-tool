{#
  The layout of every summary (in chat, in the Summaries page, and in the email).
  The AI writes the content (headline, highlights, points, action items); this file decides how it looks.
  Placeholders:
    kind_label: Summary (older summaries may say While you were focused / End of day)
    period: e.g. Mon Oct 26, 09:00–17:30
    scope: held (only messages that didn't notify you) or all (everything)
    filters: filters.sender / filters.space when narrowed to one person or space (may be empty)
    counts: counts.high (notified you), counts.regular (no notification), counts.self (messages you sent)
    headline: one sentence, the most important thing
    highlights: list of key points
    action_items: list; each has what, who (who asked), due (may be empty)
    by_space: list; each has space and points (a list)
    truncated: true if there were too many messages to include them all
    total: how many messages matched · max: how many can be sent to the AI at once
    sources: what was sent to the AI (sources.messages, sources.spaces, sources.left_out = from excluded
             spaces, sources.redacted); empty when the AI wasn't used
    data_starts_at: if set, there's no data before this time
    ai_written: false if the AI was unavailable (the content is then just the latest messages)
#}
## {{ kind_label }} · {{ period }}{% if filters.get("sender") %} · from {{ filters.sender }}{% endif %}{% if filters.get("space") %} · in {{ filters.space }}{% endif %}

{{ counts.high }} notified you · {{ counts.regular }} without a notification{% if scope == "all" %} · {{ counts.self }} sent by you{% endif %}


**{{ headline }}**
{% if highlights %}

### Highlights
{% for h in highlights %}
- {{ h }}
{% endfor %}
{% endif %}
{% if action_items %}

### Action items for you
{% for a in action_items %}
- {{ a.what }} (_{{ a.who }}_{% if a.due %}, due {{ a.due }}{% endif %})
{% endfor %}
{% endif %}
{% if by_space %}

### By space
{% for s in by_space %}
**{{ s.space }}**
{% for p in s.points %}
- {{ p }}
{% endfor %}

{% endfor %}
{% endif %}
{% if truncated %}
_{{ total }} messages matched; only the newest {{ max }} are included. Ask about one person or one space for the rest._
{% endif %}
{% if data_starts_at %}
_No data on this computer before {{ data_starts_at }}._
{% endif %}
{% if sources %}
_Sent to the AI: {{ sources.messages }} message{{ "s" if sources.messages != 1 }} from {{ sources.spaces | join(", ") }}{% if sources.left_out %} ({{ sources.left_out }} from excluded spaces left out){% endif %}{% if sources.redacted %}; emails, phone numbers and long numbers hidden{% endif %}._
{% endif %}
{% if not ai_written %}
_The AI wasn't available, so this lists the latest messages instead of a written summary._
{% endif %}
