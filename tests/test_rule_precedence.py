"""The six scenarios of docs/rule-precedence.md (D-21), one test each. Also good demo material.

Use cases (docs/USE_CASES.md): UC-7 mute one noisy sender, UC-8 mute a noisy space, UC-6 notify.
The rule: the most specific rule wins (person > space > keyword > the default @mention alert);
at the same level, mute wins. 'high' = notify, 'regular' = mute / stored.
"""

from shared.rules import evaluate


def rule(id, action, match_type, value=""):
    return {"id": id, "category": {"notify": "high", "mute": "regular"}[action], "match_type": match_type,
            "value": value, "enabled": 1}


def msg(email="x@example.com", space="Team", text="hello", mentioned=False):
    return {"person_email": email, "room_title": space, "room_id": "r", "text": text, "mentioned_me": int(mentioned)}


def decide(message, rules):
    category, reason, _ = evaluate(message, rules)
    return ("notify" if category == "high" else "quiet"), reason


def test_scenario_1_mute_a_noisy_person_even_for_a_watched_keyword():
    """Watching "outage", but the monitoring bot Dave says it all day → mute Dave."""
    rules = [rule(1, "notify", "keyword", "outage"), rule(2, "mute", "sender", "dave@example.com")]
    assert decide(msg("dave@example.com", text="outage on staging"), rules) == ("quiet", "rule#2 sender=dave@example.com")
    assert decide(msg("erin@example.com", text="outage on staging"), rules)[0] == "notify"


def test_scenario_2_manager_in_a_muted_space_still_notifies():
    """Random is muted, but the manager Bob always notifies."""
    rules = [rule(1, "mute", "space", "Random"), rule(2, "notify", "sender", "bob@example.com")]
    assert decide(msg("bob@example.com", space="Random"), rules) == ("notify", "rule#2 sender=bob@example.com")
    assert decide(msg("carol@example.com", space="Random"), rules)[0] == "quiet"


def test_scenario_3_muted_company_space_silences_at_all():
    """The company-wide space uses @all a lot → mute the space."""
    rules = [rule(1, "mute", "space", "All Company")]
    assert decide(msg(space="All Company", mentioned=True), rules)[0] == "quiet"
    assert decide(msg(space="Team", mentioned=True), rules) == ("notify", "default:mention")


def test_scenario_4_muting_a_person_also_mutes_their_mentions():
    rules = [rule(1, "mute", "sender", "carol@example.com")]
    assert decide(msg("carol@example.com", mentioned=True), rules)[0] == "quiet"


def test_scenario_5_space_mute_beats_a_keyword():
    """Announcements are muted; an announcement mentions an outage → still quiet (that space is noise)."""
    rules = [rule(1, "notify", "keyword", "outage"), rule(2, "mute", "space", "Announcements")]
    assert decide(msg(space="Announcements", text="planned outage tonight"), rules)[0] == "quiet"


def test_scenario_6_same_level_mute_wins():
    """Notify "outage", mute "outage drill": a drill stays quiet, a real outage notifies."""
    rules = [rule(1, "notify", "keyword", "outage"), rule(2, "mute", "keyword", "outage drill")]
    assert decide(msg(text="outage drill at 3pm"), rules) == ("quiet", "rule#2 keyword=outage drill")
    assert decide(msg(text="real outage in EU"), rules)[0] == "notify"


def test_no_rule_means_stored_only():
    assert decide(msg(text="lunch?"), []) == ("quiet", "default")
