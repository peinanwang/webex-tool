{#
  Reply after an auto-reply is paused, turned back on, or deleted.
  Placeholders:
    ar: the auto-reply (id, match_type, value, reply, focus_only, enabled)
    action: "paused", "on", or "deleted"
#}
{% if action == "deleted" %}🗑 Deleted auto-reply #{{ ar.id }}.{% elif action == "paused" %}⏸ Paused auto-reply #{{ ar.id }}.{% else %}▶️ Auto-reply #{{ ar.id }} is back on.{% endif %}
