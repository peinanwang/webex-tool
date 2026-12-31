{#
  Shown above the reply when a new chat topic starts by itself (D-23: limits on follow-ups).
  Placeholders:
    reason: turns (too many follow-ups) or time (the topic is old)
    turns: the follow-up limit · minutes: the time limit
#}
_🆕 New topic: {% if reason == "turns" %}the last one reached {{ turns }} follow-ups{% else %}the last one started over {{ minutes }} minutes ago{% endif %}, so I'm starting fresh. Mention the details again if you need them._
