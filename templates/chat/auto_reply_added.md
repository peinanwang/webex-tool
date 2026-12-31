{#
  Reply after an auto-reply is added.
  Placeholders:
    ar: the new auto-reply (id, match_type, value, reply, until, ended, enabled)
    preview: the exact message people will get
#}
✅ Auto-reply **#{{ ar.id }}**: {% include "chat/auto_reply_phrase.md" %}.

They'll see:
> {{ preview }}

It's sent as you. Pause it with `/autoreply off {{ ar.id }}`, remove it with `/autoreply delete {{ ar.id }}`.
