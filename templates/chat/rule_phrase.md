{#
  One rule in plain English. Used inside other templates (rules list, rule added, ...).
  Placeholders:
    rule: the rule: rule.id, rule.category (high = notify, regular = mute), rule.match_type, rule.value, rule.enabled,
          rule.name (a readable name, e.g. a topic; may be empty), rule.many (true if value lists several keywords)
#}
{% if rule.match_type == "sender" %}messages from **{{ rule.value }}**{% elif rule.match_type == "space" %}anything in **{{ rule.value }}**{% elif rule.match_type == "keyword" and rule.get("name") %}messages about **{{ rule.get("name") }}** (any of: {{ rule.value }}){% elif rule.match_type == "keyword" and rule.get("many") %}messages containing any of "**{{ rule.value }}**"{% elif rule.match_type == "keyword" %}messages containing "**{{ rule.value }}**"{% elif rule.match_type == "mention" %}when I'm **@mentioned**{% else %}anything about **{{ rule.value }}** _(judged by AI)_{% endif %} → {% if rule.category == "high" %}🔔 **Notify**{% else %}🔕 **Mute**{% endif %}
