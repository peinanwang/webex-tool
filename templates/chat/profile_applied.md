{#
  Reply after the proposed profile rules were saved.
  Placeholders:
    rules: the saved rules; each has id, category, match_type, value, name, many, enabled
#}
✅ Saved {{ rules | length }} rule{{ "" if rules | length == 1 else "s" }} from your focus profile:
{% for rule in rules %}
- **#{{ rule.id }}** {% include "chat/rule_phrase.md" %}

{% endfor %}
Change one on the Rules page, or describe your priorities again with `/profile <your words>`.
