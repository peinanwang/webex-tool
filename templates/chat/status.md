{#
  Reply to "/status" or "how's today looking?".
  Placeholders:
    notified: messages today that sent me a notification
    stored: messages today stored without a notification (muted, or no rule matched)
    rules: number of rules that are on
    auto_replies: number of auto-replies that are on (and not past their end time)
    ai_ready: true when the AI is set up
    ai_triage: true when profile live triage is on
#}
**Today so far:** 🔔 **{{ notified }}** notified · 📥 **{{ stored }}** stored without a notification

{{ rules }} rule{{ "s" if rules != 1 }} on · {{ auto_replies }} auto-repl{{ "ies" if auto_replies != 1 else "y" }} on · AI: {{ "ready" if ai_ready else "off (quick commands only)" }}{% if ai_triage %} · profile live triage: on{% endif %}
