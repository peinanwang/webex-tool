{#
  Reply after the focus profile is set ("/profile <text>" or in plain words): the rules the AI proposes from it.
  Nothing is saved until the user says yes (apply_focus_profile, or "/profile apply").
  Placeholders:
    profile: the profile text, as the user wrote it
    proposed: false if the AI was unavailable (then only the text was saved)
    pending: the proposal: pending.groups (each has label, keywords), pending.people (each has name, email;
             email is empty if we haven't seen that person yet), pending.spaces (each has name, title; title empty if unknown)
    profile_rules: the rules currently made from the profile (they'd be replaced)
#}
✅ Saved your focus profile:
> {{ profile }}
{% if not proposed %}

_I couldn't reach the AI to turn it into keywords right now._ Add keywords yourself with `/watch <word>`, or try again later.
{% else %}

**I'd alert you (🔔 High priority) for:**
{% for g in pending.groups %}
- **{{ g.label }}**: {{ g.keywords | join(", ") }}
{% endfor %}
{% for p in pending.people %}
- messages from **{{ p.name }}**{% if p.email %} ({{ p.email }}){% else %} _(skipped: no messages from them yet, so I don't know their email; add them by email)_{% endif %}

{% endfor %}
{% for s in pending.spaces %}
- anything in **{{ s.title or s.name }}**{% if not s.title %} _(skipped: I haven't seen this space yet)_{% endif %}

{% endfor %}

These are plain keywords: incoming messages are matched without AI.{% if profile_rules %} They replace the {{ profile_rules | length }} rules made from your earlier profile; your own rules stay.{% endif %}

Reply **yes** to save them (or `/profile apply`). To change them, describe it again.
{% endif %}
