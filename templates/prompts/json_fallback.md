{#
  Added to the instructions only for local models (USE_LOCAL_LLM=true). Some local models don't
  call the function they're asked to call, so this tells them to answer with plain JSON instead.
  Users never see this.
  Placeholders:
    function: the function the model should call, e.g. submit_triage
    keys: the JSON keys the answer must have, e.g. ["category", "reason"]
#}
Answer by calling the function `{{ function }}`. If you can't call functions, reply with only one JSON object and no other text, with these keys: {{ keys | join(", ") }}.
