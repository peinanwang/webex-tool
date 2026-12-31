{#
  Reply to "would I get notified if ...?" (a dry run with the current rules).
  Placeholders:
    category: high (it would notify) or regular (no notification)
    reason: which rule decided, or "default" / "default:mention"
    decided_by: rule or default
    ai_would_decide: true if no rule matches and profile live triage would decide for real
    text: the sample message
    sender: the sample sender email
    space: the sample space
#}
{% if category == "high" %}🔔 That would **notify** you{% elif decided_by == "rule" %}🔕 That would be **muted** (stored, no notification){% else %}📥 That would be **stored** without a notification{% endif %}, because {% if decided_by == "rule" %}{{ reason }} decides{% elif reason == "default:mention" %}you're @mentioned and no rule says otherwise{% else %}no rule matches{% endif %}.
{% if ai_would_decide %}

_No rule matches, so for a real message the AI would decide (profile live triage is on)._
{% endif %}
