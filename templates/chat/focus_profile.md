{#
  Reply to "/profile" (or "what's my focus profile?"), and after the profile is changed.
  Shows everything the assistant pays attention to besides who-sent-it rules.
  Placeholders:
    profile: the focus profile text (what's urgent for you, in your words; used by the AI)
    updated: true right after it was changed
    ai_triage_on: true if AI triage is running
    keywords: watched keywords; each has id, value, category, enabled
    topics: watched topics; each has id, value, name (the topic), category, enabled
    profile_rules: rules made from the profile; each has id, category, match_type, value, name, many, enabled
    pending: a proposal waiting for "yes" (or empty)
    corrections: how many messages you've reviewed
#}
{% if updated %}✅ Updated. {% endif %}**What I pay attention to**

**Your focus profile:**
> {{ profile }}
{% if profile_rules %}

**Rules made from it:**
{% for rule in profile_rules %}
- {% include "chat/rule_phrase.md" %}{% if not rule.enabled %} _(paused)_{% endif %}

{% endfor %}
{% endif %}
{% if pending %}

_A new proposal is waiting: reply **yes** or `/profile apply` to save it._
{% endif %}

**Watched keywords** (whole words): {% if keywords %}{% for k in keywords %}"{{ k.value }}"{% if not k.enabled %} _(paused)_{% endif %}{{ ", " if not loop.last else "" }}{% endfor %}{% else %}none yet. Add one with `/watch outage`{% endif %}

**Watched topics**: {% if topics %}{% for t in topics %}{{ t.name or t.value }}{% if not t.enabled %} _(paused)_{% endif %}{{ ", " if not loop.last else "" }}{% endfor %}{% else %}none yet. Add one with `/topic the Q3 launch`{% endif %}

{% if ai_triage_on %}

_AI triage is on: messages no rule matches are also judged by the AI (one call per message), which has learned from {{ corrections }} correction{{ "" if corrections == 1 else "s" }} you made in Triage._
{% else %}

_Only your rules and keywords decide (no AI reads incoming messages)._
{% endif %}

Change it: `/profile <your words>` · See how the AI reads it: `/profile explain`
