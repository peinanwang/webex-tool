{#
  Reply to "/help" (and a good first message to read).
  Placeholders:
    llm_ready: true when the AI is set up (an OpenAI key is configured)
#}
**Here's what I can do.** Ask in plain words, for example:
- "what happened in the last 3 hours?" · "what did the Tax App space talk about this week?" · "what did Bob say?"
- "who talked about the tax app progress?" · "so what's the status?" · "what do I still need to answer?"
- "notify me when Bob writes" · "mute Random" · "visiting a client until 6pm, tell people I'll reply tonight"
- "never send the HR space to the AI" · "what's my profile?"

**Quick commands** (instant, work even without AI, nothing is sent to the AI):
- `/search <words>` find messages (add `from:carol`, `in:"Tax App"`, `3h` / `2d` / `3w`, `today`; also works with `/summary`) · `/pending` waiting for your answer · `/status` today at a glance
- `/summary` last 7 days · `/summary 3h` last 3 hours · `/summary today` · `/summary held` only quiet ones
- `/rules` all rules · `/rule off 3` · `/rule on 3` · `/rule delete 3`
- `/watch` your keywords · `/watch <word>` notify me about it · `/unwatch <word>` · `/topic <subject>` (the AI picks keywords once)
- `/autoreply` your auto-replies · `/autoreply <text>` answer 1:1 messages and @mentions · `/autoreply 18:00 <text>` until 18:00 · `/autoreply off|on|delete N`
- `/profile` what you care about · `/profile <your words>` change it (the AI suggests rules) · `/profile apply` save them · `/profile explain`
- `/privacy` what goes to the AI · `/exclude <space>` never send it · `/include <space>`
- `/new` start a new chat topic · `/ping` is the app running?
{% if not llm_ready %}

_The AI isn't set up yet, so only the quick commands work right now._
{% endif %}
