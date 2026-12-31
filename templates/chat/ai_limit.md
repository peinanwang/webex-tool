{#
  Shown when the AI usage cap is reached (D-23). Quick commands keep working.
  Placeholders:
    reason: e.g. "hourly limit of 20 AI requests reached"
    usage: usage.hour, usage.max_hour, usage.day, usage.max_day
#}
⏳ {{ reason[:1] | upper }}{{ reason[1:] }} ({{ usage.hour }}/{{ usage.max_hour }} this hour, {{ usage.day }}/{{ usage.max_day }} today). The quick commands still work: `/search` · `/pending` · `/rules` · `/status` · `/help`
