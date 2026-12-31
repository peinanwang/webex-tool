{#
  Reply to "/help" (and a good first message to read).
  Placeholders:
    llm_ready: true when the AI is set up (an OpenAI key is configured)
#}
**Here's what I can do.** Ask in plain words, for example:
- "notify me when Bob writes" · "mute Random" · "always notify me when I'm @mentioned"
- "what did Carol say today?" · "what did I miss?" · "summarize everything since Monday" · "email me that"
- "Carol's last message was actually important" · "what do you think is important to me?"

**Quick commands** (instant, work even without AI):
- `/status` today at a glance
- `/profile` what I pay attention to · `/profile <your words>` describe what is urgent (the AI suggests keyword rules) · `/profile apply` save them · `/profile explain` how the AI reads it
- `/watch` your keywords · `/watch <word>` always notify me about it · `/unwatch <word>` · `/topic <subject>` (the AI picks keywords once)
- `/rules` all rules · `/rule off 3` · `/rule on 3` · `/rule delete 3`
- `/summary` today's messages without a notification · `/summary all` everything today
- `/autoreply` your auto-replies · `/autoreply <text>` answer 1:1 messages and @mentions with it · `/autoreply 18:00 <text>` until 18:00 · `/autoreply off|on|delete N`
{% if not llm_ready %}

_The AI isn't set up yet, so only the quick commands work right now._
{% endif %}
