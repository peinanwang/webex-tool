{#
  Reply to "/ping": shows that Webex Assist is running on the laptop.
  Placeholders:
    seconds: seconds since it last checked Webex for new messages (None = not checked yet)
    error: the last error talking to Webex, or empty
#}
🟢 Online{% if seconds is not none %}: last checked Webex {{ seconds }} s ago{% endif %}.{% if error %} ⚠️ Last error: {{ error }}{% endif %}
