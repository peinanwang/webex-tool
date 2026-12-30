{#
  One auto-reply in plain English. Used inside other templates.
  Placeholders:
    ar: the auto-reply: ar.id, ar.match_type (direct_or_mention/sender/space/keyword), ar.value, ar.reply,
        ar.focus_only (true = only while focus is on), ar.enabled
#}
{% if ar.match_type == "direct_or_mention" %}when someone messages me 1:1 or @mentions me{% elif ar.match_type == "sender" %}when **{{ ar.value }}** writes{% elif ar.match_type == "space" %}when someone writes in **{{ ar.value }}**{% else %}when a message contains "**{{ ar.value }}**"{% endif %}{% if ar.focus_only %} (while focus is on){% endif %} → reply "{{ ar.reply }}"
