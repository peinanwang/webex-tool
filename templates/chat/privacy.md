{#
  Reply to "/privacy", "/exclude <space>", "/include <space>": what may be sent to the AI.
  Placeholders:
    excluded: list of space titles never sent to the AI
    redact: true if emails, phone numbers and long numbers are hidden before sending
    usage: usage.hour, usage.max_hour, usage.day, usage.max_day (AI requests; 0 = no limit)
    max_messages: most messages sent in one request
    ai_triage: true if profile live triage is on (then every incoming message is read by the AI)
    space, excluded_now: set after /exclude or /include (may be missing)
#}
{% if space is defined %}{% if excluded_now %}🔒 **{{ space }}** will never be sent to the AI (still stored and searchable here).{% else %}🔓 **{{ space }}** may be sent to the AI again.{% endif %}

{% endif %}
**What goes to the AI**
- Only when you ask for a summary or a written answer, and only the matching messages (at most {{ max_messages }}).
- Never sent: {% if excluded %}{{ excluded | join(", ") }}{% else %}_no excluded spaces_ (add one: `/exclude HR`){% endif %}
- Emails, phone numbers and long numbers: {{ "hidden" if redact else "sent as they are" }}
- Profile live triage: {{ "**on** (every incoming message no rule matched is read by the AI)" if ai_triage else "off" }}
- AI requests: {{ usage.hour }}{% if usage.max_hour %}/{{ usage.max_hour }}{% endif %} this hour · {{ usage.day }}{% if usage.max_day %}/{{ usage.max_day }}{% endif %} today
