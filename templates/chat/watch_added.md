{#
  Reply after "/watch <word>" or "/topic <phrase>".
  Placeholders:
    rule: the rule (rule.id, rule.match_type, rule.value, rule.name: the topic, empty for a plain keyword)
    already: true if it was already being watched
#}
{% if already %}👀 Already watching {% else %}👀 Now watching {% endif %}{% if rule.name %}the topic **{{ rule.name }}**: messages containing any of {{ rule.value }}{% elif rule.match_type == "topic" %}the topic **{{ rule.value }}** (judged by AI){% else %}the keyword "**{{ rule.value }}**"{% endif %} are 🔔 High priority (rule #{{ rule.id }}).
{% if rule.name and not already %}

Missing a word? Add it on the Rules page, or `/watch <word>`.
{% endif %}
