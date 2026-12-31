{#
  One auto-reply in plain English. Used inside other templates.
  Placeholders:
    ar: the auto-reply: ar.id, ar.match_type (direct_or_mention/sender/space/keyword), ar.value, ar.reply,
        ar.until (local end time, '' = no end), ar.ended (true = past its end time), ar.enabled
#}
{% if ar.match_type == "direct_or_mention" %}when someone messages me 1:1 or @mentions me{% elif ar.match_type == "sender" %}when **{{ ar.value }}** writes{% elif ar.match_type == "space" %}when someone writes in **{{ ar.value }}**{% else %}when a message contains "**{{ ar.value }}**"{% endif %}{% if ar.until %} (until {{ ar.until }}{% if ar.ended %}, ended{% endif %}){% endif %} → reply "{{ ar.reply }}"
