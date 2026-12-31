{#
  Posted in the Webex Assistant space (if it's on) when the laptop app starts and when it quits normally,
  so someone on a phone can see whether it's running. (If the laptop sleeps or crashes, no "offline"
  note is posted: /ping is the sure check.)
  Placeholders:
    online: true when starting, false when quitting
#}
{% if online %}🟢 Webex Assist is online on your computer.{% else %}⚪ Webex Assist is offline. Questions you send here are answered when it starts again.{% endif %}
