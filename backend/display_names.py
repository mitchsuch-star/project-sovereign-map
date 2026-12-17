"""Single source of truth for all internal→display name translations.

All display maps live here.  Backend modules import from here.
Never return raw internal names to the frontend.

R7 — Architecture Refactoring Session 6.
"""

import re
from backend.errors import report

# ============================================================================
# ACTION DISPLAY — player-facing verb form (3rd person present)
# Source: executor.py _ACTION_DISPLAY_NAMES
# ============================================================================

ACTION_DISPLAY = {
    "attack": "attacks",
    "move": "moves to",
    "defend": "defends",
    "fortify": "fortifies",
    "unfortify": "abandons fortification",
    "form_square": "forms square",
    "break_square": "breaks square",
    "drill": "drills",
    "stance_change": "changes stance",
    "retreat": "retreats to",
    "wait": "holds position",
    "recruit": "recruits",
    "scout": "scouts",
    "hold": "holds",
    "build": "builds",
    "repair": "repairs",
    "garrison": "garrisons",
    "bombardment": "bombards",
    "charge": "charges",           # R18: cavalry charge
    "restrain": "restrains",       # R18: restrain reckless cavalry
    "cancel": "cancels order",     # R18: cancel strategic order
    "economy": "reviews finances", # R18: economy info command
    "diplomatic_ultimatum": "delivers ultimatum to",  # PL-14
    "diplomatic_ask_return": "asks for a province back from",  # DD-1 S8 (SFR-D42)
    "diplomatic_bid": "bids for the allegiance of",            # DD-1 S8 (SFR-D40)
    "make_amends": "offers amends to",                # B-B7 (spec §8.6.1)
    "set_war_purpose": "sets war purpose against",    # WPS-A
    "repudiate_bargain": "repudiates bargain with",  # WB-C
    "propose_common_peace": "opens settlement with",  # Imperial Settlement
    "open_settlement": "opens settlement with",       # Godot wizard action
    "request_terms": "requests terms from",           # SC-30 / Slice G1
    "grant_dotation": "is endowed with",              # ES-7 (Economy S7)
    "grant_pension": "is granted a rente",            # ES-7 second pass (§0.6.8)
    "revoke_pension": "has his rente withdrawn",      # ES-7 second pass (§0.6.8)
    "recruit_marshal": "commissions",                 # Marshal Recruitment (v3.2)
    "purchase_levy": "buys substitutes",              # IQ-1 SW-1
    "recall_marshal": "recalls",                      # FA-S9-D1 (slice 14)
    "grant_region_to_vassal": "cedes territory to",   # VS-3 (Vassal Depth)
    "sponsor_design": "sponsors",                     # AI-2b (D5-2)
    "buy_off_design": "buys off",                     # AI-2b (D5-1)
    "guarantee_nation": "guarantees",                 # AI-2b (D5-3)
    "bind_to_war": "binds to the war",                # PC-R7 (ii) part 3 (the bond)
    "build_fleet": "lays down a ship",                # DEF-5 naval (NV-0)
    "set_fleet_posture": "orders the fleet to",       # DEF-5 naval (NV-0)
    "naval_expedition": "embarks an expedition to",   # DEF-5 naval (NV-2)
    "naval_diversion": "orders the grand diversion",  # DEF-5 naval (NV-3)
    "summon_congress": "summons the Congress of Paris",      # GE-3 (ENDGAME_PLAN §2.3)
    "proclaim_design": "proclaims a road of the Empire",     # VP-1 (S14b part 2)
    "decree_act": "decrees an Act of the Empire",            # VP-1 (S14b part 3)
    "army": "orders the roll of an army",                    # row IC, directives (a named army)
    "set_war_goal": "names the goal of the war",             # row IC, directives (the war goal)
    "recognition_sweetener": "lays a sweetener before",     # GE-3 (ENDGAME_PLAN §2.4)
    "enact_law": "enacts",                                  # SR-5r RF-1 (REFORMS_SPEC §2)
    "decree_edict": "decrees an edict",                     # RE-6 (RECURRING_EVENTS_SPEC §16 "RE-6")
    "repeal_law": "repeals",                                # SR-5r RF-1 (R4)
}

# ============================================================================
# NATION DISPLAY — player-facing names for multi-word internal nation keys
# Internal nation keys are single tokens; three read wrong raw (R7). Mirrors
# Godot's Utils.NATION_DISPLAY_NAMES — keep the two maps in sync.
# ============================================================================

NATION_DISPLAY = {
    "Ottoman": "Ottoman Empire",
    "PapalStates": "Papal States",
    "KingdomOfItaly": "Kingdom of Italy",
    # NA-6c: the Class C carve tags. Unlike Godot, this chokepoint has no
    # camelCase fallback — an unauthored tag passes through RAW, so
    # "DuchyOfWarsaw" would reach the player verbatim in backend prose.
    "DuchyOfWarsaw": "Duchy of Warsaw",
    "RomanRepublic": "Roman Republic",
    # "Normandy" is deliberately ABSENT, mirroring Godot: it is also a
    # PROVINCE name on this map, and a carved Normandy always resolves its
    # player-facing name through the formation identity override anyway.
    # DY-6 (DYNAMISM_SPEC.md §6): the crowns' compound tags. "Hungary" and
    # "Finland" are ABSENT for Normandy's reason (both are province names);
    # "Westphalia" and "Illyria" are single tokens the override renders.
    "KingdomOfNaples": "Kingdom of Naples",
    "DuchyOfMilan": "Duchy of Milan",
}


def display_nation(nation: str) -> str:
    """Return the player-facing name for an internal nation key."""
    return NATION_DISPLAY.get(nation, nation)


# Row FUN, FUN-1 (November 25, 2026): a court whose name is a title reads with
# its article inside a sentence ("it belongs to the Ottoman Empire", "ask the
# Papal States") — a plain name never does ("Austria", "Bavaria").
_TITLED_NAME_WORDS = ("Empire", "States", "Kingdom", "Duchy", "Republic", "Confederation",
                      "Electorate", "Netherlands", "Provinces", "Porte")


def display_nation_in_sentence(nation: str) -> str:
    """The player-facing name as it stands inside a sentence: "the Ottoman
    Empire", "the Kingdom of Naples", but "Austria"."""
    shown = display_nation(nation)
    if shown and not shown.lower().startswith("the ") \
            and any(word in shown.split() for word in _TITLED_NAME_WORDS):
        return "the " + shown
    return shown


# PR-2: the nation adjective refuses to coin — the pre-fix derivation coined
# a word from any tag at all.


# ============================================================================
# NATION ADJECTIVES — "the French fleet", never "the France fleet"
# The SINGLE source (R7). `ai/strategic_parser.py` reads the same table for
# the parse side, so a nation added in one place is understood in both.
# ============================================================================

NATION_DEMONYMS = {
    "britain": "british",
    "france": "french",
    "spain": "spanish",
    "sweden": "swedish",
    "denmark": "danish",
    "naples": "neapolitan",
    "netherlands": "dutch",
    "holland": "dutch",
    "ottoman": "ottoman",
    "portugal": "portuguese",
    "switzerland": "swiss",
    "saxony": "saxon",
    "piedmont": "piedmontese",
    "hesse": "hessian",
    "papalstates": "papal",
    "kingdomofitaly": "italian",
    # PR-2 (playtest re-score, September 12 2026): the NA-6c carve tags mint
    # REAL runtime nations, so they reach every consumer of this table. The
    # derivation gave "Duchyofwarsawian" / "Romanrepublician" / "Polandian".
    # PR-2b (review round, September 12 2026): LOWERCASE, like every other
    # value here. `nation_adjective` capitalises for prose, while
    # `strategic_parser._nation_demonyms` reads the SAME table and matches
    # case-sensitively against a lower-cased line — so a capitalised value
    # is structurally dead on the parse side ("the Warsaw army" resolved to
    # nothing while "the Polish corps" resolved to Poland).
    "duchyofwarsaw": "warsaw",
    "romanrepublic": "roman",
    "poland": "polish",
    "normandy": "norman",
    # PR-2b: `Ireland` is the fourth `formable_nations` entry and was missed
    # — and its shape (all-alpha, no internal capital) is exactly what
    # `_tag_shape_defeats_derivation` CANNOT catch, so it coined
    # "Irelandian" and reached the Trafalgar line and the naval diorama.
    "ireland": "irish",
    # DY-6 (DYNAMISM_SPEC.md §6): the crowns' tags — real runtime nations
    # once erected, so they reach every consumer of this table.
    "kingdomofnaples": "neapolitan",
    "westphalia": "westphalian",
    "hungary": "hungarian",
    "illyria": "illyrian",
    "finland": "finnish",
    "duchyofmilan": "milanese",
    "freeireland": "irish",
}

# PR-2: a tag the table does not hold and whose SHAPE the -n/-ian derivation
# cannot handle — anything carrying an internal capital, a space or a
# non-letter. `nation_adjective` returns the display NAME for these rather
# than a coined word, so a nation added to the game without a table row
# degrades to "the Kingdom of Italy fleet" (clumsy) instead of
# "the Kingdomofitalyian fleet" (broken).
def _tag_shape_defeats_derivation(nation: str) -> bool:
    raw = str(nation or "")
    if not raw:
        return False
    if not raw.isalpha():
        return True
    return any(ch.isupper() for ch in raw[1:])


def nation_adjective(nation: str) -> str:
    """The adjectival form, capitalised for prose: France → French,
    Austria → Austrian, Prussia → Prussian. Regular nations derive
    (-a → +'n', else +'ian'), which is why the table only holds the
    irregulars."""
    base = str(nation or "").lower()
    if not base:
        return ""
    demonym = NATION_DEMONYMS.get(base)
    if demonym is None:
        if _tag_shape_defeats_derivation(nation):
            # PR-2c (review round): `display_nation` alone returns an
            # UNAUTHORED tag verbatim, so the promised "the Kingdom of Italy
            # fleet" degradation only held for tags already in the table.
            # `humanize_entity_name` splits camelCase, which is the whole
            # point of the fallback.
            named = display_nation(nation)
            return named if named != nation else humanize_entity_name(nation)
        demonym = base + "n" if base.endswith("a") else base + "ian"
    return demonym[:1].upper() + demonym[1:]


def nation_office(nation: str, office: str) -> str:
    """"the Austrian court", "the Ottoman ambassador".

    SFR-D14 (v) (SF-RR3, October 21, 2026): the envoy's receipt spliced the
    court's TAG as its adjective — "Talleyrand departs for the Austria
    court" — and an envoy with no name read "the KingdomOfItaly
    ambassador". The office takes the nation's adjective."""
    return f"the {nation_adjective(nation)} {office}"


# ============================================================================
# OBJECTION DISPLAY — gerund form for objection context
# Source: campaign_log.py _OBJECTION_DISPLAY
# ============================================================================

OBJECTION_DISPLAY = {
    "attack": "attacking",
    "move": "moving",
    "defend": "defending",
    "fortify": "fortifying",
    "unfortify": "abandoning fortification",
    "form_square": "forming square",
    "break_square": "breaking square",
    "drill": "drilling",
    "stance_change": "changing stance",
    "retreat": "retreating",
    "wait": "waiting",
    "recruit": "recruiting",
    "scout": "scouting",
    "hold": "holding",
    "build": "building",
    "repair": "repairing",
    "garrison": "garrisoning",
    "bombardment": "bombarding",
    "charge": "charging",           # R18
    "restrain": "restraining",      # R18
    "cancel": "cancelling order",   # R18
    "economy": "reviewing finances",# R18
    "diplomatic_ultimatum": "issuing ultimatum",  # PL-14
    "diplomatic_ask_return": "asking for a province back",   # DD-1 S8 (no objections)
    "diplomatic_bid": "bidding for an allegiance",           # DD-1 S8 (no objections)
    "make_amends": "offering amends",              # B-B7 (no marshal objections in v0.1)
    "set_war_purpose": "setting war purpose",      # WPS-A
    "repudiate_bargain": "repudiating bargain",   # WB-C
    "propose_common_peace": "opening settlement",  # Imperial Settlement
    "open_settlement": "opening settlement",       # Godot wizard action
    "request_terms": "requesting terms",            # SC-30 / Slice G1
    "grant_dotation": "receiving an estate",        # ES-7 (no objections in v1)
    "grant_pension": "receiving a rente",           # ES-7 second pass (no objections in v1)
    "revoke_pension": "losing his rente",           # ES-7 second pass (no objections in v1)
    "recruit_marshal": "commissioning a marshal",   # Marshal Recruitment (no objections in v1)
    "purchase_levy": "buying substitutes",         # IQ-1 SW-1 (no objections)
    "recall_marshal": "recalling a marshal from the desk",  # FA-S9-D1
    "grant_region_to_vassal": "ceding territory",   # VS-3 (no objections in v1)
    "sponsor_design": "sponsoring a design",        # AI-2b (no objections in v1)
    "buy_off_design": "buying off a design",        # AI-2b (no objections in v1)
    "guarantee_nation": "pledging a guarantee",     # AI-2b (no objections in v1)
    "bind_to_war": "binding an ally to the war",    # PC-R7 (ii) part 3 (no objections)
    "build_fleet": "laying down a ship",            # DEF-5 naval (no objections in v1)
    "set_fleet_posture": "re-tasking the fleet",    # DEF-5 naval (no objections in v1)
    "naval_expedition": "embarking on the transports",  # DEF-5 naval (no objections in v1)
    "naval_diversion": "the grand diversion",       # DEF-5 naval (no objections in v1)
    "summon_congress": "summoning the Congress of Paris",  # GE-3 (the Emperor's own act — no objections)
    "proclaim_design": "proclaiming a road of the Empire",  # VP-1 (the Emperor's own act — no objections)
    "decree_act": "decreeing an Act of the Empire",        # VP-1 part 3 (a purchase — no objections)
    "army": "ordering the roll of an army",                # row IC (the player's own list — no objections)
    "set_war_goal": "naming the goal of the war",          # row IC (the player's own aim — no objections)
    "recognition_sweetener": "offering a sweetener for recognition",  # GE-3 (no objections)
    "enact_law": "enacting a law",       # SR-5r RF-1 (an act of state — no objections)
    "decree_edict": "decreeing an edict",  # RE-6 (a purchase — no objections)
    "repeal_law": "repealing a law",     # SR-5r RF-1 (no objections)
}

# ============================================================================
# DEFIANCE DISPLAY — past tense for defiance context
# Source: campaign_log.py _DEFIANCE_DISPLAY
# ============================================================================

DEFIANCE_DISPLAY = {
    "attack": "attacked",
    "move": "moved",
    "defend": "defended",
    "fortify": "fortified",
    "unfortify": "abandoned fortification",
    "form_square": "formed square",
    "break_square": "broke square",
    "drill": "drilled",
    "stance_change": "changed stance",
    "retreat": "retreated",
    "wait": "waited",
    "recruit": "recruited",
    "scout": "scouted",
    "hold": "held position",
    "build": "built",
    "repair": "repaired",
    "garrison": "garrisoned",
    "bombardment": "bombarded",
    "charge": "charged",             # R18
    "restrain": "restrained",        # R18
    "cancel": "cancelled order",     # R18
    "economy": "reviewed finances",  # R18
    "diplomatic_ultimatum": "issued ultimatum",  # PL-14
    "diplomatic_ask_return": "asked for a province back",   # DD-1 S8 (no defiance)
    "diplomatic_bid": "bid for an allegiance",              # DD-1 S8 (no defiance)
    "make_amends": "offered amends",             # B-B7 (no marshal defiance in v0.1)
    "set_war_purpose": "set war purpose",         # WPS-A
    "repudiate_bargain": "repudiated bargain",   # WB-C
    "propose_common_peace": "opened settlement",  # Imperial Settlement
    "open_settlement": "opened settlement",       # Godot wizard action
    "request_terms": "requested terms",            # SC-30 / Slice G1
    "grant_dotation": "received an estate",        # ES-7 (no defiance in v1)
    "grant_pension": "received a rente",           # ES-7 second pass (no defiance in v1)
    "revoke_pension": "lost his rente",            # ES-7 second pass (no defiance in v1)
    "recruit_marshal": "commissioned a marshal",   # Marshal Recruitment (no defiance in v1)
    "purchase_levy": "bought substitutes",         # IQ-1 SW-1 (no defiance)
    "recall_marshal": "recalled a marshal",        # FA-S9-D1
    "grant_region_to_vassal": "ceded territory",   # VS-3 (no defiance in v1)
    "sponsor_design": "sponsored a design",        # AI-2b (no defiance in v1)
    "buy_off_design": "bought off a design",       # AI-2b (no defiance in v1)
    "guarantee_nation": "pledged a guarantee",     # AI-2b (no defiance in v1)
    "bind_to_war": "bound an ally to the war",     # PC-R7 (ii) part 3 (no defiance)
    "build_fleet": "laid down a ship",             # DEF-5 naval (no defiance in v1)
    "set_fleet_posture": "re-tasked the fleet",    # DEF-5 naval (no defiance in v1)
    "naval_expedition": "embarked an expedition",  # DEF-5 naval (no defiance in v1)
    "naval_diversion": "ordered the diversion",    # DEF-5 naval (no defiance in v1)
    "summon_congress": "summoned the Congress of Paris",   # GE-3 (no defiance)
    "proclaim_design": "proclaimed a road of the Empire",   # VP-1 (no defiance)
    "decree_act": "decreed an Act of the Empire",          # VP-1 part 3 (no defiance)
    "army": "ordered the roll of an army",                 # row IC (no defiance)
    "set_war_goal": "named the goal of the war",           # row IC (no defiance)
    "recognition_sweetener": "offered a sweetener for recognition",  # GE-3 (no defiance)
    "enact_law": "enacted a law",        # SR-5r RF-1 (no defiance)
    "decree_edict": "decreed an edict",  # RE-6 (no defiance)
    "repeal_law": "repealed a law",      # SR-5r RF-1 (no defiance)
}

# ============================================================================
# W6-8 ESTATE CHOICE DISPLAY — player-facing labels for the conquered-estate
# resolution (the second capture choice). Choice tokens, not parser actions.
# ============================================================================

ESTATE_CHOICE_DISPLAY = {
    "confiscate": "Confiscate the estate",
    "respect": "Respect the title",
}


# ============================================================================
# STRATEGIC ORDER DISPLAY — player-facing names for strategic order types
# Source: ledger.py _ORDER_DISPLAY_NAMES (R15 centralization)
# ============================================================================

STRATEGIC_ORDER_DISPLAY = {
    "MOVE_TO": "March",
    "PURSUE": "Pursue",
    "HOLD": "Hold",
    "SUPPORT": "Support",
}


def get_strategic_display(order_type: str) -> str:
    """Return player-facing name for a strategic order type."""
    return STRATEGIC_ORDER_DISPLAY.get(order_type, order_type.replace("_", " ").title())


# ============================================================================
# PROPOSAL TYPE DISPLAY — treaty/proposal type labels
# Source: diplomatic_dialogue.py PROPOSAL_TYPE_DISPLAY
# ============================================================================

PROPOSAL_TYPE_DISPLAY = {
    "peace": "Peace Treaty",
    "alliance": "Full Alliance",
    "non_aggression": "Non-Aggression Pact",
    "open_borders": "Open Borders Agreement",
    "defensive_alliance": "Defensive Alliance",
    "armistice": "Armistice",
    "armistice_losing": "Armistice",
    "armistice_stalemate": "Armistice",
    "armistice_winning": "Armistice",
    "vassalage": "Vassalage",
    "opportunistic": "Non-Aggression Pact",
    "harsh_peace": "Harsh Peace Treaty",  # R18: AI-generated harsh peace proposals
    # T3-4 (§13.2 R5): P8-Aim — a court holding its war's object offers peace
    # on it (stable P-rule label; the terms type underneath is "peace")
    "aim_peace": "Peace on the War's Object",
    "broker_peace": "Brokered Peace",  # AI-4b (§4.2b): mediate a third-party war
    # DDB-2 (DDB-D8): an ally's offensive war asks France to join (a letter)
    "call_to_arms": "Call to Arms",
    # S14c (docs/EVENTS_SPEC.md §3.4 seam 8): an authored letter of the record
    "moment_letter": "A Moment of History",
    "ultimatum_demand": "Ultimatum",  # PL-14
    # W6-10: the P3 relation-band gift ask (stable P-rule label; the terms
    # type underneath is non_aggression or open_borders)
    "friendly_gift": "Gift of Friendship",
    # AI-2 (AI_INTENT_SPEC §4.2): the intent-driven asks (stable P-rule
    # labels; the terms type underneath is a legal treaty state)
    "design_purchase": "Treaty of Cession",
    "sell_neutrality": "Purchase of Neutrality",
    # AI-5 (§4.5): a bandwagoning minor offers its own crown — the
    # Confederation of the Rhine step, chosen rather than imposed.
    "offer_vassalage": "Offer of Submission",
    # IQ-7 "The Client's Petition": a loyal satellite (loyalty ≥ 60) asks
    # its lord for a province or for relief from tribute. Rides the
    # incoming-proposal transport under the stable P-rule label
    # `vassal.CLIENT_PETITION_TYPE`; never "petition" alone, which is the
    # Jealousy channel's word. IQ-7 review [14]/[23]/[31] (R10): NO article
    # — this was the only row carrying one, and the shared templates add
    # their own ("an a client's petition proposal", "Switzerland's a
    # client's petition offer"). The popup header keeps its own string.
    "client_petition": "Client's Petition",
    # OCT27-D9 (S14i): an allied court asks France for its home province
    # back — a letter, Return / Keep. NO article (the rule above).
    "province_return_ask": "Request for a Home Province",
    # GE-3 "The Congress of Paris" (ENDGAME_PLAN §2.4): a great power's
    # answer to the summons is read through the acceptance formula for a
    # proposal type `recognition` — the order the Emperor asks Europe to
    # sign. NO article, the `client_petition` rule above.
    "recognition": "Recognition of the Order",
}

# ============================================================================
# DIALOGUE TYPE DISPLAY — what is holding the player's attention
# Used when a surface has to REFUSE because another dialogue owns the active
# slot. Naming the obstacle is the whole point: "Settle it before answering
# the lesser courts" was measured live against an invisible advisory, and an
# instruction the player cannot act on reads as a soft-lock.
# ============================================================================

DIALOGUE_TYPE_DISPLAY = {
    "advisory": "Talleyrand's counsel",
    "feasibility": "a feasibility review",
    "mission": "a diplomatic mission",
    "terms_guidance": "the terms you are drafting",
    "proposal_confirm": "a proposal awaiting your confirmation",
    "proposal_execute": "a proposal awaiting your confirmation",
    "proposal_options": "a proposal awaiting your choice",
    "pushback_confirm": "a proposal awaiting your confirmation",
    "ultimatum_demand_wizard": "the ultimatum you are drafting",
    "ultimatum_confirm": "an ultimatum awaiting your confirmation",
    "conflict_alert": "an alliance conflict",
    "command_clarification": "an unanswered question from your staff",
    "settlement_confirm": "the settlement under review",
    "settlement_pair_substitute_confirm": "the settlement under review",
    # In NO taxonomy set, but a real production producer
    # (`settlement_staging`) and therefore a real blocker — without a row
    # here the refusal would ship the raw key title-cased to the player (R7).
    "settlement_scope_replace_confirm": "the settlement under review",
    "war_purpose_selection": "a war purpose yet to be declared",
    "force_declare_war_confirmation": "a declaration of war awaiting your word",
    "force_break_treaty_confirmation": "a treaty you are about to break",
    "commitment_paradox": "a contradiction in our commitments",
    "alliance_paradox": "a contradiction in our commitments",
    "sabotage_confrontation": "a confrontation in the chancery",
    "vassal_rebellion_imminent": "a satellite on the edge of revolt",
}

CLAUSE_TYPE_DISPLAY = {
    "peace": "Peace",
    "gold_lump": "Gold payment",
    "gold_indemnity": "Gold indemnity",
    "gold_per_turn": "Gold per turn",
    "territory_cede": "Territory cession",
    "territory_return": "Territory return",
    "territory": "Territory cession",
    "forced_alliance": "Forced alliance",
    "prisoner_return": "Prisoner return",  # W6-7 Marshal Fates (ransom)
    "vassalage": "Vassalage",
    "subjugation": "Subjugation",
    "liberation": "Liberation",
    "action_point": "Action point concession",
    "ap_per_turn": "Action point concession",
    "ap_reduction": "Action point reduction",
    "unit_trade": "Military units",
    "open_borders": "Open borders",
    "protection": "Protection guarantee",
    "protection_promised": "Protection guarantee",
    # AI-2d (Stage C): the sell-neutrality bond, DISCLOSED at decision
    # time (pin 23 — accepting binds France out of the payer's war;
    # entering it later is reneging).
    "neutrality_compact": "Neutrality compact — France stays OUT of their war (entering it later is reneging)",
    "continental_system_lifted": "Continental System lifted",
    "manpower_infantry": "Infantry manpower",
    "infantry_manpower": "Infantry manpower",
    "manpower_cavalry": "Cavalry reserves",
    "cavalry_manpower": "Cavalry reserves",
    "manpower_artillery": "Artillery reserves",
    "artillery_manpower": "Artillery reserves",
    "war_bargain": "War bargain",
    # VS-5 / NA-6c: the two dependency clauses that mint or move a court.
    # Both were reaching the title-case fallback ("Vassal Transfer" /
    # "Create Client") — flat, non-diegetic, and in NA-6c's case actively
    # misleading about what happens.
    "vassal_transfer": "Vassal transferred",
    "create_client": "Client state erected",
    # The Tilsit clause (Score Finish Step 7; SCORE_FINISH_SPEC §6.6).
    "continental_system_join": "Joins the Continental System",
    # PC-R7 (ii): ruling J's compensation clause.
    "territory_compensate": "Compensation",
    # GE-3: a beaten great power's peace offer during the sitting carries
    # the recognition clause (`ai_diplomacy`, the Congress sue arm) — the
    # popup reads "Clause: Recognition of the Congress of Paris", never the
    # title-cased key.
    "congress_recognition": "Recognition of the Congress of Paris",
}

PROPOSAL_TYPE_SUMMARY_DISPLAY = {
    "armistice": "Armistice (cease hostilities temporarily)",
    "armistice_losing": "Armistice (cease hostilities temporarily)",
    "armistice_stalemate": "Armistice (cease hostilities temporarily)",
    "armistice_winning": "Armistice (cease hostilities temporarily)",
    "peace": "Peace Treaty (end state of war)",
    "non_aggression": "Non-Aggression Pact (agree not to attack)",
    "open_borders": "Open Borders Agreement (free military passage)",
    "alliance": "Full Alliance (mutual military cooperation)",
    "defensive_alliance": "Defensive Alliance (mutual defense pact)",
    "ultimatum_demand": "Ultimatum",
}

# ============================================================================
# DIPLOMATIC STATE DISPLAY — title case for UI labels
# Source: diplomacy.py _STATE_DISPLAY_NAMES
# ============================================================================

STATE_DISPLAY = {
    "WAR": "At War",
    "ARMISTICE": "Armistice",
    "PEACE": "Peace",
    "OPEN_BORDERS": "Open Borders",
    "NON_AGGRESSION": "Non-Aggression",
    "DEFENSIVE_ALLIANCE": "Defensive Alliance",
    "ALLIANCE": "Alliance",
    "VASSAL": "Vassal",
}

# ============================================================================
# DIPLOMATIC STATE NARRATIVE — lowercase narrative form (Talleyrand's voice)
# Source: diplomatic_advisory.py _STATE_DISPLAY
# ============================================================================

STATE_NARRATIVE_DISPLAY = {
    "WAR": "at war",
    "ARMISTICE": "under armistice",
    "PEACE": "at peace",
    "OPEN_BORDERS": "sharing open borders",
    "NON_AGGRESSION": "bound by non-aggression",
    "DEFENSIVE_ALLIANCE": "in defensive alliance",
    "ALLIANCE": "allied",
    "VASSAL": "our vassal",
}

# ============================================================================
# MISSION DISPLAY (IQ-4 "The Cabinet Is Visible") — the R7 chokepoint for the
# diplomatic mission type keys. MISSION_TYPE_DISPLAY names a running mission
# ("Courting"); MISSION_ROW_DISPLAY names the Cabinet row that starts one.
# ============================================================================

MISSION_TYPE_DISPLAY = {
    "IMPROVE_RELATIONS": "Improving Relations",
    "COURT_NATION": "Courting",
    "GATHER_INTEL": "Gathering Intel",
    "UNDERMINE_ALLIANCE": "Undermining Alliance",
    "REASSURE_ALLY": "Reassuring Ally",
}

MISSION_ROW_DISPLAY = {
    "IMPROVE_RELATIONS": "Improve Relations",
    "COURT_NATION": "Court",
    "GATHER_INTEL": "Gather Intel",
    "UNDERMINE_ALLIANCE": "Undermine Alliance",
    "REASSURE_ALLY": "Reassure Ally",
}

# ============================================================================
# FEEDBACK STRINGS — acceptance formula factor explanations
# Source: diplomacy.py FEEDBACK_STRINGS
# ============================================================================

FEEDBACK_STRINGS = {
    "relation_modifier": {
        "negative": "deep-seated hostility",
        "positive": "goodwill between our nations",
    },
    "war_score_modifier": {
        "negative": "our military position is weak",
        "positive": "our military dominance",
    },
    "deal_balance": {
        "negative": "insufficient concessions",
        "positive": "generous terms",
    },
    "personality_modifier": {
        "negative": "personal opposition from their diplomat",
        "positive": "diplomatic rapport",
    },
    "diplomat_skill_bonus": {
        "negative": "their diplomat outmaneuvered us",
        "positive": "Talleyrand's superior skill",
    },
    "base_disposition": {
        "negative": "fundamental resistance to this type of agreement",
        "positive": "natural willingness to negotiate",
    },
    "special_desire_bonus": {
        "negative": "their specific strategic interests were not addressed",
        "positive": "we addressed their core strategic interest",
    },
    "hegemony_target_mod": {
        "negative": "the weight of the bloc pressing against them",
        "positive": "balance of power across Europe",
    },
    "bilateral_betrayal_mod": {
        "negative": "their memory of our broken commitments",
        "positive": "a clean bilateral slate with them",
    },
    "grievance_modifier": {
        # B-B4 §8.8.9 + §9.3. Grievance flags land on defensive-call
        # refusals and persist until repaired via Make Amends (grievance
        # variant). "Abandoned alliance" is the player-facing phrase used
        # consistently across spec + parser disambiguation + ledger row.
        "negative": "their grievance over abandoned alliances",
        "positive": "no grievance over abandoned alliances",
    },
    "bargain_value_mod": {
        "negative": "no war bargain offered",
        "positive": "a war bargain sweetens the deal",
    },
    # WAR_SETTLEMENT_ALLY_PARTICIPATION_SPEC §14.3 (D1) — gratitude
    # acceptance bonus from a recently rewarded ally.
    "settlement_gratitude_mod": {
        "negative": "no recent settlement reward from us",
        "positive": "the recent settlement reward they remember",
    },
    # W6-8 (Spoils of War) — the conqueror honored one of their marshals'
    # titles on occupied estate soil.
    "respected_estate_mod": {
        "negative": "no honored titles between our courts",
        "positive": "the marshal's title we chose to respect",
    },
    # IQ-4 (PR-D3) — the Court's Favour: turns Talleyrand has spent courting
    # the target. Never negative; the negative text exists for the
    # component-key completeness pin.
    "court_favour_mod": {
        "negative": "no courtship at their court",
        "positive": "the months Talleyrand has spent at their court",
    },
    # FUN-2 (row FUN, "conquest with a cost") — a court whose fear of France
    # fell under the line and took it out of the league. Never negative; the
    # negative text exists for the component-key completeness pin.
    "fear_faded_mod": {
        "negative": "their fear of France still holds",
        "positive": "their fear of France has faded",
    },
    # NA-2 (Nation Agendas §5.2) — the offer advanced or entrenched the
    # denial of the target court's active national design.
    "agenda_mod": {
        "negative": "the design of their court our terms deny",
        "positive": "the design of their court our terms advance",
    },
    "bargain_conflict_penalty": {
        "negative": "existing bargain conflicts with this nation",
        "positive": "no bargain conflicts",
    },
    # B-B4 §9.3 composite-floor debug metadata. These entries exist so the
    # component-key completeness test stays green; `_generate_feedback`
    # does NOT list them in `trackable`, so they never drive player-facing
    # hint text. Copy is neutral because the fields describe the floor's
    # state, not a political pressure the diplomat would voice.
    "grievance_flag_count_raw": {
        "negative": "raw count of outstanding grievances",
        "positive": "no outstanding grievances",
    },
    "composite_floor": {
        "negative": "the political-pressure floor held at -60",
        "positive": "no composite floor was reached",
    },
    "composite_floor_applied": {
        "negative": "the composite floor clamped the political subtotal",
        "positive": "the composite floor was not engaged",
    },
    "composite_floor_adjustment": {
        # `composite_floor_adjustment` is the non-negative amount the
        # floor *added* to lift the raw subtotal back to -60; it is
        # never negative by construction. The `negative` key is the
        # "floor engaged" copy (adjustment > 0) and `positive` is the
        # "floor dormant" copy (adjustment == 0).
        "negative": "the composite floor lifted the political subtotal back to -60",
        "positive": "no floor adjustment was required",
    },
    # B-B4 §8.8.7 — anti-renewal cooldown gate copy. The block is a
    # mechanical score clamp (parallel to `hard_reject_posture`); none
    # of these rows are in `_generate_feedback` trackable so they never
    # drive player-facing hint text. They exist so the component-key
    # completeness test stays green and the ledger can render "deep
    # treaties blocked: N turns remaining" distinctly.
    "anti_renewal_block": {
        "negative": "the anti-renewal cooldown blocked the deep-treaty proposal",
        "positive": "no anti-renewal cooldown is active",
    },
    "anti_renewal_active": {
        "negative": "an anti-renewal cooldown is active on this pair",
        "positive": "no anti-renewal cooldown is active on this pair",
    },
    "anti_renewal_turns_remaining": {
        "negative": "turns remaining on the anti-renewal cooldown",
        "positive": "no anti-renewal cooldown is pending",
    },
    "oathbreaker_posture": {
        "negative": "the court's oathbreaker posture blocks new deep treaties",
        "positive": "no oathbreaker posture blocks the proposal",
    },
    "oathbreaker_active": {
        "negative": "oathbreaker posture is active",
        "positive": "no oathbreaker posture is active",
    },
    "oathbreaker_turns_remaining": {
        "negative": "turns remaining on the oathbreaker auto-reject window",
        "positive": "no oathbreaker auto-reject window remains",
    },
    "harshness_penalty": {
        "negative": "the harshness of current demands",
        "positive": "our reasonable terms",
    },
    "harshness_bonus": {
        "negative": "prior harsh treaties breed resentment",
        "positive": "no history of harsh terms",
    },
    "reliability_modifier": {
        "negative": "France's reputation for breaking agreements",
        "positive": "France's record of honoring treaties",
    },
    "war_weariness": {
        "negative": "the war has dragged on too long",
        "positive": "exhaustion from prolonged conflict",
    },
    # CA9 row 1 (war-age penalty). Only ever negative — the term is 0 or
    # below by construction — but both keys are authored so a future sign
    # flip cannot fall through to "unknown factors".
    "war_age_penalty": {
        "negative": "the war is barely begun — no court signs away a "
                    "province over one skirmish",
        "positive": "the war has run long enough to be worth ending",
    },
    # PC-R1 (iii): COALITION_SPEC §6a's loyalty penalty — only ever 0 or
    # below; the positive key is authored so a sign flip never falls to
    # "unknown factors".
    "coalition_loyalty": {
        "negative": "her loyalty to the league — she has no reason of her "
                    "own to break ranks yet",
        "positive": "she is ready to leave the league",
    },
    # PC-R7 (ii) part 3: the league's no-separate-peace bond (Chaumont) —
    # only ever 0 or below; the positive key authored for the sign-flip rule.
    "coalition_bond": {
        "negative": "the paymaster's bond — a separate peace would forfeit "
                    "its subsidy and break her word",
        "positive": "no bond holds her to the league",
    },
    # DY-7 (DYNAMISM_SPEC.md §6): a crown of the proposer's house this court
    # does not acknowledge — only ever 0 or below; the positive key authored
    # for the sign-flip rule.
    "crown_recognition": {
        "negative": "the crown our house has raised, which this court does "
                    "not acknowledge",
        "positive": "she acknowledges every crown of our house",
    },
    "stalemate_duration": {
        "negative": "the deadlock shows no sign of breaking",
        "positive": "neither side can gain the upper hand",
    },
    "military_supremacy": {
        "negative": "their overwhelming military advantage",
        "positive": "our decisive military superiority",
    },
    "battlefield_diplomacy": {
        "negative": "recent battlefield setbacks",
        "positive": "our recent victories on the battlefield",
    },
    "military_pressure": {
        "negative": "the military balance favors them",
        "positive": "our military pressure on their borders",
    },
    "ultimatum_bonus": {
        "positive": "military threat backs demands",
        "negative": "lack of military presence near target",
    },
    "territory_escalation": {
        "negative": "the sheer scale of territorial demands",
        "positive": "modest territorial terms",
    },
    "hard_reject_posture": {
        "negative": "their remembered betrayals of France",
        "positive": "the chancery remains open to deeper commitments",
    },
}

# ============================================================================
# GRIEVANCE KIND DISPLAY — S14E-10 (Pre-Deploy S14f, October 24, 2026)
# A durable grievance flag carries a `grievance_type`; `grievance_modifier`
# (-30 a flag) is ONE acceptance term, so the term's words are chosen by the
# flag's TYPE — a shut-out reads as a shut-out, an abandoned alliance as an
# abandoned alliance — and never "abandoned alliances" for every flag
# (`FEEDBACK_STRINGS["grievance_modifier"]` stays the default for a flag with
# no type, and for the abandoned-alliance family). Every kind is cleared the
# one way, Make Amends (grievance variant), so each `label` says so; `amends`
# is the Cabinet row's name for clearing THAT kind.
#   negative / positive : the formula's feedback phrase (`feedback_phrase`)
#   label               : the Cabinet's acceptance-preview row
#   amends              : the Make Amends row's display name
#   noun                : the grievance as a noun phrase (the Cabinet's line)
# ============================================================================

_GRIEVANCE_ABANDONED = {
    "negative": "their grievance over abandoned alliances",
    "positive": "no grievance over abandoned alliances",
    "label": "Abandoned alliance — Make Amends clears it",
    "amends": "Make Amends for the Abandoned Alliance",
    "noun": "an abandoned alliance",
}

GRIEVANCE_KIND_DISPLAY = {
    "defensive_call_refused": _GRIEVANCE_ABANDONED,
    "guarantee_abandoned": _GRIEVANCE_ABANDONED,
    "settlement_shut_out": {
        "negative": "their grievance at being left out of the peace",
        "positive": "no grievance at being left out of the peace",
        "label": "Left out of the peace — Make Amends clears it",
        "amends": "Make Amends for Being Left Out of the Peace",
        "noun": "being left out of the peace",
    },
    "bargain_reneged": {
        "negative": "their grievance over the bargain we broke",
        "positive": "no grievance over a broken bargain",
        "label": "A broken bargain — Make Amends clears it",
        "amends": "Make Amends for the Broken Bargain",
        "noun": "a broken bargain",
    },
    "rival_strengthened": {
        "negative": "their grievance at the rival the peace raised",
        "positive": "no grievance at a rival raised by the peace",
        "label": "A rival raised at the peace — Make Amends clears it",
        "amends": "Make Amends for the Rival Raised at the Peace",
        "noun": "a rival raised at the peace",
    },
    # Flags of several kinds on one pair: the term is their sum.
    "mixed": {
        "negative": "their several grievances against us",
        "positive": "no grievances against us",
        "label": "Several grievances — Make Amends clears them",
        "amends": "Make Amends for the Grievance",
        "noun": "several wrongs",
    },
}


def grievance_kind_display(kind: str) -> dict:
    """The words for a grievance kind (`GRIEVANCE_KIND_DISPLAY`). A flag with
    no type is the abandoned alliance (the term's wording before S14E-10); a
    type nobody authored a phrase for reads as the mixed case — never a raw
    key."""
    raw = str(kind or "").strip()
    if not raw:
        return _GRIEVANCE_ABANDONED
    return GRIEVANCE_KIND_DISPLAY.get(raw) or GRIEVANCE_KIND_DISPLAY["mixed"]


def feedback_phrase(key: str, polarity: str, grievance_kind: str = "",
                    default: str = "") -> str:
    """The formula's feedback phrase for acceptance term `key` (`polarity` is
    "negative" or "positive"): `FEEDBACK_STRINGS`, except that
    `grievance_modifier` reads by the KIND of grievance the pair holds when
    the caller knows it (`diplomacy.grievance_kind`, stamped on the
    acceptance result as `grievance_kind`). ONE reader for every surface
    that voices a term (the feedback line, the dialogues' hints, the
    counsel's flip, the assessment, the mailbox hints)."""
    if key == "grievance_modifier" and grievance_kind:
        return str(grievance_kind_display(grievance_kind).get(polarity) or default)
    return str((FEEDBACK_STRINGS.get(key) or {}).get(polarity, default) or default)

# ============================================================================
# AMENDS REFUSAL DISPLAY — Talleyrand-voiced advisory lines per refusal cause
# Source: RELIABILITY_COMMITMENTS_SPEC §8.6.1 (B-B7 Make Amends standard variant)
# Refusal codes are stable strings the executor returns; templates expose
# `{nation}` (target court), `{turns_remaining}` (cooldown countdown), and
# `{required}` / `{available}` (resource shortfall) where relevant.
# ============================================================================

AMENDS_REFUSAL_DISPLAY = {
    "no_active_strikes": (
        "There is nothing to repair with {nation}, Sire. "
        "They hold no living grievance against France."
    ),
    "cooldown_active": (
        "We offered amends to {nation} only {turns_since} turns ago. "
        "Too soon would read as petition, not as state."
    ),
    "war_or_armistice": (
        "Amends before peace read as ransom, Sire. "
        "Restore the treaty with {nation} first."
    ),
    "insufficient_gold": (
        "Insufficient treasury, Sire. Reparations to {nation} require "
        "{required} gold, but we have only {available}."
    ),
    "insufficient_dp": (
        "Insufficient Diplomatic Points, Sire. Reparations to {nation} require "
        "{required} DP, but we have only {available}."
    ),
    # B-B4 §8.6.1a — grievance-variant refusal for the "no abandoned
    # alliance to repair" case. Talleyrand voice per spec excerpt: "There
    # is no abandoned alliance to repair, Sire — {nation} holds no living
    # grievance of that kind against France."
    "no_active_grievance": (
        "There is no abandoned alliance to repair, Sire — "
        "{nation} holds no living grievance of that kind against France."
    ),
}

# ============================================================================
# END_REASON_FAMILY_DISPLAY — ledger / dispatch labels per §9.9 fault family.
# Source: RELIABILITY_COMMITMENTS_SPEC §9.9 + §8.8.7a (defensive refusal
# termination). Keys match the `END_REASON_FAMILY_*` constants in
# `backend.game_logic.diplomacy` so presentation never emits raw enum
# strings per the R7 display-map contract.
# ============================================================================

END_REASON_FAMILY_DISPLAY = {
    "french_breach": "Broken by France",
    "counterparty_reversal": "Broken by the counterparty",
    "obsolescence_or_external": "Forced by cascade or external event",
    # B-B4 §8.8.7a — refusal-as-repudiation. Kept distinct from
    # `french_breach` so the ledger can tell "France broke the alliance"
    # from "France refused the defensive call and thereby ended the
    # alliance."
    "defensive_refusal_termination": "Ended by refusal of the defensive call",
}

# ============================================================================
# NEW MAPS — previously missing, now centralized
# ============================================================================

DEFIANCE_OUTCOME_DISPLAY = {
    "failed_roll": "Failed",
    "right": "Vindicated",
    "wrong": "Misguided",
    "spectacular": "Spectacular Success",
    "disaster": "Disaster",
    "inconclusive": "Inconclusive",
}

PERSONALITY_DISPLAY = {
    "aggressive": "Aggressive",
    "cautious": "Cautious",
    "literal": "Literal",
    "sovereign": "Sovereign",  # NP-0: the player embodied (NAPOLEON_SPEC)
    "balanced": "Balanced",
    "loyal": "Loyal",
}

# Row IC, Session 4b (IC-15): a marshal's NATURE, one table for every screen —
# "Bold · Careful · To the letter", each with one plain line.
NATURE_WORDS = {
    "aggressive": ("Bold", "Attacks readily, even at worse odds, and hates to sit idle."),
    "cautious": ("Careful", "Holds good ground and attacks only when the odds are good."),
    "literal": ("To the letter", "Does exactly what the order says — no more, no less."),
}


def nature_of(marshal, world=None) -> dict:
    """{"nature": word, "nature_line": line} for a marshal, or {} for the
    player's own sovereign (the Emperor is the player: no nature) and for any
    value the table does not know. An ENEMY sovereign reads through the
    effective AI personality (he plays aggressive)."""
    if marshal is None:
        return {}
    raw = (marshal.get("personality", "") if isinstance(marshal, dict)
           else getattr(marshal, "personality", ""))
    raw = getattr(raw, "value", raw)
    raw = str(raw or "").lower()
    if raw == "sovereign":
        if world is None or getattr(marshal, "nation", None) == getattr(world, "player_nation", None):
            return {}
        try:
            from backend.ai.enemy_ai import get_effective_ai_personality
            raw = str(get_effective_ai_personality(marshal, world) or "").lower()
        except Exception as exc:
            report(exc, "display_names.nature_of: an enemy sovereign's nature")
            return {}
    pair = NATURE_WORDS.get(raw)
    if not pair:
        return {}
    return {"nature": pair[0], "nature_line": pair[1]}


STANCE_DISPLAY = {
    "neutral": "Neutral",
    "defensive": "Defensive",
    "aggressive": "Aggressive",
}

# W6-4 muster preview (EXP-C1): reason codes -> the player-facing line that
# explains why a nearby friendly WILL or WILL NOT join the battle. Derived
# from the EXISTING reinforcement eligibility + Grouchy Rule — codes only,
# the mechanics are untouched.
MUSTER_REASON_DISPLAY = {
    "shares_the_field": "stands on the field and will fight beside him",
    # A5 (CA9 row 3): standing on the same ground is not the same as
    # fighting. A derived-hostile marshal without a written SUPPORT order is
    # dropped by `_get_casualty_participants`, so he neither fights nor
    # bleeds — and the preview used to promise both.
    "shares_the_field_apart": (
        "stands on the same field and will do NOTHING — order him to "
        "support, or he watches"),
    "has_support_order": "marches under your written support order",
    "aggressive_marches": "will march to the sound of the guns",
    "answers_the_guns": "is willing to march if the roads allow",
    "literal_awaits_orders": "awaits explicit orders and will NOT march",
    # MC-1 signature-ability arms (W6-4 honesty)
    "roland_marches": "marches to the sound of the guns — the Roland of the Army",
    "eyes_on_a_crown": "hesitates — the I Corps weighs its own ambitions",
    "fortified_static": "is dug in and will not abandon his works",
    "holding_position": "holds his position under standing orders",
    "drilling": "is drilling and cannot break formation in time",
    "broken_recovering": "is in no condition to fight",
    "hostile_refuses": "will not lift a finger for this marshal",
    "cooldown_spent": "has already marched this turn",
    # AAR10-X1: Rule 12 is the guns' rule — a battery that limbered and
    # marched this turn cannot unlimber in time.
    "guns_limbered": "limbered his guns and marched this turn — they cannot unlimber in time",
    "engaged": "is pinned by enemies before his own front",
    "square_formation": "stands in square and cannot march",
    # VS-4: assimilated ex-vassal contingent whose homeland wavers
    "vassal_wavering": "will not march — his homeland's loyalty wavers",
    # NV-9: reinforcement Rule 2b — the sea between him and the guns
    "sea_barred": "cannot reach the guns — the enemy's ships lie between",
    # CA9-F13 (review round): the field is on a court we are at peace
    # with, so no order can send him there. shown = applied — the
    # relocation guard turns him back, and the preview must say so
    # rather than promising a march and pricing him into the odds.
    "neutral_soil": "cannot march — the field is on soil we are not at war with",
}

TRUST_TIER_DISPLAY = {
    "HOSTILE": "Hostile",
    "WARY": "Wary",
    "TRUSTING": "Trusting",
    "DEVOTED": "Devoted",
}

DECISION_REASON_DISPLAY = {
    "claim_obsolete": "claim obsolete",
    "claim_trade": "claim trade",
    "anti_renewal_active": "anti-renewal cooldown",
    "coalition_conflict": "coalition conflict",
    "concern_pressure": "hegemony pressure",
    "counterparty_reversal": "counterparty reversal",
    "distrust_promiser": "remembered betrayals",
    "hegemony_pressure": "hegemony pressure",
    "agenda_pursuit": "national design",
    # T3-4: P8-Aim's stamp — the court holds the object of its war.
    "aim_held": "the war's object held",
    # S14D-X37: the stamp follows the feedback's top term (the league; a cold court).
    "league_loyalty": "the league's bond",
    "cold_court": "an old hostility",
    "rival_pressure": "hegemony pressure",
    "route_blocked": "route blocked",
    "shared_enemy_survival": "shared-enemy survival",
    "unknown_baseline": "unknown baseline",
    "war_overload": "war exhaustion",
    "anti_spam": "existing bargain",
    "cooldown_active": "bargain cooldown",
    "hard_blocked": "hard block",
    "no_feasible_target": "no feasible target",
    "no_valid_region": "no valid claim region",
    "participation_blocked": "participation blocked",
    "strength_insufficient": "insufficient strength",
    # IQ-7 review [23] (R10): the petition's stamped reason and the four
    # answer outcomes the executor hands the result popup — without rows
    # the fallback title-cased the raw keys ("(Client Petition)").
    "client_petition": "a client's petition",
    "granted": "granted",
    "refused": "refused",
    "fulfilled": "already honoured",
    "withdrawn": "withdrawn",
    "stands": "the petition stands",
}

# ============================================================================
# ALLY ENTRY BLOCK DISPLAY — whole sentences for the war-entry hard blocks
# Source: IGR-A item A1. `get_ally_entry_hard_blocks` (diplomacy.py) returns
# machine keys; two surfaces used to print them verbatim
# ("Spain cannot join against Prussia: no_participation_path.").
#
# Register is CHANCERY THIRD PERSON with no "Sire" — the same table feeds the
# campaign log, which is a chronicle and never addresses the Emperor. Wrap
# Talleyrand's first person at a call site if a surface wants it.
#
# Placeholders: {ally} (beneficiary), {enemy} (named enemy), {promiser} (the
# power making the call — "us" when it cannot be threaded).
#
# NOT registered in `_CATEGORY_MAPS`: `display()` returns a hit verbatim, so a
# brace-bearing template there would ship a NEW leak. Same reason
# AMENDS_REFUSAL_DISPLAY is kept out. Three of the producer's keys carry a
# dynamic nation suffix, so lookup is prefix-aware — see
# `ally_entry_block_line`.
# ============================================================================

ALLY_ENTRY_BLOCK_DISPLAY = {
    "armistice_cooldown_with_": (
        "{ally} is still bound by its armistice with {enemy} and cannot take "
        "the field against that court."
    ),
    "anti_promiser_coalition_member": (
        "{ally} has taken its place in the coalition against {promiser} and "
        "will not march at our side."
    ),
    "hard_reject_posture": (
        "{ally} has shut its chancery to us after repeated betrayals and will "
        "hear no call to arms against {enemy}."
    ),
    "no_participation_path": (
        "{ally} can find no road to {enemy} — no shared border, and no "
        "friendly passage within reach — so its armies could never come to "
        "grips."
    ),
    # Structurally unreachable from the live producer today (a court cannot be
    # both ALLIANCE and WAR on one symmetric key), but named so a future
    # producer cannot re-leak the raw string.
    "at_war_with_": (
        "{ally} already stands against us in this quarrel and cannot be "
        "called to our side."
    ),
    "direct_enemy_of_": (
        "{ally} already stands against us in this quarrel and cannot be "
        "called to our side."
    ),
}

# Keys whose stored form is a PREFIX (the producer appends a nation name).
_ALLY_ENTRY_BLOCK_PREFIXES = (
    "armistice_cooldown_with_",
    "at_war_with_",
    "direct_enemy_of_",
)

ALLY_ENTRY_BLOCK_FALLBACK = "{ally} cannot be brought into the war against {enemy}."


# ============================================================================
# IMPERIAL SETTLEMENT DISPLAY — disabled reasons, acceptance, and components
# ============================================================================

SETTLEMENT_DISABLED_REASON_DISPLAY = {
    "inactive_war_instance": "This war state has changed; reopen settlement review.",
    "invalid_war_id": "This war can no longer be found.",
    "war_state_changed_since_open": "This war changed while the review was open.",
    "missing_player_nation": "No player nation was available for this settlement.",
    "missing_target_nation": "Choose a hostile court before opening settlement.",
    "self_settlement": "France cannot settle with itself.",
    "not_at_war": "France is not at war with this court.",
    "not_side_leader": "Only the war leader can settle this side.",
    # DDB-35 (Pre-Deploy S13b part 2): the refusal names the court's own
    # controls — Propose Peace now stands in the WAR state.
    "one_to_one_war": "A one-on-one war is settled on the court's own page: Propose Peace or Propose Armistice.",
    # DD-1 Slice B (DD1-1): the scorer's hard stop in words — a covered
    # court with no live war pair against our side cannot be scored as
    # burdened; narrow the coverage or press it on its own.
    "no_direct_war_score_for_covered_enemy": (
        "This court has no war of its own with our side to be scored "
        "against — narrow the settlement's coverage, or press it separately."
    ),
    "no_unresolved_hostile_pairs": "There are no hostile pairs left to settle.",
    "no_coverable_enemy": "There is no enemy participant this settlement can cover.",
    "settlement_dialogue_active": "Resolve the current settlement review first.",
    "multi_war_ambiguity": "Multiple wars with this court; select a specific war from war detail.",
    "proposer_leader_changed": "Your side's war leader changed; reopen settlement review.",
    "active_pair_changed": "The war changed while the settlement was open.",
    "no_selected_target_nation": "No settlement target court is selected.",
    "no_covered_enemy_participants": "No enemy participant is selected for settlement.",
    # G4F-18: the V5 coverage floor — distinct from a missing selection.
    "coverage_floor": (
        "At least one covered enemy court must remain. To abandon the "
        "settlement entirely, use Back Out instead."
    ),
    "selected_target_not_covered": "The selected settlement target is outside this settlement scope.",
    "settlement_eligibility_unavailable": "Settlement eligibility could not be evaluated; reopen war detail.",
    "malformed_route": "This recovery route is incomplete.",
    "war_archived": "This war is no longer active; review settlement history.",
    "selected_pair_missing": "No live enemy pair is selected for war detail recovery.",
    "pair_not_at_war": "The selected pair is not currently at war.",
    "pair_already_resolved": "The selected pair has already been resolved.",
    "editor_cannot_change_blocker": "The settlement editor cannot change this blocker.",
    "no_peace_seeking_control": "War detail has no current peace-seeking control for this pair.",
    # PC15-11 (N5 discipline): the generic arm names its remedy, and the
    # structural codes the affordance actually returns each name their
    # reason — "not available for this pair" alone answered nothing.
    "request_terms_ineligible": (
        "Requesting enemy terms is not available for this pair, Sire — "
        "seek a bilateral peace through the war detail, or address the "
        "court directly."
    ),
    "war_not_multi_party": (
        "This is a war of two courts, Sire — there is no coalition "
        "chancery to name joint terms. Negotiate peace with them "
        "directly through the war detail."
    ),
    "player_not_participant": (
        "France is not a belligerent in that war, Sire — there are no "
        "terms to request."
    ),
    "player_side_unknown": (
        "France's side in that war is not established, Sire — there are "
        "no terms to request."
    ),
    "opposing_leader_unknown": (
        "No single court leads the enemy side of that war, Sire — ask a "
        "court directly for a bilateral peace."
    ),
    "opposing_leader_side_mismatch": (
        "The enemy side of that war has no settled leader, Sire — ask a "
        "court directly for a bilateral peace."
    ),
    "no_covered_enemy": (
        "No enemy court stands opposite us in that war, Sire."
    ),
    "offer_already_pending": (
        "Their terms are already on the desk, Sire — answer the offer in "
        "the mailbox."
    ),
    "offer_already_promoted": (
        "Their terms are already on the desk, Sire — answer the offer in "
        "the mailbox."
    ),
    "war_unknown": "I find no such war in the ledgers, Sire.",
    "active_participant_changed": "A participant changed sides or left the war.",
    "no_resolvable_pairs": "No covered hostile pair can be resolved by these terms.",
    "unknown_settlement_action": "That settlement choice is not recognized.",
    "unknown_settlement_offer_action": "That settlement-offer choice is not recognized.",
    # SC-1 POST preview validation codes
    "max_clause_count_exceeded": "Too many treaty clauses (maximum 8).",
    "duplicate_or_conflicting_clauses": "Some treaty clauses conflict with each other.",
    "unauthorized_actor": "Only the player nation may author settlement terms.",
    "proposer_side_mismatch": "The proposing court does not match your side in this war.",
    "empty_authored_draft": "Add at least one treaty clause before submitting.",
    "invalid_clause_type": "One or more clauses use an unrecognized type.",
    "invalid_clause_schema": "One or more clauses are missing required fields.",
    "submitted_terms_failed_revalidation": "The submitted terms failed validation; review and correct them.",
    # Re-front Slice 3 §12 cross-court validity codes (V1-V3).
    "region_double_promised": "The same region cannot be promised to two different courts.",
    # PC-F53: the guided demand's `to` must stand on the proposer's side.
    "invalid_beneficiary": "The court named to receive this demand does not stand on our side of the table.",
    "clause_target_uncovered": "A clause names a court that is not part of this settlement.",
    "clause_side_mismatch": "A clause's giving and receiving courts must be on opposite sides of the war.",
    # PC-F52: a cession the ceder no longer holds, and no court of the receiving side holds either.
    "ceder_does_not_hold": "The ceding court no longer holds that province, and no court on the receiving side holds it — the cession cannot carry.",
    # PC-R7 (ii): the compensation clause's refusals (`compensation.compensation_reading`
    # carries the named sentence; these are the generic fallbacks).
    "compensation_region_unknown": "Name a province to pay the compensation in.",
    "compensation_parties_invalid": "A compensation is paid by one court to another.",
    "compensation_capital": "No court pays a peace in a capital.",
    "compensation_is_a_return": "That province is the compensated court's own soil — offer it back with a cession.",
    "compensation_already_held": "The compensated court already holds that province.",
    "compensation_same_side": "A compensation is paid across the war — the two courts stand on one side.",
    "compensation_holder_is_theirs": "That province is held on the compensated court's own side.",
    "compensation_payer_does_not_hold": "Only the court that holds a province can pay it.",
    "compensation_victors_own_soil": "That province is the victor's own soil — offer it with a cession.",
    "compensation_not_on_her_frontier": "A court is paid where it can hold it — that province does not border its soil.",
    "compensation_no_design": "The compensated court has no design on that province.",
    "compensation_licence_is_the_leaders": "Only the side's leader can license a design.",
    "compensation_design_asleep": "That design is already bought off.",
    "compensation_aim_guaranteed": "We guarantee the court that holds that province.",
    "compensation_aim_is_ours": "That province is held under our own hand.",
    "compensation_form_mismatch": "The board no longer reads this compensation as it was written.",
    "compensation_no_candidate": "There is nothing to pay the compensation in.",
    "compensation_is_paid": "A compensation is paid to a court, never demanded of it.",
    "compensation_promised_by_bargain": "That province is promised to an ally by our war bargain.",
    # SC-3/SC-4 ratification gate codes
    "acceptance_rejected": "The accepting side has rejected these terms.",
    "acceptance_blocked": "A hard stop prevents ratification of these terms.",
    # SC-14b reopen-attempt cap
    "reopen_attempt_cap_exceeded": "We cannot reopen this settlement review - choose from war detail.",
    # SC-13 dual-empty fallback / SC-7b stale offer fallback
    "no_reopen_target_available": "We cannot reopen this settlement review - choose from war detail.",
    # SC-7b stale incoming offer
    "incoming_offer_war_archived": "That settlement offer is no longer relevant; the war has ended.",
    "incoming_offer_war_invalid": "That settlement offer references a war we cannot find; choose from war detail.",
    # SC-5 reversal commit 1 leaves the deferred constant in place as a
    # named flag so a future emergency disable can flip it back to True
    # without a code rewrite. The display string is only ever reached
    # through a stale-save defensive path or that emergency disable.
    "incoming_offer_deferred": "Incoming settlement offers are not available in this build.",
    # SC-26 collision codes
    "cross_war_settlement_collision": "Resolve the active settlement review before opening another war's settlement.",
    # FA-3 (slice 10): every court an offer covered has since made its own
    # peace, so there is no longer anyone for these terms to bind.
    "offer_terms_name_a_departed_court": "These terms bind a court that has left this war; they cannot be ratified as written. Use Revise Terms to open a draft without it.",
    "offer_courts_all_settled": "Every court in this offer has already made its peace; there is no one left for these terms to bind.",
    "same_war_merge_conflict": "These terms conflict with the open settlement review; revise before merging.",
    # SC-14e aged-out dispatch link
    "settlement_no_longer_in_recent_window": "That settlement is no longer in the recent window.",
    # SC-29 / G2-Slice-7 pair-scoped peace substitute eligibility codes.
    # Closed taxonomy per SETTLEMENT_UI_CLEANUP_SPEC.md "Pair substitute
    # eligibility helper schema". Reuses pair_not_at_war / war_archived /
    # malformed_route / settlement_collision_active from the surrounding
    # helper taxonomy.
    "already_at_peace": "France is already at peace with this court.",
    "already_in_armistice": "France is already in armistice with this court.",
    "actor_not_at_war_with_target": "France is not at war with this court.",
    "target_not_selected_pair": "This court is not the selected hostile pair for this war.",
    "target_not_in_war": "This court is not a participant in this war.",
    "cooldown_active": "A recent proposal cooldown is still active for this court.",
    "insufficient_resources": "Insufficient diplomatic points for this proposal.",
    # DDB-8: the eligibility helper writes the ally's name over this one.
    "commitment_paradox": "An ally is still at war with this court.",
    # SC-31 / G2-Slice-8 dependency-clause eligibility codes. Closed
    # taxonomy returned by evaluate_subjugation_eligibility /
    # evaluate_vassalage_eligibility / evaluate_liberation_eligibility.
    "dependency_direction_invalid": (
        "Dependency clauses must list the vassal/subjugated nation as "
        "from and the lord as to."
    ),
    "dependency_target_not_in_war": (
        "Dependency clauses require the lord and the target to be on "
        "opposite sides of the active war."
    ),
    "dependency_target_already_vassal": (
        "That nation is already someone's vassal; release them before "
        "imposing a new dependency."
    ),
    # VS-5 (July 16, 2026): vassal_transfer refusal — the named vassal is
    # not currently a vassal of the named losing lord.
    "transfer_target_not_their_vassal": (
        "That nation is not currently a vassal of the court you would "
        "take it from."
    ),
    # VS-5 post-build review C5: one package cannot both free a vassal and
    # claim it.
    "dependency_same_vassal_conflict": (
        "These terms both liberate and claim the same vassal - strike one "
        "of the two."
    ),
    # NA-6c (July 19, 2026): carve-out refusals. Every one names what is
    # missing, so the honest-availability chip can state its gate terms
    # rather than simply vanishing (§11.6-1).
    "carve_template_unknown": (
        "No such client state can be erected - the scenario authors no "
        "template by that name."
    ),
    "carve_tag_already_exists": (
        "That state already stands on the map; it cannot be erected twice."
    ),
    "carve_provinces_not_held": (
        "Your armies do not hold every province the new state would be "
        "made of."
    ),
    "carve_not_defeated_soil": (
        "A client state is carved from the soil of the court that is "
        "paying - not from land taken elsewhere, and never from your own."
    ),
    "carve_total_annexation_blocked": (
        "This would take their last province and erase them from the map. "
        "Only a decisive victory can do that."
    ),
    # FUN-2b (row FUN, "peace terms priced", November 27, 2026): a peace
    # France's house signs never takes a court's every province.
    "takes_every_province": (
        "That would take every province they hold. No country gives up all its "
        "land at one peace - taking a whole country takes more than one war."
    ),
    # The Tilsit clause (Score Finish Step 7; SCORE_FINISH_SPEC §6.6): who
    # may be asked to keep the Continental System, each refusal naming
    # what stands in the way (honest availability).
    "cs_no_ports": (
        "That court has no port on the Continent to close - the System has "
        "nothing to ask of it."
    ),
    "cs_already_member": (
        "That court already keeps the Continental System."
    ),
    # PC-F68 (S13e part 3): a clause that closes no port is refused at the row.
    "cs_closes_no_port": (
        "That court's harbours are already closed to the trade the System "
        "denies - the clause would close no port, so it is not asked."
    ),
    "cs_trade_dominance_court": (
        "The System closes the Continent's ports against this court's "
        "trade - it cannot be asked to keep it."
    ),
    "cs_own_client": (
        "Your own satellites keep the System already - it is not a term to "
        "ask of them."
    ),
    "cs_imposer_not_the_lord": (
        "The Continental System is the Emperor's own instrument - only he "
        "may ask a court to keep it."
    ),
    "carve_region_double_promised": (
        "A province cannot both be ceded and be made part of a new client "
        "state - strike one of the two."
    ),
    "dependency_power_cap_blocked": (
        "The lord lacks the national power to legally vassalize a "
        "target this large."
    ),
    "dependency_invalid": "Dependency clause is not eligible for this war.",
    "liberation_target_not_vassal": (
        "Liberation requires the target to currently be a vassal."
    ),
    "liberation_lord_mismatch": (
        "The declared lord does not match the target's current lord."
    ),
    "liberation_invalid_liberator": (
        "The liberator must be a recognized nation on the opposite side "
        "of the current lord, and not the lord or the vassal itself."
    ),
    "liberation_invalid": "Liberation clause is not eligible for this war.",
    # SC-31 / G2-Slice-8 surrender preset dialogue refusal codes.
    "surrender_preset_unavailable": (
        "No surrender preset is available now; author concessions or "
        "hold the line."
    ),
    "surrender_preset_failed_preview": (
        "The surrender preset could not be previewed; try refreshing."
    ),
    # SC-33 / G2-Slice-9 recurring gold payment validator codes.
    "gold_per_turn_amount_too_small": (
        "Recurring gold payments must be at least 10 gold per turn."
    ),
    "gold_per_turn_duration_out_of_range": (
        "Recurring gold payments must run between 1 and 20 turns."
    ),
    "gold_payment_budget_conflict": (
        "The combined gold obligation exceeds projected solvency for "
        "the payer; reduce the amount, the duration, or pair it with a "
        "smaller lump-sum demand."
    ),
}

# Side label display — used by settlement review's allies block to surface
# "Attackers" / "Defenders" instead of leaking the raw enum keys downstream.
SIDE_LABEL_DISPLAY = {
    "attackers": "Attackers",
    "defenders": "Defenders",
}

# G4F-7 (Gate-4 smoke): the band chips must be threshold-honest. A court
# below the ratify threshold is mechanically a HOLDOUT — the old
# "Near acceptable" chip put the word "acceptable" on a blocking state, and
# two such rows read as "net terms acceptable" in the live smoke. Wording
# aligns with the committed multi-court voice families (will sign /
# leaning / holds out).
ACCEPTANCE_BAND_DISPLAY = {
    "accept": "Will sign",
    "acceptable": "Will sign",
    "near_acceptable": "Holding out (close)",
    "reject": "Holding out",
    "unlikely": "Holding out",
    "blocked": "Blocked",
    # FA-3 (slice 10): a court that WROTE these terms is not holding out
    # against them. The score still shows what the peace is worth to them;
    # the band says why it carries anyway.
    "consented": "Their own terms",
}

ACCEPTANCE_BAND_PHRASE = {
    "accept": "Likely to accept",
    "acceptable": "Likely to accept",
    "near_acceptable": "Close, but not yet acceptable",
    "reject": "Likely to reject",
    "unlikely": "Likely to reject",
    "blocked": "Blocked by a hard condition",
    "consented": "These are the terms they offered",
}

ACCEPTANCE_COMPONENT_DISPLAY = {
    "base_side_pressure": "Base side pressure",
    "settlement_tier_legitimacy": "Settlement legitimacy",
    "term_harshness_penalty": "Term harshness",
    "leader_own_losses": "Leader's own losses",
    "burdened_participant_penalty": "Ally burden",
    "projected_hegemony_mod": "Balance of Europe pressure",
    "war_objective_alignment": "War objective alignment",
    "concession_credit": "Concession credit",
    "war_exhaustion": "War exhaustion",
    "abandoned_by_ally_acceptance_mod": "Abandoned ally grievance",
    # NA-3 §7 rider (a): the per-court agenda term on the settlement scorer
    "agenda_settlement_mod": "National design",
    # PC-R7 (ii) part 3: the league's no-separate-peace bond (Chaumont)
    "coalition_bond": "The league's bond",
    # DY-7 (DYNAMISM_SPEC.md §6): a crown of the proposer's house unrecognized
    "crown_recognition": "A crown unrecognized",
}


# ============================================================================
# UNIVERSAL TRANSLATOR
# ============================================================================

_CATEGORY_MAPS = {
    "action": ACTION_DISPLAY,
    "objection": OBJECTION_DISPLAY,
    "defiance": DEFIANCE_DISPLAY,
    "proposal": PROPOSAL_TYPE_DISPLAY,
    "clause": CLAUSE_TYPE_DISPLAY,
    "state": STATE_DISPLAY,
    "state_narrative": STATE_NARRATIVE_DISPLAY,
    "defiance_outcome": DEFIANCE_OUTCOME_DISPLAY,
    "personality": PERSONALITY_DISPLAY,
    "stance": STANCE_DISPLAY,
    "trust_tier": TRUST_TIER_DISPLAY,
    "settlement_disabled_reason": SETTLEMENT_DISABLED_REASON_DISPLAY,
    "acceptance_band": ACCEPTANCE_BAND_DISPLAY,
    "acceptance_component": ACCEPTANCE_COMPONENT_DISPLAY,
    "side_label": SIDE_LABEL_DISPLAY,
}


def action_display_name(action: str) -> str:
    """Translate internal action name to player-readable text."""
    return ACTION_DISPLAY.get(action, action.replace("_", " "))


def diplomatic_decision_reason_display(reason: str) -> str:
    """Translate a deterministic decision_reason enum to player-facing text."""
    result, raw = _lookup_display_name(DECISION_REASON_DISPLAY, reason)
    return result or _fallback_display_name(raw, default="")


def ally_entry_block_line(
    reason: str,
    beneficiary: str,
    named_enemy: str,
    promiser: str = "",
    world=None,
) -> str:
    """IGR-A1: render ONE war-entry hard block as a whole prose sentence.

    `reason` is the raw key from `get_ally_entry_hard_blocks`. Three of its
    kinds carry a dynamic nation suffix (`armistice_cooldown_with_Prussia`),
    so an exact dict lookup is not enough — prefixes are matched explicitly.

    Never falls through to `_fallback_display_name`: title-casing the key
    ("No Participation Path") is the same leak wearing a hat. Unknown keys get
    a prose default instead.
    """
    key = str(reason or "")
    template = ALLY_ENTRY_BLOCK_DISPLAY.get(key)
    if template is None:
        for prefix in _ALLY_ENTRY_BLOCK_PREFIXES:
            if key.startswith(prefix):
                template = ALLY_ENTRY_BLOCK_DISPLAY.get(prefix)
                break
    if template is None:
        template = ALLY_ENTRY_BLOCK_FALLBACK

    # NA-6 §11.8 stage 3 ("no surface may show the dead name"): once a court
    # has formed, `display_nation` is the DEAD name, and because this helper
    # composes finished prose the client's raw-tag override can never repair
    # it downstream. Resolve through the formation-aware chokepoint when a
    # world is available. `format_event_oneliner` has none, but the campaign
    # log is already repaired by `apply_formation_names_to_history`.
    def _name(tag: str, fallback: str) -> str:
        if not tag:
            return fallback
        if world is not None:
            try:
                from backend.game_logic.formations import formed_display_name
                return formed_display_name(world, tag)
            except Exception as exc:
                report(exc, "display_names.ally_entry_block_line._name: import backend.game_logic.formations")
        return display_nation(tag)

    return template.format(
        ally=_name(beneficiary, "That court"),
        enemy=_name(named_enemy, "that court"),
        # The campaign-log event carries no promiser; "us" keeps the line
        # true from the player's chair without hardcoding France.
        promiser=_name(promiser, "us"),
    )


def warnings_to_plain_text(warnings, separator: str = "\n") -> str:
    """IGR-A2: the ONE formatter for a structured `warnings[]` list as prose.

    The confirm dialogues ship `warnings[]` to a popup that renders them under
    "Political Context:", so they must NOT also inline them into the message
    (that was the duplication A2 fixes). Surfaces that have no such renderer —
    the commitment-paradox popup, API-only consumers — route through here so
    the concatenation cannot be hand-rolled back into existence.
    """
    if not warnings:
        return ""
    lines = []
    for warning in warnings:
        text = ""
        if isinstance(warning, dict):
            text = str(warning.get("text", "") or "")
        elif warning:
            text = str(warning)
        if text:
            lines.append(text)
    return separator.join(lines)


def settlement_disabled_reason_display(reason: str) -> str:
    """Translate settlement eligibility/refusal reason codes."""
    result, raw = _lookup_display_name(SETTLEMENT_DISABLED_REASON_DISPLAY, reason)
    return result or _fallback_display_name(raw, default="Settlement unavailable.")


def acceptance_band_display(band: str) -> str:
    """Translate settlement acceptance band/verdict codes."""
    result, raw = _lookup_display_name(ACCEPTANCE_BAND_DISPLAY, band)
    return result or _fallback_display_name(raw, default="Acceptance unknown")


def acceptance_band_phrase(band: str) -> str:
    """Return a short player-facing acceptance phrase."""
    result, raw = _lookup_display_name(ACCEPTANCE_BAND_PHRASE, band)
    return result or acceptance_band_display(raw)


def acceptance_component_display(component: str) -> str:
    """Translate settlement acceptance component keys."""
    result, raw = _lookup_display_name(ACCEPTANCE_COMPONENT_DISPLAY, component)
    return result or _fallback_display_name(raw, default="Settlement pressure")


# Row PW "Plain Words" (November 18, 2026 — the first playtest: "diplomacy is
# very confusing and its unclear how to end wars"). The peace table named a
# court's refusal by the scorer's column ("Blocker: Settlement legitimacy",
# "Base side pressure") and its state by the table's jargon ("Holding out").
# These are the same facts said as what the court will DO and WHY, in words a
# player can act on. The column labels above stand where they are (the score
# breakdown, the voice lines, every test that reads them); these ride beside
# them on each row (`top_blocker_plain`, `band_plain`).
ACCEPTANCE_COMPONENT_PLAIN = {
    # (each within ~34 letters: the court row's "Why:" shows it whole)
    "base_side_pressure": "they are not losing badly enough",
    "settlement_tier_legitimacy": "you ask more than you have won",
    "term_harshness_penalty": "your terms are too harsh",
    "leader_own_losses": "they have not lost enough yet",
    "burdened_participant_penalty": "it costs one of their allies too much",
    "projected_hegemony_mod": "it would make you too strong",
    "war_objective_alignment": "it does not fit what the war was for",
    "concession_credit": "you offer them too little",
    "war_exhaustion": "they are not yet tired of the war",
    "abandoned_by_ally_acceptance_mod": "it would abandon an ally of theirs",
    "agenda_settlement_mod": "it crosses their own plans",
    "coalition_bond": "their league allows no separate peace",
    "crown_recognition": "they do not recognise your crown",
}

ACCEPTANCE_BAND_PLAIN = {
    "accept": "will sign",
    "acceptable": "will sign",
    "near_acceptable": "will not sign yet — close",
    "reject": "will not sign",
    "unlikely": "will not sign",
    "blocked": "cannot sign",
    "consented": "will sign — these are their own terms",
}


# Row PW "Plain Words" (November 18, 2026 — the first playtest: "diplomacy is
# very confusing"): the Cabinet's verdict word on a proposal row, said as what
# the court will DO. The key is `get_likelihood_descriptor`'s own word (which
# stays the stable key every pin and colour reads); the plain word rides the
# row beside it (`likelihood_plain`).
LIKELIHOOD_PLAIN = {
    "Almost Certain": "They will accept",
    "Favorable": "They will probably accept",
    "Uncertain — a counter is likely": "Unsure — they will probably ask for changes",
    "Uncertain": "Unsure",
    "Doubtful — may counter": "They will probably refuse — they may ask for changes",
    "Doubtful": "They will probably refuse",
    "Unlikely": "They will probably refuse",
    "Hopeless": "They will refuse",
}


def likelihood_plain(word) -> str:
    """What the court will do, for a likelihood word; "" for an unknown one."""
    return LIKELIHOOD_PLAIN.get(str(word or "").strip(), "")


def acceptance_component_plain(component, detail="") -> str:
    """The plain reason behind a scorer column; "" for a column with none.

    `detail` is the row's `top_blocker_detail`. The legitimacy column says two
    different things: with `tier_mismatch` the package overreaches the field
    ("you ask more than you have won"); without it the war itself has not gone
    far enough for ANY peace to weigh with them — a draft that asks nothing
    was told it asked too much (found on the real table, turn 1)."""
    key = str(component or "")
    if key == "settlement_tier_legitimacy" and str(detail or "") != "tier_mismatch":
        return "the war has decided nothing yet"
    # The review (PW-R12): the war's OBJECT blocks in two ways, and neither is
    # "it lacks" something (`settlement_baseline._objective_blocker_view`).
    if key == "war_objective_alignment":
        if str(detail or "") == "objective_contradicts":
            return "it gives away what the war was for"
        if str(detail or "") == "objective_unrelated_harsh":
            return "it asks what the war was not about"
    return ACCEPTANCE_COMPONENT_PLAIN.get(key, "")


def acceptance_band_plain(band) -> str:
    """What a court in this band will do; "" for an unknown band."""
    return ACCEPTANCE_BAND_PLAIN.get(str(band or "").strip().lower(), "")


def side_label_display(side: str) -> str:
    """Translate `attackers` / `defenders` enum to player-facing text."""
    result, raw = _lookup_display_name(SIDE_LABEL_DISPLAY, side)
    return result or _fallback_display_name(raw, default="")


def _lookup_display_name(display_map: dict, internal_name: str):
    raw = "" if internal_name is None else str(internal_name).strip()
    if not raw:
        return None, raw
    if raw in display_map:
        return display_map[raw], raw
    lowered = raw.lower()
    if lowered in display_map:
        return display_map[lowered], raw
    uppered = raw.upper()
    if uppered in display_map:
        return display_map[uppered], raw
    return None, raw


def _fallback_display_name(raw: str, default: str = "Unknown") -> str:
    if not raw:
        return default
    return raw.replace("_", " ").title()


# Splits a camelCase / underscore entity KEY into its display form without
# re-casing the words (so "ArchdukeCharles" -> "Archduke Charles",
# "White_Russia" -> "White Russia", already-spaced "Mack" / "Archduke Charles"
# pass through unchanged). Backend-side chokepoint for player-facing prose that
# embeds a raw marshal/region key (R7): Godot's render-time humanizer only
# splits a short list of NATION keys, never camelCase MARSHAL names, so any
# terminal/popup message composed backend-side must humanize here.
_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z])(?=[A-Z])")


def humanize_entity_name(name: str) -> str:
    if not name:
        return name
    return _CAMEL_BOUNDARY_RE.sub(" ", str(name)).replace("_", " ")


# Row PW "Plain Words" (November 18, 2026 — the first playtest: "battles are
# opaque and its unclear what decisions mean"). The muster's odds word, said
# as WHAT TO EXPECT. The three bands and what each was measured to deliver
# (AAR32-D1, `objection_v2.FAVORABLE_WEIGHED_RATIO`): a favorable attack wins
# 58-70% of its fights; an even one decides nothing 40-96% of the time; an
# unfavorable one is thrown back. ONE table — the map's order tag, the attack
# card and the day's cards read it; the client holds no copy.
ODDS_PLAIN = {
    "favorable": "odds good — you will probably win",
    "even": "odds even — it may well end with no winner",
    "unfavorable": "odds bad — you will probably lose",
}


def odds_plain(word) -> str:
    """The plain reading of an odds band word; "" for a word that is none."""
    return ODDS_PLAIN.get(str(word or "").strip().lower(), "")


# EG-X1 (the economy gate, October 5, 2026 — found by NPC-12's driven name
# census once the board first sent a French marshal after Archduke Charles):
# a standing order's TARGET is the resolved key ("ArchdukeCharles"), and six
# surfaces printed it raw — the ledger's order line, the dispatch's status
# note, the campaign log's order line, and the march report's pursuit lines.
# ONE display form for an order's target; a province name passes unchanged.
# False = the raw key, as before.
THE_ORDER_NAMES_ITS_TARGET = True


def order_target_display(target) -> str:
    """The player-facing name of a strategic order's target (a marshal key or
    a province): "Archduke Charles", never "ArchdukeCharles"."""
    if not THE_ORDER_NAMES_ITS_TARGET:
        return target
    return humanize_entity_name(target) if target else target


# SR-6b RS-29: the court's own rank in the honorific. False = "Marshal" for
# everyone but a sovereign.
THE_HONORIFIC_IS_THE_COURTS_OWN = True
# SF5-X3 (Score Finish Step 7 slice 7, October 4, 2026): a client's general is
# "General Teulie", never "Marshal Teulie". False = the pre-slice "Marshal".
A_CLIENTS_GENERAL_IS_STYLED_GENERAL = True
_RANK_WORDS = frozenset({"archduke", "prince", "duke", "count", "earl", "lord",
                         "general", "admiral", "king", "tsar", "kaiser"})


class _TombRank:
    """The rank facts a tombstone keeps (`fallen_marshals`): nation and
    sovereignty — enough for `marshal_honorific`."""
    def __init__(self, tomb: dict):
        self.nation = tomb.get("nation")
        self.is_sovereign = bool(tomb.get("is_sovereign") or tomb.get("sovereign"))
        # SF5-X3: a client's general keeps his own court's rank in death
        self.original_nation = tomb.get("original_nation")


def marshal_honorific(world, name: str) -> str:
    """NP-V: "Marshal Ney" — but "the Emperor Napoleon" for a sovereign.

    Live-drive finding (row NP): the dispatch's victory line is composed
    `f"Marshal {name} holds the field"`, so the Emperor's own victories
    read "Marshal Napoleon holds the field at Franconia". A sovereign is
    not a marshal, and the one man the whole court orbits must not be
    demoted by a template.

    The ONE honorific for the surfaces that can name the Emperor or a
    foreign commander: the dispatch's rank lines (capture, wound, death,
    destruction — `dispatch._rank`), the desk's own-marshal answers, the
    muster's Emperor copy, the battle report's victory line and the
    campaign log's capture row. NP-X7 (SR-6b, Oct 2 2026): the executors'
    refusal and receipt lines ("Marshal {name} not found", the rente and
    estate receipts) keep the literal "Marshal" — they name the player's
    own French marshals by construction and are not routed here; the
    docstring used to claim "EVERY surface" at 3 of 49 call sites. Returns
    the humanised name WITH its honorific; falls back to "Marshal <name>"
    for anyone the world does not know (the pre-row behaviour, so a
    sovereign-free world is byte-identical).
    """
    display = humanize_entity_name(name)
    marshal = None
    if world is not None and name:
        marshal = getattr(world, "marshals", {}).get(name)
        if marshal is None:
            # NP-X7: a fallen man keeps the rank his court gave him.
            tomb = (getattr(world, "fallen_marshals", None) or {}).get(name)
            if isinstance(tomb, dict):
                marshal = _TombRank(tomb)
    if marshal is not None and getattr(marshal, "is_sovereign", False):
        return f"the Emperor {display}"
    if THE_HONORIFIC_IS_THE_COURTS_OWN and marshal is not None:
        # SR-6b RS-29 (Oct 2, 2026): "Marshal Archduke John of Austria" —
        # a foreign commander titled as a French marshal. A name that
        # carries its court's own rank keeps it ("the Archduke John"); a
        # foreign commander without one is a general; only the player's
        # own men are marshals.
        first = display.split(" ", 1)[0].lower() if display else ""
        if first in _RANK_WORDS:
            return f"the {display}"
        player = getattr(world, "player_nation", None)
        if player and getattr(marshal, "nation", None) not in (None, player):
            return f"General {display}"
        # SF5-X3 (Score Finish Step 7 slice 7, October 4, 2026): a client's
        # general — a contingent's commander, an assimilated corps' general —
        # fights under his lord's flag and is his OWN court's general, never a
        # Marshal of the Empire (R12, VASSAL_DEEPENING_SPEC.md §9.1). "Sire —
        # Marshal Teulie has been taken" named a Kingdom of Italy general.
        if A_CLIENTS_GENERAL_IS_STYLED_GENERAL:
            from backend.game_logic.contingent import is_clients_general
            if is_clients_general(marshal):
                return f"General {display}"
    return f"Marshal {display}"


def marshal_title(world, name: str, *, start: bool = False) -> str:
    """SF5-X3 / NPC-12 (Score Finish Step 7 slice 7, October 4, 2026): the ONE
    style for a marshal named in prose — the court's own honorific AND the
    display name together ("Marshal Ney", "General Teulie", "General Mack",
    "the Archduke Charles", "the Emperor Napoleon"), never a roster key
    ("ArchdukeCharles"). `start` capitalises the article when the title opens
    a sentence ("The Archduke Charles WOUNDED at Bohemia"). Every template
    that styles a marshal object reads it; an AST census
    (`tests/test_sf7_s7_the_name_and_the_rank.py`) fails on a new
    `Marshal {...}` literal outside its reasoned allowlist."""
    shown = marshal_honorific(world, name)
    return shown[:1].upper() + shown[1:] if start else shown


def with_indefinite_article(phrase: str) -> str:
    """Prefix "a"/"an" by leading letter ("an Open Borders Agreement")."""
    if not phrase:
        return phrase
    article = "an" if phrase[0].lower() in "aeiou" else "a"
    return f"{article} {phrase}"


# PC-9 (quiet-France played campaign, Aug 3 2026): "The Switzerland has
# ceased to exist." A state's name takes a definite article when it names an
# INSTITUTION (a Duchy, a Republic, a Confederation) or is a plural/compound
# ("the United Provinces", "the Two Sicilies"), and takes none when it is a
# bare proper noun. Carved clients are authored both ways — "Duchy of Warsaw"
# and "Poland" flow through the same sentence — so the article cannot be
# hardcoded into the template.
_INSTITUTION_WORDS = frozenset({
    "duchy", "duchies", "kingdom", "republic", "confederation", "empire",
    "electorate", "principality", "states", "provinces", "union", "league",
    "netherlands", "sicilies", "cantons",
})
# Leading modifiers that make the whole name definite even when no
# institution noun follows ("the United Netherlands", "the Two Sicilies").
_DEFINITE_ARTICLE_HEADS = frozenset({
    "united", "grand", "holy", "papal", "free", "two", "helvetic",
    "batavian", "ligurian", "cisalpine",
})


def takes_definite_article(name: str) -> bool:
    """Whether a state's display name reads with a leading "the"."""
    clean = humanize_entity_name(str(name or "")).strip()
    if not clean:
        return False
    words = [w.lower() for w in clean.split()]
    if words[0] == "the":
        return False  # already carries its own article
    if words[0] in _DEFINITE_ARTICLE_HEADS:
        return True
    if any(w in _INSTITUTION_WORDS for w in words):
        return True
    # "Kingdom of Italy" / "Confederation of the Rhine" — an " of " compound
    # names an institution even when the noun itself is unlisted.
    return "of" in words


def with_definite_article(name: str, capitalize: bool = False) -> str:
    """Render a state name with "the" only where English wants it.

    "Duchy of Warsaw" -> "the Duchy of Warsaw"; "Switzerland" -> "Switzerland".
    `capitalize` for sentence-initial use ("The Duchy of Warsaw has…").
    """
    clean = humanize_entity_name(str(name or "")).strip()
    if not clean or not takes_definite_article(clean):
        return clean
    return f"{'The' if capitalize else 'the'} {clean}"


def possessive(name: str) -> str:
    """"Bavaria's", "the Kingdom of Italy's", "the Papal States'" — SRX-22's
    rule, one source for the letters (AU-10: the moments' lines wrote "The
    Papal States's goodwill")."""
    name = str(name or "")
    return f"{name}'" if name.endswith("s") else f"{name}'s"


# LV-9 (row EP F2, Sept 25 2026): "1 unanswered envoy(s)", "1 turns left",
# "1 more port(s)". The `(s)` hedge was a hand-rolled literal at fourteen
# client sites and two private backend helpers (`emergent_designs._turns`,
# `diplomatic_dialogue._plural`), so a count of one read as a form letter.
# ONE source; `Utils.plural` is its client mirror. Irregulars are the ones
# the game's own nouns need — add a row rather than a literal.
_PLURAL_IRREGULAR = {
    "envoy": "envoys", "man": "men", "corps": "corps", "sail": "sail",
    "province": "provinces", "turn": "turns", "port": "ports",
    "region": "regions", "participant": "participants",
    "petition": "petitions", "funded turn": "funded turns",
}


def plural(n, noun: str) -> str:
    """"1 turn" / "2 turns" / "1 envoy" / "3 envoys" — the count and the
    noun, the noun agreeing with the count. Never the `(s)` hedge."""
    count = int(n)
    if count == 1:
        return f"{count} {noun}"
    word = _PLURAL_IRREGULAR.get(noun)
    if word is None and " " in noun:
        # Row FUN, S16: the irregular is the noun's LAST word — "2 enemy
        # corps", never "2 enemy corpses" (the desk's own count of the corps
        # beside a province said so).
        head, _, last = noun.rpartition(" ")
        if last in _PLURAL_IRREGULAR:
            word = f"{head} {_PLURAL_IRREGULAR[last]}"
    if word is None:
        if noun.endswith(("s", "x", "ch", "sh")):
            word = noun + "es"
        elif noun.endswith("y") and len(noun) > 1 and noun[-2] not in "aeiou":
            word = noun[:-1] + "ies"
        else:
            word = noun + "s"
    return f"{count} {word}"


def actions_words(n) -> str:
    """The price of an order in everyday words — "1 action", "2 actions" (row
    PW, PW2-D1: no price a player acts on says "AP"; golden rule 11)."""
    return plural(int(n), "action")

def proposal_display_name(proposal_type: str) -> str:
    """Translate internal proposal_type to player-readable text."""
    result, raw = _lookup_display_name(PROPOSAL_TYPE_DISPLAY, proposal_type)
    return result or _fallback_display_name(raw, default="Unknown Proposal")


def dialogue_display_name(dialogue_type: str) -> str:
    """Name the dialogue holding the player's attention, for a refusal that
    would otherwise point at nothing."""
    result, raw = _lookup_display_name(DIALOGUE_TYPE_DISPLAY, dialogue_type)
    return result or _fallback_display_name(raw, default="another matter")


def clause_display_name(clause_type: str) -> str:
    """Translate an internal clause or treaty token to player-readable text."""
    result, raw = _lookup_display_name(CLAUSE_TYPE_DISPLAY, clause_type)
    return result or _fallback_display_name(raw, default="Unknown Clause")


def proposal_summary_display_name(proposal_type: str, target_nation: str = "") -> str:
    """Return the rich summary line used in diplomacy dialogue previews."""
    result, raw = _lookup_display_name(PROPOSAL_TYPE_SUMMARY_DISPLAY, proposal_type)
    if result:
        return result
    proposal_label = proposal_display_name(raw)
    if (raw or "").strip().lower() == "vassalage" and target_nation:
        return f"{proposal_label} ({target_nation} becomes a subject state)"
    return proposal_label


def decision_reason_display_name(reason: str) -> str:
    """Backward-compatible alias for decision-reason copy."""
    return diplomatic_decision_reason_display(reason)


def _format_display_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


def _format_clause_detail(clause) -> str:
    if not isinstance(clause, dict):
        return ""
    regions = clause.get("regions", [])
    if isinstance(regions, list) and regions:
        return ", ".join(str(region) for region in regions)
    if "value" in clause:
        return _format_display_value(clause.get("value"))
    if "amount" in clause:
        return _format_display_value(clause.get("amount"))
    if clause.get("type") == "war_bargain":
        named_enemy = clause.get("named_enemy", "")
        claim_region = clause.get("claim_region", "")
        parts = []
        if named_enemy:
            parts.append(f"against {named_enemy}")
        if claim_region:
            parts.append(f"claim on {claim_region}")
        return ", ".join(parts)
    return ""


def _format_popup_clause_line(prefix: str, clause_type: str, clause) -> str:
    if clause_type == "territory_compensate" and isinstance(clause, dict):
        # PC-R7 (ii): the clause's own words — the pointed form names its
        # design (the generic detail would read it as a province paid).
        from backend.game_logic.compensation import compensation_words
        return f"{prefix}: {compensation_words(clause)}"
    label = clause_display_name(clause_type)
    detail = _format_clause_detail(clause)
    term = stream_term_phrase(clause)  # DDB-23
    if detail:
        return f"{prefix}: {label} - {detail}{term}"
    return f"{prefix}: {label}{term}"


def _open_borders_effect_words(proposal_type: str = "") -> str:
    """S14E-23: what an `open_borders` clause DOES, read from the constants that
    do it - `OPEN_MOVEMENT_STATES` (the movement rule `can_enter_territory`
    applies) and the trade the state yields (`trade_for_state`, which already
    knows EA-3's rule). A letter whose own type sits above open borders on the
    ladder (a pact, an alliance) carries the clause inside a state that sets its
    own trade, so the figure is left to that treaty's lines."""
    from backend.game_logic.diplomacy import OPEN_MOVEMENT_STATES, trade_for_state
    from backend.game_logic.treaty import TREATY_STATE_MAP
    parts = []
    state = TREATY_STATE_MAP.get(str(proposal_type or "").strip().lower(), "")
    above = state in OPEN_MOVEMENT_STATES and state != "OPEN_BORDERS"
    if "OPEN_BORDERS" in OPEN_MOVEMENT_STATES:
        movement = "each side's armies may cross the other's provinces"
        if state not in ("ALLIANCE", "DEFENSIVE_ALLIANCE", "VASSAL"):
            # S14G-11 (Pre-Deploy S14h part 1, October 26, 2026): Open Borders is
            # no exemption from the Ansbach trap - a column standing on a province
            # an active guard_neutrality design guards costs the penalty with its
            # holder whatever the letter says (a pact is none either). The trap
            # exempts an ally, a lord and a client (`agendas.guarded_provinces_for`),
            # so a letter whose state IS one of those omits the sentence. The price
            # is the trap's own constant.
            from backend.game_logic.agendas import AGENDA_VIOLATION_RELATION_PENALTY
            movement += (" — but not a province she has declared guarded (Armed "
                         "Neutrality): a column there still offends her "
                         f"(−{abs(int(AGENDA_VIOLATION_RELATION_PENALTY))})")
        parts.append(movement)
    trade = int(trade_for_state("OPEN_BORDERS"))
    if trade > 0 and not above:
        parts.append(f"up to +{trade} gold a turn in trade")
    return "; ".join(parts)


def treaty_state_effect_words(proposal_type: str) -> str:
    """S14E-X95: what signing a non-aggression pact, a defensive alliance or an
    alliance DOES and what breaking it costs - the trade the state yields
    (`trade_for_state`, which already knows EA-3's rule) and the one price
    `break_treaty` charges (`TREATY_BREAK_DP_COST`, `treaty_break_partner_penalty`,
    `TREATY_BREAK_RELATION_ALL`), so the letter says what the click writes.
    An open-borders letter gets the break price alone (S14E-X169): its trade rides
    its own clause line (`_open_borders_effect_words`). "" for every other type
    (a peace, a truce)."""
    kind = str(proposal_type or "").strip().lower()
    if kind not in ("open_borders", "non_aggression", "defensive_alliance", "alliance"):
        return ""
    from backend.game_logic.diplomacy import (
        TREATY_BREAK_DP_COST, TREATY_BREAK_RELATION_ALL, trade_for_state,
        treaty_break_partner_penalty)
    from backend.game_logic.treaty import TREATY_STATE_MAP
    parts = []
    trade = 0 if kind == "open_borders" else int(trade_for_state(TREATY_STATE_MAP.get(kind, "")))
    if trade > 0:
        parts.append(f"up to +{trade} gold a turn in trade")
    parts.append(
        f"breaking it costs {int(TREATY_BREAK_DP_COST)} DP, "
        f"-{int(treaty_break_partner_penalty(kind))} relation with the other signer and "
        f"-{int(TREATY_BREAK_RELATION_ALL)} with every other court")
    return "; ".join(parts)


def _protection_effect_words(proposer: str = "", target: str = "", viewer: str = "",
                             name_of=None) -> str:
    """S14E-X94: what a `protection_promised` clause DOES, read from the code
    and never invented. No ratifier writes it - it mints no guarantee and binds
    no army (`instruments.py`'s Guarantee is its own act, with its own price) -
    and its one reader is the acceptance formula's special-desire arm
    (`diplomacy.SPECIAL_BONUSES`): the court that holds the desire (Saxony,
    +10) weighs it when the clause is in a letter put TO her."""
    from backend.game_logic.diplomacy import SPECIAL_BONUSES
    bonus = int((SPECIAL_BONUSES.get(str(target or ""), {}) or {}).get("protection_promised", 0) or 0)
    if proposer:
        subject = _term_party(proposer, viewer, name_of, subject=True)
        lead = (f"{subject} pledge your protection" if subject == "You"
                else f"{subject} pledges her protection")
    else:
        lead = "a pledge of protection"
    if bonus > 0:
        court = with_definite_article((name_of or display_nation)(str(target)))
        return f"{lead}; it weighs +{bonus} with {court}'s court and binds no army"
    return f"{lead}; a word only: it binds no army and weighs with no court"


def clause_effect_words(clause_type: str, proposal_type: str = "", *, proposer: str = "",
                        target: str = "", viewer: str = "", name_of=None) -> str:
    """S14E-23: the sentence saying what a clause does, for the clause types
    whose effect no other surface names ("" for the rest). S14E-X94: the
    protection pledge, said from the letter's chair when it is known."""
    kind = str(clause_type or "").strip().lower()
    if kind == "open_borders":
        return _open_borders_effect_words(proposal_type)
    if kind == "protection_promised":
        return _protection_effect_words(proposer, target, viewer, name_of)
    return ""


def _term_party(nation, viewer: str, name_of, *, subject: bool = False) -> str:
    """S14E-28: one party of a term, said from the reader's chair - "you" for
    the viewer, else the court's printed name with its article."""
    if viewer and str(nation) == str(viewer):
        return "You" if subject else "you"
    shown = (name_of or display_nation)(str(nation))
    return with_definite_article(shown, capitalize=subject)


# The terms whose line says who pays whom: a lump paid at the signing, a
# stream paid a turn, a province changing hands.
_DIRECTED_TERM_TYPES = frozenset({"gold_lump", "gold_per_turn", "territory_cede", "territory"})


def _directed_term_line(kind: str, term, proposer: str, target: str,
                        viewer: str, name_of) -> str:
    """S14E-28: "Saxony pays you 82 gold at the signing" / "You pay Saxony 100
    gold a turn for as long as the treaty stands" / "You cede Hanover to
    Prussia" - the payer, the payee and the timing of one gold or soil term, or
    "" when the term is not one of those (the caller keeps its old line).

    A sweetener is what the PROPOSER gives the target; a demand is what the
    proposer asks of the target (the ratifier's own reading,
    `treaty.treaty_clauses_of`, including a demand's explicit
    `from_nation` / `to_nation`)."""
    if not isinstance(term, dict) or not viewer:
        return ""
    ttype = str(term.get("type") or "").strip().lower()
    if ttype not in _DIRECTED_TERM_TYPES:
        return ""
    if kind == "offer":
        payer, payee = proposer, target
    else:
        payer = term.get("from_nation") or target
        payee = term.get("to_nation") or proposer
    if not payer or not payee:
        return ""
    subject = _term_party(payer, viewer, name_of, subject=True)
    obj = _term_party(payee, viewer, name_of)
    if ttype in ("territory_cede", "territory"):
        regions = [str(r) for r in (term.get("regions") or []) if r]
        if not regions:
            return ""
        verb = "cede" if subject == "You" else "cedes"
        return f"{subject} {verb} {_join_named(regions)} to {obj}"
    try:
        amount = int(term.get("value", term.get("amount", 0)) or 0)
    except (TypeError, ValueError):
        amount = 0
    if amount <= 0:
        return ""
    verb = "pay" if subject == "You" else "pays"
    if ttype == "gold_lump":
        return f"{subject} {verb} {obj} {amount:,} gold at the signing"
    return f"{subject} {verb} {obj} {amount:,} gold a turn{stream_term_phrase(term)}"


def _crown_term_line(prefix: str, term) -> str:
    """G2 (the played campaign): a `create_client` term names the state it
    erects, the soil it is carved from and who reigns — the counter-offer's
    popup and the mailbox read "Demand: Client state erected - 1" for the
    Kingdom of Hungary under Soult. One composition with the table's own
    (`crowns.king_clause_words`); '' for every other term."""
    if not isinstance(term, dict) or str(term.get("type") or "") != "create_client":
        return ""
    client = str(term.get("client_display_name") or term.get("tag") or "").strip()
    if not client:
        return ""
    from backend.game_logic.crowns import king_clause_words
    provinces = [str(p) for p in (term.get("provinces") or []) if p]
    soil = f" out of {', '.join(provinces)}" if provinces else ""
    return f"{prefix}: {client} erected{soil}{king_clause_words(term)}"


def _proposal_term_lines(terms: dict, *, viewer: str = "", proposer: str = "",
                         target: str = "", name_of=None) -> list[str]:
    """The popup lines of a proposal's own terms - clauses, demands, offers -
    with no base line and no fallback (the pieces `build_proposal_popup_clauses`
    and `counter_offer_clause_lines` both stand on).

    S14E-28: with a `viewer` (the reader's nation) a gold or soil term says who
    pays whom and when - the letter's own `proposer_nation` / `target_nation`
    when it carries them, else the `proposer` / `target` the caller knows.
    Without one the lines read as they always did. S14E-23: an `open_borders`
    clause carries its effect."""
    proposer = str(terms.get("proposer_nation") or terms.get("proposer") or proposer or "")
    target = str(terms.get("target_nation") or terms.get("target") or target or "")
    proposal_type = str(terms.get("type") or terms.get("proposal_type") or "")
    lines = []
    for clause in terms.get("clauses", []):
        clause_type = clause.get("type", "unknown") if isinstance(clause, dict) else clause
        line = _format_popup_clause_line("Clause", clause_type, clause)
        effect = clause_effect_words(clause_type, proposal_type, proposer=proposer,
                                     target=target, viewer=viewer, name_of=name_of)
        lines.append(f"{line} - {effect}" if effect else line)

    for demand in terms.get("demands", []):
        lines.append(_directed_term_line("demand", demand, proposer, target, viewer, name_of)
                     or _crown_term_line("Demand", demand)
                     or _format_popup_clause_line("Demand", demand.get("type", "unknown"), demand))

    for sweetener in terms.get("sweeteners", []):
        lines.append(_directed_term_line("offer", sweetener, proposer, target, viewer, name_of)
                     or _format_popup_clause_line("Offer", sweetener.get("type", "unknown"), sweetener))
    return lines


def build_proposal_popup_clauses(terms: dict, *, include_base: bool = True, viewer: str = "",
                                 proposer: str = "", target: str = "", name_of=None) -> list[str]:
    """Build incoming proposal popup clause strings from backend-owned labels."""
    clauses = []
    proposal_type = terms.get("type") or terms.get("proposal_type") or "unknown"
    if include_base:
        clauses.append(f"Proposal: {proposal_display_name(proposal_type)}")

    clauses.extend(_proposal_term_lines(terms, viewer=viewer, proposer=proposer,
                                        target=target, name_of=name_of))

    if not clauses:
        # S14D-X13 (October 24, 2026): a letter that names nothing is not a
        # letter - when the type is known the line says WHICH proposal; the
        # generic words are for a terms dict that carries no type at all.
        if str(proposal_type).strip().lower() not in ("", "unknown"):
            return [f"Proposal: {proposal_display_name(proposal_type)}"]
        return ["Diplomatic proposal"]
    return clauses


# S14D-X13 (Pre-Deploy S14d part 2, October 24, 2026): a counter-offer is a
# DIFF of the draft the player sent. `generate_counter_offer` only removes a
# term, adds a term, or both; the letter used to print the counter's own terms
# and nothing of what was removed - a vassalage that struck its tribute read
# "Diplomatic proposal" with no terms, the 126 gold a turn the court refused
# unnamed. The three term lists, in the popup's own order, with the word each
# prefixes its line with ("Demand: ...", "Offer: ...", "Clause: ...").
_COUNTER_TERM_FIELDS = (("clauses", "clause"), ("demands", "demand"), ("sweeteners", "offer"))


def _canon_term_value(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {str(k): _canon_term_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canon_term_value(v) for v in value]
    return value


def _counter_term_key(term) -> str:
    """Comparable identity of one clause/demand/sweetener: a bare clause
    string and `{"type": ...}` are the same clause, a type compares without
    its case, and 126 equals 126.0."""
    import json
    if isinstance(term, dict):
        canon = _canon_term_value(term)
        canon["type"] = str(canon.get("type") or "").strip().lower()
    else:
        canon = {"type": str(term or "").strip().lower()}
    return json.dumps(canon, sort_keys=True, default=str)


def counter_struck_terms(original, counter) -> list[tuple[str, object]]:
    """The terms of the draft a counter-offer REMOVED, as `(kind, term)` pairs
    (kind: "clause", "demand" or "offer"), in the popup's own order. A multiset
    difference by identity - a term the counter kept, in any position, is not
    struck; a term whose figure changed reads as struck (the old figure) and
    as a term of the counter (the new one). (S14G-23: the popup's reader,
    `_counter_offer_parts`, pairs a changed GOLD figure's two halves into one
    "Added by ..." / "Cut by ..." line; this function stays the raw diff.)"""
    if not isinstance(original, dict) or not isinstance(counter, dict):
        return []
    struck = []
    for field, kind in _COUNTER_TERM_FIELDS:
        kept: dict[str, int] = {}
        for term in (counter.get(field) or []):
            key = _counter_term_key(term)
            kept[key] = kept.get(key, 0) + 1
        for term in (original.get(field) or []):
            key = _counter_term_key(term)
            if kept.get(key, 0) > 0:
                kept[key] -= 1
            else:
                struck.append((kind, term))
    return struck


def _struck_gold_line(kind: str, term, proposal_type, counter, *, viewer: str, proposer: str,
                      target: str, name_of) -> str:
    """S14G-X111 (Pre-Deploy S14h part 2, October 26, 2026): a struck GOLD
    term says who paid it - the sibling of S14G-X110 (the added / cut lines).
    "Struck demand: Gold per turn - 20 for 5 turns" named no payer; it reads
    "Struck demand: Prussia pays you 20 gold a turn for 5 turns" (or "you pay"),
    and the vassalage tribute "Struck: the tribute - Bavaria pays you 154 gold a
    turn for 10 turns". "" for any other term, or when the parties are not known
    (the caller keeps the old wording)."""
    if kind not in ("offer", "demand"):
        return ""
    flow = _gold_flow_words(kind, term, counter, proposer=proposer, target=target,
                            viewer=viewer, name_of=name_of)
    amount = _gold_term_sum(term)
    if not flow or amount is None:
        return ""
    is_lump = str(term.get("type") or "").strip().lower() == "gold_lump"
    if is_lump:
        sum_words = f"{amount:,} gold at the signing"
    else:
        sum_words = f"{amount:,} gold a turn{stream_term_phrase(term)}"
    if kind == "demand" and not is_lump and str(proposal_type).strip().lower() == "vassalage":
        # the gold a turn a vassalage demands IS the tribute (as before)
        return f"Struck: the tribute - {flow} {sum_words}"
    return f"Struck {kind}: {flow} {sum_words}"


def _struck_line(kind: str, term, proposal_type, *, counter=None, viewer: str = "",
                 proposer: str = "", target: str = "", name_of=None) -> str:
    gold = _struck_gold_line(kind, term, proposal_type, counter, viewer=viewer,
                             proposer=proposer, target=target, name_of=name_of)
    if gold:
        return gold
    term_type = term.get("type", "unknown") if isinstance(term, dict) else term
    if (kind == "demand" and isinstance(term, dict)
            and str(proposal_type).strip().lower() == "vassalage"
            and str(term_type).strip().lower() == "gold_per_turn"):
        # In a vassalage the gold a turn the draft demands IS the tribute.
        try:
            amount = int(term.get("value", term.get("amount")))
        except (TypeError, ValueError):
            amount = None
        if amount is not None:
            return f"Struck: the tribute - {amount} gold a turn{stream_term_phrase(term)}"
    return _format_popup_clause_line(f"Struck {kind}", term_type, term)


def counter_struck_lines(original, counter) -> list[str]:
    """One line per term the counter-offer removed ("Struck: the tribute -
    Bavaria pays France 126 gold a turn for as long as the treaty stands");
    empty when it removed none. S14G-X111: a struck gold term names its payer
    from the draft's own parties (no reader here: names, never "you")."""
    proposal_type = ""
    if isinstance(original, dict):
        proposal_type = original.get("type") or original.get("proposal_type") or ""
    return [_struck_line(kind, term, proposal_type, counter=original)
            for kind, term in counter_struck_terms(original, counter)]


def counter_offer_clause_lines(original, counter, *, viewer: str = "", proposer: str = "",
                               target: str = "", name_of=None) -> list[str]:
    """The Revised Terms of a counter-offer letter: what the court STRUCK from
    the draft it was sent, and what it KEPT.

    A counter that struck something leads with the proposal's own name
    ("Proposal: Vassalage"), then each struck term, then the terms the counter
    carries (the draft's survivors and anything the court added), in the lines
    every other letter uses. A counter that struck nothing reads as it always
    did - its own terms - and a counter with no terms at all still says WHICH
    proposal it answers. S14E-28: the kept terms say who pays whom when the
    caller names the `viewer` (see `_proposal_term_lines`).

    S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the diff marks what
    the court ADDED as it marks what it struck. Bavaria's counter to a
    vassalage added a second gold sweetener and the letter printed "You pay
    Bavaria 142 gold at the signing; You pay Bavaria 100 gold at the signing"
    with nothing marked new - only by adding the two lines could the player
    see 242 gold would go out. The change lines now lead (struck, then
    added), each marked - "Added by Bavaria: you pay 100 gold more (242 at the
    signing)" for a raised sum, "Added by Bavaria: <the term>" for a new term
    - and the lines after them are the draft's survivors.

    S14G-X110 (Pre-Deploy S14h part 2, October 26, 2026): a raised or lowered
    gold line says WHO PAYS from the reader's chair - "you pay 100 gold more"
    when the reader is the payer, "Bavaria pays you 100 gold more" when the
    reader is paid (`_gold_flow_words`)."""
    base, changes, kept = _counter_offer_parts(
        original, counter, viewer=viewer, proposer=proposer, target=target,
        name_of=name_of)
    if changes:
        return [base] + changes + kept
    return kept or [base]


def _counter_merged_view(terms) -> dict:
    """S14G-23: a draft as the diff reads it - the same-shape gold sweeteners
    folded into one line (`ai_diplomacy.merged_gold_sweeteners`), so a counter
    in the old two-line shape and one the builders now raise in place read the
    same. A shallow copy; the input is untouched."""
    view = dict(terms) if isinstance(terms, dict) else {}
    sweeteners = view.get("sweeteners")
    if isinstance(sweeteners, (list, tuple)) and len(sweeteners) > 1:
        from backend.game_logic.ai_diplomacy import merged_gold_sweeteners
        view["sweeteners"] = merged_gold_sweeteners(sweeteners)
    return view


def _counter_added_terms(original: dict, counter: dict) -> tuple[list[tuple[str, object]], dict]:
    """S14G-23: the terms of `counter` the draft did not carry, as `(kind,
    term)` pairs in the counter's own order (a multiset difference by identity,
    the mirror of `counter_struck_terms`), and a copy of the counter holding
    only its SURVIVORS - the terms the draft carried too."""
    added: list[tuple[str, object]] = []
    survivors = dict(counter)
    for field, kind in _COUNTER_TERM_FIELDS:
        have: dict[str, int] = {}
        for term in (original.get(field) or []):
            key = _counter_term_key(term)
            have[key] = have.get(key, 0) + 1
        kept = []
        for term in (counter.get(field) or []):
            key = _counter_term_key(term)
            if have.get(key, 0) > 0:
                have[key] -= 1
                kept.append(term)
            else:
                added.append((kind, term))
        survivors[field] = kept
    return added, survivors


def _gold_term_sum(term) -> int | None:
    """The figure of a gold lump or stream, or None for any other term."""
    if not isinstance(term, dict):
        return None
    if str(term.get("type") or "").strip().lower() not in ("gold_lump", "gold_per_turn"):
        return None
    try:
        return int(term.get("value", term.get("amount")))
    except (TypeError, ValueError):
        return None


def _gold_term_signature(kind: str, term) -> str:
    """Identity of a gold term apart from its figure (kind, type, turns and
    every other key): two terms that share it are one line at two sums."""
    import json
    body = {k: v for k, v in _canon_term_value(term).items() if k not in ("value", "amount")}
    body["type"] = str(body.get("type") or "").strip().lower()
    return f"{kind}|" + json.dumps(body, sort_keys=True, default=str)


def _gold_flow_words(kind: str, term, counter, *, proposer: str = "", target: str = "",
                     viewer: str = "", name_of=None) -> str:
    """S14G-X110 (Pre-Deploy S14h part 2, October 26, 2026): WHO PAYS on one
    gold term, said from the reader's chair - "you pay" when the viewer is the
    payer, "Bavaria pays you" when the viewer is paid, "France pays Bavaria"
    when no reader is named (the turn line's reader-less route). The payer and
    the payee are `_directed_term_line`'s own reading: a sweetener is what the
    PROPOSER gives the target; a demand is what the proposer asks of the target
    (its explicit `from_nation` / `to_nation` win). The letter's own
    `proposer_nation` / `target_nation` win over the caller's. "" for a term
    that is not gold, or when the parties are not known (the caller keeps its
    old wording)."""
    if _gold_term_sum(term) is None:
        return ""
    counter = counter if isinstance(counter, dict) else {}
    proposer = str(counter.get("proposer_nation") or counter.get("proposer") or proposer or "")
    target = str(counter.get("target_nation") or counter.get("target") or target or "")
    if kind == "offer":
        payer, payee = proposer, target
    else:
        payer = term.get("from_nation") or target
        payee = term.get("to_nation") or proposer
    if not payer or not payee:
        return ""
    subject = _term_party(payer, viewer, name_of)
    if subject == "you":
        # the court named in the line's lead is the letter's other party: when
        # the payee is someone else (a demand that sends the purse to an ally)
        # the payee is named
        other = proposer if str(proposer) != str(viewer) else target
        return "you pay" if str(payee) == str(other) else f"you pay {_term_party(payee, viewer, name_of)}"
    return f"{subject} pays {_term_party(payee, viewer, name_of)}"


def _changed_gold_line(court_phrase: str, kind: str, term, delta: int, total: int,
                       proposal_type, *, counter=None, viewer: str = "", proposer: str = "",
                       target: str = "", name_of=None) -> str:
    """"Added by Bavaria: you pay 100 gold more (242 at the signing)" - the
    figure the court put on a gold line the draft already carried, and the sum
    the line now makes; a figure she lowered reads "Cut by Bavaria: the tribute
    - Bavaria pays you 46 gold a turn less (80 a turn ...)". In a vassalage the
    gold a turn a demand names is the tribute and says so, as the struck line
    does.

    S14G-X110 (Pre-Deploy S14h part 2, October 26, 2026): the line says WHO
    PAYS (`_gold_flow_words`) - "Added by Bavaria: 100 gold more" left the
    reader to work out whose purse the 100 came out of. With no parties known
    the line reads as it did."""
    lead = (("Added by" if delta > 0 else "Cut by") + f" {court_phrase}: "
            if court_phrase else ("Added: " if delta > 0 else "Cut: "))
    more = "more" if delta > 0 else "less"
    size = abs(int(delta))
    flow = _gold_flow_words(kind, term, counter, proposer=proposer, target=target,
                            viewer=viewer, name_of=name_of)
    flow = f"{flow} " if flow else ""
    if str(term.get("type") or "").strip().lower() == "gold_lump":
        return f"{lead}{flow}{size:,} gold {more} ({total:,} at the signing)"
    tribute = ("the tribute - " if (kind == "demand"
                                    and str(proposal_type).strip().lower() == "vassalage") else "")
    return (f"{lead}{tribute}{flow}{size:,} gold a turn {more} "
            f"({total:,} a turn{stream_term_phrase(term)})")


_TERM_LABEL_PREFIX = re.compile(r"^(?:Clause|Offer|Demand): ")


def _added_term_line(court_phrase: str, kind: str, term, counter: dict, *,
                     viewer: str, proposer: str, target: str, name_of) -> str:
    """"Added by Bavaria: <the term's own popup line>" - the line every other
    letter prints for the term (its label dropped, "Added by" says it).

    S14G-X110 (Pre-Deploy S14h part 2, October 26, 2026): a NEW gold term read
    without a reader named no payer ("Added: Gold lump (100)"); it now reads
    "Added: France pays Bavaria 100 gold at the signing". With a reader the
    popup's own directed line already says who pays ("You pay Bavaria 100 gold
    at the signing") and is unchanged."""
    if not viewer:
        flow = _gold_flow_words(kind, term, counter, proposer=proposer, target=target,
                                viewer=viewer, name_of=name_of)
        amount = _gold_term_sum(term)
        if flow and amount is not None:
            when = (" at the signing" if str(term.get("type") or "").strip().lower() == "gold_lump"
                    else f" a turn{stream_term_phrase(term)}")
            return (f"Added by {court_phrase}: " if court_phrase else "Added: ") + (
                f"{flow} {amount:,} gold{when}")
    lone = {"type": counter.get("type") or counter.get("proposal_type") or "",
            "proposer_nation": counter.get("proposer_nation") or "",
            "target_nation": counter.get("target_nation") or "",
            "clauses": [], "demands": [], "sweeteners": []}
    lone[{"clause": "clauses", "demand": "demands", "offer": "sweeteners"}[kind]] = [term]
    lines = _proposal_term_lines(lone, viewer=viewer, proposer=proposer,
                                 target=target, name_of=name_of)
    text = _TERM_LABEL_PREFIX.sub("", lines[0]) if lines else str(term)
    return (f"Added by {court_phrase}: " if court_phrase else "Added: ") + text


def _counter_court(original: dict, counter: dict, *, viewer: str, proposer: str,
                   target: str, name_of) -> str:
    """The court that wrote a counter, as the reader reads her name: the party
    of the letter that is not the reader ("" when the reader is not named)."""
    if not viewer:
        return ""
    first = str(counter.get("proposer_nation") or original.get("proposer_nation") or proposer or "")
    second = str(counter.get("target_nation") or original.get("target_nation") or target or "")
    court = first if (first and first != viewer) else (second if second != viewer else "")
    return _term_party(court, viewer, name_of) if court else ""


def _counter_offer_parts(original, counter, *, viewer: str = "", proposer: str = "",
                         target: str = "", name_of=None) -> tuple[str, list[str], list[str]]:
    """S14G-23: a counter-offer split into its three readings - `(base, changes,
    kept)`: the proposal's own name line, the lines of what the court CHANGED
    (struck terms, then added or raised ones, each marked) and the lines of the
    terms she kept. ONE reader for the popup (`counter_offer_clause_lines`) and
    the turn line (`format_proposal_summary` with an `original`)."""
    counter = _counter_merged_view(counter)
    original_dict = _counter_merged_view(original)
    struck = list(counter_struck_terms(original_dict, counter))
    added, survivors = _counter_added_terms(original_dict, counter)
    proposal_type = (counter.get("type") or counter.get("proposal_type")
                     or original_dict.get("type") or original_dict.get("proposal_type")
                     or "unknown")
    if str(proposal_type).strip().lower() in ("", "unknown"):
        base = "Diplomatic proposal"          # a typeless draft keeps the generic words
    else:
        base = f"Proposal: {proposal_display_name(proposal_type)}"
    original_type = original_dict.get("type") or original_dict.get("proposal_type") or ""
    court = _counter_court(original_dict, counter, viewer=viewer, proposer=proposer,
                           target=target, name_of=name_of)
    changes: list[str] = []
    added_lines: list[str] = []
    for kind, term in added:
        total = _gold_term_sum(term)
        mate = None
        if total is not None and kind in ("offer", "demand"):
            signature = _gold_term_signature(kind, term)
            for entry in struck:
                old = _gold_term_sum(entry[1])
                if (entry[0] == kind and old is not None and old != total
                        and _gold_term_signature(*entry) == signature):
                    mate = (entry, old)
                    break
        if mate is not None:
            struck.remove(mate[0])
            # S14G-X110: the line names who pays, so it is handed the chair.
            added_lines.append(_changed_gold_line(
                court, kind, term, total - mate[1], total, original_type,
                counter=counter, viewer=viewer, proposer=proposer, target=target,
                name_of=name_of))
        else:
            added_lines.append(_added_term_line(
                court, kind, term, counter, viewer=viewer, proposer=proposer,
                target=target, name_of=name_of))
    # S14G-X111: a struck gold term names its payer too - the DRAFT's parties
    # (the term belonged to it), the counter's where the draft names none.
    struck_from = original_dict if (original_dict.get("proposer_nation")
                                    or original_dict.get("target_nation")) else counter
    changes.extend(_struck_line(kind, term, original_type, counter=struck_from, viewer=viewer,
                                proposer=proposer, target=target, name_of=name_of)
                   for kind, term in struck)
    changes.extend(added_lines)
    kept = _proposal_term_lines(survivors, viewer=viewer, proposer=proposer,
                                target=target, name_of=name_of)
    return base, changes, kept


def counter_summary_with_struck(summary: str, original, counter, *, viewer: str = "",
                                proposer: str = "", target: str = "", name_of=None) -> str:
    """The text of a counter-offer in the dialogue and the event line - one
    renderer with the popup. S14G-23 (Pre-Deploy S14h part 2, October 26,
    2026): with a `viewer` the whole body is `format_proposal_summary`'s reading
    of the counter AS A DIFF OF THE DRAFT (the popup's own lines: "You pay
    Bavaria 142 gold at the signing", "Added by Bavaria: 100 gold more (242 at
    the signing)"), where the summary used to say "France offers 142 gold;
    France offers 100 gold" and mark only what was struck. Without one (a caller
    that does not know the reader) `summary` stands with a "  - ..." line
    appended for each term the counter struck or added."""
    if viewer:
        return format_proposal_summary(counter, original=original, reader={
            "viewer": viewer, "proposer": proposer, "target": target, "name_of": name_of})
    _base, changes, _kept = _counter_offer_parts(original, counter)
    if not changes:
        return summary
    return summary + "".join(f"\n  - {line}" for line in changes)


def _dropped_demand_phrase(term) -> str:
    """One demand said as the thing asked, for the sentence that names it
    dropped: "154 gold a turn for 10 turns", "300 gold", "Tyrol"."""
    if not isinstance(term, dict):
        return clause_display_name(str(term or "demand")).lower()
    ttype = str(term.get("type") or "").strip().lower()
    try:
        amount = int(term.get("value", term.get("amount")))
    except (TypeError, ValueError):
        amount = None
    if ttype == "gold_per_turn" and amount is not None:
        return f"{amount:,} gold a turn{stream_term_phrase(term)}"
    if ttype == "gold_lump" and amount is not None:
        return f"{amount:,} gold"
    if ttype in ("territory_cede", "territory"):
        regions = [str(r) for r in (term.get("regions") or []) if r]
        return _join_named(regions) if regions else "territory"
    if ttype == "ap_per_turn" and amount is not None:
        return f"{amount:,} action point{'s' if amount != 1 else ''} a turn{stream_term_phrase(term)}"
    detail = _format_clause_detail(term)
    label = clause_display_name(ttype).lower()
    return f"{label} ({detail})" if detail else label


def dropped_demands_words(demands) -> str:
    """S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the sentence that
    names the demands a "More generous" click set aside - "Your demands were
    set aside: 154 gold a turn for 10 turns." The click cleared the draft's
    demands (a generous round asks nothing) and said nothing of it, so the
    player who looked for the 154-gold-a-turn tribute afterwards blamed the
    counter. "" when the draft held none."""
    phrases = []
    for term in demands or []:
        phrase = _dropped_demand_phrase(term)
        if phrase and phrase not in phrases:
            phrases.append(phrase)
    if not phrases:
        return ""
    return "Your demands were set aside: " + "; ".join(phrases) + "."


# S14G-26 (Pre-Deploy S14h part 2, October 26, 2026): a settlement draft is
# kept until the turn ends - `advance_turn` sets every unratified draft aside
# (SC-28 / PF-2, by design) - and five surfaces promise the keep: the Back Out
# reply, the war card's badge, Talleyrand's recovery line, the Back Out
# discard-confirm and the set-aside notice. "Kept" alone read as kept for
# good (diplomacy #13: the table opened on turn 2, Back Out read "kept", and
# turn 3 began with "set aside at turn's end"). The bound is said HERE, once;
# every surface calls `settlement_draft_words`.
# Row PW (plain words, November 18, 2026): the two lines that named a button
# say the button's name as it now reads ("Make peace" — "Open Settlement" and
# "reopen Settlement" are no longer on any face).
_SETTLEMENT_DRAFT_BOUND = {
    "reply": "Your draft is kept until the turn ends — press Make peace again this turn to carry on.",
    "badge": "Draft kept until the turn ends — Make peace picks your terms up again.",
    "until": "until the turn ends",
    "set_aside": "(a draft lasts one turn)",
}


def settlement_draft_words(surface: str) -> str:
    """The bound on a kept settlement draft, in the words of one surface:
    "reply" (the Back Out reply), "badge" (the war card), "until" (the phrase
    Talleyrand's recovery and discard-confirm lines splice in) and "set_aside"
    (the suffix of the turn-end notice)."""
    return _SETTLEMENT_DRAFT_BOUND[surface]


# DDB-23 (Pre-Deploy S13b part 2): a stream — gold, actions or men a turn —
# names its term on every line that offers or demands it. A bilateral stream
# carries no `turns` (it runs while the treaty stands); a settlement stream
# carries its turns.
STREAM_TERM_TYPES = frozenset({"gold_per_turn", "ap_per_turn", "manpower_per_turn"})


def stream_term_phrase(term) -> str:
    """" for 5 turns" / " for as long as the treaty stands" — "" for a
    term that is not a stream."""
    if not isinstance(term, dict):
        return ""
    if str(term.get("type") or "").strip().lower() not in STREAM_TERM_TYPES:
        return ""
    try:
        turns = int(term.get("turns") or 0)
    except (TypeError, ValueError):
        turns = 0
    if turns > 0:
        return f" for {turns} turn{'s' if turns != 1 else ''}"
    return " for as long as the treaty stands"


def _join_named(names: list) -> str:
    names = [str(n) for n in names if n]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _clause_gold_by_pair(clauses) -> dict:
    """{(payer, payee): total gold} of the `gold_lump` clauses in a list."""
    totals: dict = {}
    for clause in clauses or []:
        if not isinstance(clause, dict) or clause.get("type") != "gold_lump":
            continue
        try:
            amount = abs(int(clause.get("amount", 0) or 0))
        except (TypeError, ValueError):
            amount = 0
        pair = (str(clause.get("from") or ""), str(clause.get("to") or ""))
        totals[pair] = totals.get(pair, 0) + amount
    return totals


def treaty_receipt_lines(promised, applied, viewer: str, *, name_of=None, dropped=()) -> list[str]:
    """S14E-28: the RECEIPT of a signed treaty - what the ratifier actually
    applied, in the reader's own terms. `promised` is the treaty's clause list
    (`treaty.treaty_clauses_of`), `applied` the clauses `_ratify_one_time_clauses`
    carried out (a gold lump at the amount the payer's purse could meet, a
    cession at the provinces that moved), `dropped` the cessions it named as not
    carried. Shown == applied: a lump short of its promise says so.

    "Saxony paid 82 gold into the treasury." / "You paid Prussia 2,400 gold
    from the treasury." / "Saxony ceded Hanover to you." Only the lines the
    viewer is a party to; a peace's own summary stands in for these."""
    lines: list[str] = []
    paid = _clause_gold_by_pair(applied)
    for (payer, payee), want in _clause_gold_by_pair(promised).items():
        if want <= 0 or viewer not in (payer, payee):
            continue
        got = paid.get((payer, payee), 0)
        who = _term_party(payer, viewer, name_of, subject=True)
        to_who = _term_party(payee, viewer, name_of)
        if payee == viewer:
            if got >= want:
                lines.append(f"{who} paid {got:,} gold into the treasury.")
            elif got > 0:
                lines.append(f"{who} could pay only {got:,} of the {want:,} gold promised"
                             f" - the treasury held no more.")
            else:
                lines.append(f"{who} paid none of the {want:,} gold promised"
                             f" - the treasury was empty.")
        else:
            if got >= want:
                lines.append(f"You paid {to_who} {got:,} gold from the treasury.")
            elif got > 0:
                lines.append(f"You could pay only {got:,} of the {want:,} gold owed to {to_who}"
                             f" - the treasury held no more.")
            else:
                lines.append(f"You paid none of the {want:,} gold owed to {to_who}"
                             f" - the treasury was empty.")
    for clause in applied or []:
        if not isinstance(clause, dict) or clause.get("type") != "territory_cede":
            continue
        giver, taker = str(clause.get("from") or ""), str(clause.get("to") or "")
        regions = [str(r) for r in (clause.get("regions") or []) if r]
        if not regions or viewer not in (giver, taker):
            continue
        who = _term_party(giver, viewer, name_of, subject=True)
        lines.append(f"{who} ceded {_join_named(regions)} to {_term_party(taker, viewer, name_of)}.")
    for note in dropped or []:
        if note:
            lines.append(f"Not carried: {note}.")
    return lines


def treaty_receipt_gold(applied, viewer: str) -> int:
    """GR-11 (November 9, 2026): the gold the applied lumps moved through the
    viewer's purse, signed - received minus paid. It is the figure behind the
    receipt's sentences ("You paid Bavaria 150 gold from the treasury." reads
    -150), so an instrument measuring the chest across a signing reads a
    number, never the prose. 0 when the viewer is party to no lump; always an
    int (Rule 2)."""
    total = 0
    for (payer, payee), amount in _clause_gold_by_pair(applied).items():
        if payee == viewer:
            total += amount
        if payer == viewer:
            total -= amount
    return int(total)


def treaty_receipt_text(treaty_event) -> str:
    """S14E-28: a signed treaty's receipt as the run of sentences the accept
    handlers append to "Treaty signed: ..." - "" for a peace (its ratified-terms
    summary is the receipt) and for a treaty that applied nothing."""
    if not isinstance(treaty_event, dict) or treaty_event.get("peace_ratification_summary"):
        return ""
    return " ".join(str(line) for line in (treaty_event.get("receipt_lines") or []) if line)


def claim_clause_noun(term, court: str = "", *, name_of=None) -> str:
    """S14E-6 (Pre-Deploy S14f part 1, October 24, 2026): the noun phrase for
    ONE settlement clause that overreaches the field — "the demand for Beira
    on Portugal", "the 300-gold indemnity on Portugal", "the alliance forced
    upon Austria" — so the legitimacy blocker names the clause and the court,
    never just "the terms". `court` is the court the clause is read on;
    `name_of` renders a nation key (default: the R7 table)."""
    if not isinstance(term, dict):
        return "the terms"
    show = name_of or display_nation
    ttype = str(term.get("type") or "")
    frm = str(term.get("from") or term.get("from_nation") or term.get("lord_nation") or "")
    on = show(court or frm) if (court or frm) else ""
    suffix = f" on {on}" if on else ""
    try:
        amount = int(term.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0
    regions = []
    for key in ("region", "regions", "provinces"):
        value = term.get(key)
        if isinstance(value, str) and value:
            regions.append(value)
        elif isinstance(value, (list, tuple)):
            regions.extend(str(v) for v in value if v)
    land = _join_named(list(dict.fromkeys(regions)))
    if ttype in ("territory_cede", "territory", "territory_return"):
        return f"the demand for {land}{suffix}" if land else f"the cession{suffix}"
    if ttype in ("gold_indemnity", "gold_lump"):
        return f"the {amount:,}-gold indemnity{suffix}" if amount > 0 else f"the indemnity{suffix}"
    if ttype == "gold_per_turn":
        turns = 0
        try:
            turns = int(term.get("turns") or 0)
        except (TypeError, ValueError):
            turns = 0
        if amount > 0 and turns > 0:
            return f"the {amount:,}-gold-a-turn tribute for {turns} turn{'s' if turns != 1 else ''}{suffix}"
        return f"the tribute{suffix}"
    if ttype == "forced_alliance":
        return f"the alliance forced upon {show(frm or court)}"
    if ttype == "vassalage":
        return f"the vassalage of {show(frm or court)}"
    if ttype == "subjugation":
        return f"the subjugation of {show(frm or court)}"
    if ttype == "liberation":
        freed = str(term.get("vassal_nation") or "")
        return f"the liberation of {show(freed)}" if freed else "the liberation"
    if ttype == "vassal_transfer":
        moved = str(term.get("vassal") or "")
        return f"the transfer of {show(moved)}{suffix}" if moved else f"the transfer of a vassal{suffix}"
    if ttype == "create_client":
        # DY-6: and who reigns (" under Murat").
        from backend.game_logic.crowns import king_clause_words
        client = str(term.get("client_display_name") or term.get("tag") or "")
        king = king_clause_words(term)
        return f"the erection of {client}{king}{suffix}" if client else f"the new client state{suffix}"
    if ttype == "continental_system_join":
        return f"{show(frm or court)}'s entry into the Continental System"
    if ttype == "territory_compensate":
        return f"the compensation in {land}{suffix}" if land else f"the compensation{suffix}"
    return f"the {clause_display_name(ttype).lower()}{suffix}"


def claim_clauses_phrase(terms, court: str = "", *, name_of=None) -> str:
    """The offending clauses of one court, said once: the first two named,
    the rest counted ("the demand for Beira on Portugal and the 300-gold
    indemnity on Portugal", "… and 2 more")."""
    nouns = []
    for term in terms or []:
        noun = claim_clause_noun(term, court, name_of=name_of)
        if noun and noun not in nouns:
            nouns.append(noun)
    if not nouns:
        return "the terms"
    if len(nouns) <= 2:
        return " and ".join(nouns)
    return f"{nouns[0]}, {nouns[1]} and {len(nouns) - 2} more"


def tier_mismatch_cure(court: str, *, plural: bool = False, can_drop: bool = True,
                       name_of=None) -> str:
    """The way out of a legitimacy mismatch, in controls the table has: the
    clause's Remove, or — where the court's row offers it (a holdout, with
    another court left at the table) — its Drop. Never a typed line."""
    show = name_of or display_nation
    cure = "remove them" if plural else "remove it"
    if can_drop and court:
        return f"{cure}, or drop {show(court)}"
    return cure


def _province_key(name) -> str:
    """A province name or a `territory_<province>` clause tail, comparable:
    "Lower Saxony", "lower_saxony" and "LowerSaxony" are one key."""
    return "".join(ch for ch in str(name or "").lower() if ch.isalnum())


def _structured_cession_keys(terms: dict) -> set:
    """S14G-X36: the provinces the package's STRUCTURED cessions name (a
    demand or a sweetener of type territory_cede / territory), as
    `_province_key`s."""
    keys = set()
    for bucket in ("demands", "sweeteners"):
        for item in (terms.get(bucket) or []):
            if (isinstance(item, dict)
                    and str(item.get("type", "")).strip().lower() in ("territory_cede", "territory")):
                keys.update(_province_key(r) for r in (item.get("regions") or []) if r)
    return keys


def format_terms_for_display(terms: dict, proposal_type: str, target_nation: str) -> list[str]:
    """Convert a proposal terms dict into player-facing summary lines."""
    lines = []
    target_label = target_nation or terms.get("target_nation") or "Target nation"
    proposal_key = terms.get("type") or proposal_type
    # S14E-X165 (the XF3 sweep): the player's own pact / alliance draft says what
    # its state yields and what breaking it costs, as the incoming letter does.
    _state_effect = treaty_state_effect_words(str(proposal_key))
    lines.append(proposal_summary_display_name(proposal_key, target_label)
                 + (f" - {_state_effect}" if _state_effect else ""))

    # S14G-X36 (Pre-Deploy S14h part 1, October 26, 2026): the legacy string
    # clause "territory_flanders" and the structured cession ({"type":
    # "territory_cede", "regions": ["Flanders"]}) are ONE term on a drafted
    # package (the design confirm's peace carries both) - the summary printed it
    # twice ("Territory Flanders", then "France cedes Flanders"). The structured
    # clause is the line the client reads (`annotated_terms`); the string clause
    # is dropped when a structured one names the same province, and stands alone
    # when none does.
    _ceded = _structured_cession_keys(terms)
    for clause in terms.get("clauses", []):
        clause_type = clause.get("type", "unknown") if isinstance(clause, dict) else clause
        if (isinstance(clause, str) and _ceded
                and clause.strip().lower().startswith("territory_")
                and _province_key(clause.strip()[len("territory_"):]) in _ceded):
            continue
        if str(clause_type).strip().lower() == "open_borders":
            # S14E-23: the player's own draft says what the clause does too.
            _effect = clause_effect_words("open_borders", str(proposal_key))
            lines.append("Open borders included" + (f" - {_effect}" if _effect else ""))
            continue
        if str(clause_type).strip().lower() == "protection_promised":
            # S14E-X94: the pledge says what it does, in the player's own draft too.
            _effect = clause_effect_words(
                "protection_promised", str(proposal_key),
                proposer=str(terms.get("proposer_nation") or ""), target=str(target_label))
            lines.append(clause_display_name(clause_type) + (f" - {_effect}" if _effect else ""))
            continue
        detail = _format_clause_detail(clause)
        clause_label = clause_display_name(clause_type)
        if detail:
            lines.append(f"{clause_label} ({detail})")
        else:
            lines.append(clause_label)

    for demand in terms.get("demands", []):
        demand_type = str(demand.get("type", "")).strip().lower()
        value = demand.get("value", 0)
        if demand_type == "gold_per_turn":
            lines.append(f"{target_label} pays {int(value)} gold/turn{stream_term_phrase(demand)}")
        elif demand_type in ("territory_cede", "territory"):
            regions = demand.get("regions", [])
            lines.append(f"{target_label} cedes {', '.join(regions) if regions else 'territory'}")
        elif demand_type in ("infantry_manpower", "manpower_infantry"):
            lines.append(f"{target_label} provides {int(value)} infantry manpower")
        elif demand_type in ("cavalry_manpower", "manpower_cavalry"):
            lines.append(f"{target_label} provides {int(value)} cavalry reserves")
        elif demand_type in ("artillery_manpower", "manpower_artillery"):
            lines.append(f"{target_label} provides {int(value)} artillery reserves")
        elif demand_type == "gold_lump":
            lines.append(f"{target_label} pays {int(value)} gold")
        elif demand_type == "ap_per_turn":
            lines.append(f"{target_label} loses {plural(int(value), 'action')} a turn{stream_term_phrase(demand)}")
        elif demand_type == "create_client":
            # NA-6c / IGR-D: without this arm the generic fallback below
            # renders a bare "Demand: Client state erected" — naming
            # neither the nation being founded nor the soil it stands on,
            # on the one surface where the player commits to the carve.
            client = str(demand.get("client_display_name")
                         or demand.get("tag") or "a client state")
            provinces = [str(p) for p in (demand.get("provinces") or []) if p]
            soil = f" out of {', '.join(provinces)}" if provinces else ""
            lines.append(f"{target_label} yields {client}{soil}")
        elif demand_type == "continental_system_join":
            # The Tilsit clause: the court keeps its soil and its crown and
            # closes its ports to British trade — no alliance.
            lines.append(f"{target_label} joins the Continental System "
                         f"(its ports close to British trade; no alliance)")
        elif demand_type == "territory_compensate":
            # PC-R7 (ii): the compensation asked of the target.
            from backend.game_logic.compensation import compensation_words
            lines.append(compensation_words(demand))
        else:
            detail = _format_clause_detail(demand)
            detail_suffix = f" ({detail})" if detail else ""
            lines.append(f"Demand: {clause_display_name(demand_type)}{detail_suffix}")

    for sweetener in terms.get("sweeteners", []):
        sweetener_type = str(sweetener.get("type", "")).strip().lower()
        value = sweetener.get("value", 0)
        if sweetener_type == "gold_per_turn":
            lines.append(f"France offers {int(value)} gold/turn{stream_term_phrase(sweetener)}")
        elif sweetener_type == "gold_lump":
            lines.append(f"France offers {int(value)} gold (lump sum)")
        elif sweetener_type in ("territory_cede", "territory"):
            regions = sweetener.get("regions", [])
            lines.append(f"France cedes {', '.join(regions) if regions else 'territory'}")
        elif sweetener_type in ("infantry_manpower", "manpower_infantry"):
            lines.append(f"France provides {int(value)} infantry manpower")
        elif sweetener_type in ("cavalry_manpower", "manpower_cavalry"):
            lines.append(f"France provides {int(value)} cavalry reserves")
        elif sweetener_type in ("artillery_manpower", "manpower_artillery"):
            lines.append(f"France provides {int(value)} artillery reserves")
        elif sweetener_type == "ap_per_turn":
            lines.append(f"France concedes {plural(int(value), 'action')} a turn{stream_term_phrase(sweetener)}")
        elif sweetener_type == "territory_compensate":
            # PC-R7 (ii): the compensation France pays.
            from backend.game_logic.compensation import compensation_words
            lines.append(compensation_words(dict(sweetener, **{
                "from": sweetener.get("from") or terms.get("proposer_nation") or "France",
                "to": sweetener.get("to") or target_nation or terms.get("target_nation") or ""})))
        else:
            detail = _format_clause_detail(sweetener)
            detail_suffix = f" ({detail})" if detail else ""
            lines.append(f"Offer: {clause_display_name(sweetener_type)}{detail_suffix}")

    return lines


def _reader_proposal_summary(terms: dict, original, reader: dict) -> str:
    """S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): the summary read
    from the reader's chair - the header line, then the popup's own lines
    (`_proposal_term_lines`; for a counter, the diff of the `original` draft
    with what was struck and what was added marked, `_counter_offer_parts`)."""
    terms = terms if isinstance(terms, dict) else {}
    head = (f"{proposal_display_name(terms.get('type', 'unknown'))} between "
            f"{terms.get('proposer_nation', 'Unknown')} and {terms.get('target_nation', 'France')}")
    seat = {"viewer": str(reader.get("viewer") or ""), "proposer": str(reader.get("proposer") or ""),
            "target": str(reader.get("target") or ""), "name_of": reader.get("name_of")}
    if isinstance(original, dict):
        _base, changes, kept = _counter_offer_parts(original, terms, **seat)
        lines = changes + kept
    else:
        lines = _proposal_term_lines(terms, **seat)
    return "\n".join([head] + [f"  - {line}" for line in lines])


def format_proposal_summary(terms: dict, *, original=None, reader=None) -> str:
    """Create a human-readable multi-line summary of proposal terms.

    S14G-23 (Pre-Deploy S14h part 2, October 26, 2026): with a `reader` (the
    chair the player sits in - `{"viewer", "proposer", "target", "name_of"}`,
    the dict `mailbox_payloads` hands the popup's reader) the body is the
    POPUP'S lines, not this function's proposer-voiced ones: a counter-offer
    to a player-sent vassalage read "France offers 142 gold; France offers
    100 gold" in the turn line while the popup said "You pay Bavaria ...".
    `original` (the draft a counter answers) makes it the diff. Without a
    reader the lines read as they always did."""
    if isinstance(reader, dict) and reader.get("viewer"):
        return _reader_proposal_summary(terms, original, reader)
    parts = []
    proposal_type = terms.get("type", "unknown")
    proposer = terms.get("proposer_nation", "Unknown")
    target = terms.get("target_nation", "France")
    parts.append(f"{proposal_display_name(proposal_type)} between {proposer} and {target}")

    for sweetener in terms.get("sweeteners", []):
        sweetener_type = str(sweetener.get("type", "")).strip().lower()
        value = sweetener.get("value", 0)
        if sweetener_type == "gold_per_turn":
            parts.append(f"  - {proposer} offers {int(value)} gold per turn{stream_term_phrase(sweetener)}")
        elif sweetener_type == "gold_lump":
            parts.append(f"  - {proposer} offers {int(value)} gold")
        elif sweetener_type in ("territory_cede", "territory"):
            detail = _format_clause_detail(sweetener)
            suffix = detail if detail else "territory"
            parts.append(f"  - {proposer} cedes {suffix}")
        elif sweetener_type == "open_borders":
            parts.append(f"  - {proposer} grants open borders")
        elif sweetener_type == "protection":
            parts.append(f"  - {proposer} offers protection guarantee")
        elif sweetener_type == "territory_compensate":
            # PC-R7 (ii)
            from backend.game_logic.compensation import compensation_words
            parts.append("  - " + compensation_words(dict(sweetener, **{"from": proposer, "to": target})))
        else:
            detail = _format_clause_detail(sweetener)
            label = clause_display_name(sweetener_type).lower()
            if detail:
                parts.append(f"  - {proposer} offers {label} ({detail})")
            else:
                parts.append(f"  - {proposer} offers {label}")

    for demand in terms.get("demands", []):
        demand_type = str(demand.get("type", "")).strip().lower()
        value = demand.get("value", 0)
        if demand_type == "gold_per_turn":
            parts.append(f"  - {proposer} demands {int(value)} gold per turn{stream_term_phrase(demand)}")
        elif demand_type == "gold_lump":
            parts.append(f"  - {proposer} demands {int(value)} gold")
        elif demand_type in ("territory_cede", "territory"):
            detail = _format_clause_detail(demand)
            suffix = detail if detail else "territory"
            parts.append(f"  - {proposer} demands {suffix}")
        elif demand_type == "territory_compensate":
            # PC-R7 (ii): the compensation the proposer asks of the target
            from backend.game_logic.compensation import compensation_words
            parts.append("  - " + compensation_words(dict(demand, **{
                "from": demand.get("from_nation") or target, "to": demand.get("to_nation") or proposer})))
        else:
            detail = _format_clause_detail(demand)
            label = clause_display_name(demand_type).lower()
            if detail:
                parts.append(f"  - {proposer} demands {label} ({detail})")
            else:
                parts.append(f"  - {proposer} demands {label}")

    for clause in terms.get("clauses", []):
        clause_type = clause.get("type", "clause") if isinstance(clause, dict) else clause
        detail = _format_clause_detail(clause)
        label = clause_display_name(clause_type)
        # S14E-23: the dialogue text names what the clause does, as the popup does.
        effect = clause_effect_words(clause_type, str(proposal_type),
                                     proposer=("" if str(proposer) == "Unknown" else str(proposer)),
                                     target=str(target))
        suffix = f" - {effect}" if effect else ""
        if detail:
            parts.append(f"  - {label} ({detail}){suffix}")
        else:
            parts.append(f"  - {label}{suffix}")

    return "\n".join(parts)


def summarize_proposal(proposal: dict) -> str:
    """Generate a concise, backend-owned proposal summary for sabotage paths."""
    parts = [proposal_display_name(proposal.get("type", "peace"))]

    for demand in proposal.get("demands", []):
        demand_type = str(demand.get("type", "")).strip().lower()
        if demand_type in ("territory_cede", "territory"):
            regions = demand.get("regions", [])
            parts.append(f"cede {', '.join(regions)}" if regions else "territory")
        elif demand_type == "gold_per_turn":
            parts.append(f"{int(demand.get('value', 0))} gold/turn{stream_term_phrase(demand)}")
        elif demand_type == "ap_per_turn":
            parts.append(f"{plural(int(demand.get('value', 1)), 'action')} a turn{stream_term_phrase(demand)}")
        elif demand_type == "unit_trade":
            parts.append(f"{int(demand.get('value', 0))} units")
        elif demand_type == "territory_compensate":
            from backend.game_logic.compensation import compensation_words
            parts.append(compensation_words(demand))  # PC-R7 (ii)
        else:
            detail = _format_clause_detail(demand)
            label = clause_display_name(demand_type).lower()
            if detail:
                parts.append(f"{label} ({detail})")
            else:
                parts.append(label)

    for sweetener in proposal.get("sweeteners", []):
        sweetener_type = str(sweetener.get("type", "")).strip().lower()
        if sweetener_type == "gold_per_turn":
            parts.append(f"offer {int(sweetener.get('value', 0))} gold/turn")
        elif sweetener_type == "territory_compensate":
            from backend.game_logic.compensation import compensation_words
            parts.append("offer " + compensation_words(sweetener))  # PC-R7 (ii)
        else:
            detail = _format_clause_detail(sweetener)
            label = clause_display_name(sweetener_type).lower()
            if detail:
                parts.append(f"offer {label} ({detail})")
            else:
                parts.append(f"offer {label}")

    return ", ".join(parts) if parts else "unspecified terms"


def display(category: str, internal_name: str, fallback: str = None) -> str:
    """Universal translator.  Never returns raw internal name.

    If internal_name not found in the map, returns fallback or
    auto-formatted version (Title Case with underscores removed).
    """
    display_map = _CATEGORY_MAPS.get(category, {})
    result = display_map.get(internal_name)
    if result:
        return result
    if fallback:
        return fallback
    return internal_name.replace("_", " ").title()


# ============================================================================
# AU-1 — THE CAUSES OF AUTHORITY (docs/AUTHORITY_CURRENCY_SPEC.md §5.2)
# The closed table of what moves the lord's authority, in the creditor's
# voice — the text the ring keeps, the chip's tooltip and the morning's dent
# clause print ("down 10 since yesterday: the field at Elchingen under your
# own hand (−5), Ney's objection overruled, and the field lost (−5)"). A write
# site names a KEY; the census (`tests/test_standing_books.py`) forbids a
# production write with a key the table lacks. The fields: {battle},
# {marshal}, {region}, {letter}, {law}, {design}, {act}, {sovereign}.
# ============================================================================
AUTHORITY_CAUSES = {
    # the field (combat_executor step 12, the garrison seam, the auto-charge mirror)
    "field_won": "the field at {battle}, won against the odds",
    "capital_taken": "the capital at {battle}, taken",
    "own_hand_won": "the field at {battle} under your own hand",
    "field_lost": "the field at {battle}, lost with the numbers",
    "capital_lost": "the capital at {battle}, lost",
    "own_hand_lost": "the field at {battle} under your own hand",
    "garrison_stormed": "{region} stormed against its garrison",
    "capital_stormed": "the capital at {region}, stormed",
    "assault_repulsed": "the assault on {region}, repulsed",
    # the objection answers (the tracker's own pattern)
    "trust_pattern": "the marshals trusted too often",
    "balanced_hand": "a balanced hand with the marshals",
    "insisting_hand": "the Emperor's insistence",
    # the vindication (an answered objection's own battle)
    "insisted_won": "{marshal}'s objection overruled, and the field won",
    "insisted_lost": "{marshal}'s objection overruled, and the field lost",
    "compromise_won": "the compromise with {marshal}, and the field won",
    "compromise_lost": "the compromise with {marshal}, and the field lost",
    # defiance
    "marshal_right": "{marshal} defied you and was right",
    "marshal_wrong": "{marshal} defied you and was wrong",
    # the marshals' quarrels (jealousy)
    "mediation_ignored": "the Emperor's mediation ignored in public",
    "reconciliation_failed": "the reconciliation forced, and refused",
    "fontainebleau_promise": "the promise of Fontainebleau",
    # Talleyrand
    "sabotage_confronted": "Talleyrand confronted",
    "sabotage_overlooked": "Talleyrand's sabotage overlooked",
    "talleyrand_overruled": "Talleyrand overruled on the terms",
    # the marshals' arcs
    "redemption_dismissal": "{marshal} dismissed at the redemption's end",
    "spectacular_return": "{marshal}'s spectacular return",
    # the sovereign
    "sovereign_captured": "{sovereign} taken at {region}",
    # the designs and the Acts of the Empire
    "design_reward": "{design} fulfilled",
    # Row FUN, Session FUN-3: a goal of the ladder met (`goal_ladder._pay`)
    "goal_reward": "a goal met: {goal}",
    "act": "the Act: {act}",
    # the letters of state and the laws
    "letter_declined": "{letter} declined",
    "law": "the law enacted: {law}",
    # AU-2a the hits: the Claims of the Army, the word broken, Make Amends
    "claims": "{marshal}'s claim, fourteen turns unpaid",
    "breach": "the word broken to {court}",
    "amends": "amends made to {court}",
    # AU-2b the lumps: the Te Deum, the Bulletin, the Return, the honour, the ceremonies
    "te_deum": "the Te Deum for the peace with {court}",
    "bulletin": "the Bulletin of the field at {battle}",
    "bulletin_repaid": "the field's dents repaid by the Bulletin of {battle}",
    "return": "the Emperor's return to {capital}, the Council's account settled",
    "honour_repaid": "{marshal} honoured, and the field won",
    "ceremony": "{letter} celebrated",
    # AU-3a the buys: the Decree, the Word, the honour and the decree on the cards
    "edict_decreed": "{edict} decreed on the Emperor's word",
    "word_given": "your word given over {marshal}'s objection",
    "word_lost": "{marshal}'s field lost on your word",
    "honoured": "{marshal} honoured",
    "by_decree": "{marshal} and {other} reconciled by decree",
    # AU-3b (§5.3): the crowns and offices
    "endowed": "titles in place of rentes for the marshals",
    "titles_granted": "{act} paid in titles",
    # row MC (`precedence.py`): the titles of victory and the account
    "title_conferred": "{marshal} created {title}",
    "blame_taken": "the defeat at {battle} taken on the Emperor's own name",
    # the console
    "debug_set": "set by the debug console",
    # the setter's fallback — a direct assignment (the test files); never a production cause
    "unattributed": "unattributed",
}


class _CauseFields(dict):
    """A missing field reads as its own name in braces — never a KeyError on a
    live write."""

    def __missing__(self, name):
        return "{" + str(name) + "}"


def authority_cause(key: str, **fields) -> str:
    """The cause's text for the books: the table's entry for `key`, every
    {field} filled (a nation key among the fields is shown by its name); an
    unknown key reads as itself, so a write is never lost to its wording."""
    template = AUTHORITY_CAUSES.get(str(key or ""), "")
    if not template:
        return str(key or "unattributed")
    shown = {k: (display_nation(v) if isinstance(v, str) and v in NATION_DISPLAY else v)
             for k, v in fields.items()}
    return template.format_map(_CauseFields(shown))


# Row FUN, FUN-5 (December 12, 2026) — FUN4-60: where a battle is fought, in
# plain words, for every line that names the ground ("Kutuzov holds in the
# mountains: the ground adds 25% to his defence"). Before it each line wrote
# the key title-cased with "ground" after it — "The Mountains ground", "the
# River Crossing ground". Keys from `region.TERRAIN_DEFENSE_BONUS`; an unknown
# key reads as "on <key> ground", so a line is never lost to its wording.
TERRAIN_WHERE = {
    "plains": "on open ground",
    "forest": "in the woods",
    "hills": "in the hills",
    "mountains": "in the mountains",
    "urban": "in the streets of a town",
    "river_crossing": "across a river",
}


def terrain_where(terrain) -> str:
    """Where a battle is fought, in plain words: "in the mountains"."""
    key = str(terrain or "plains")
    return TERRAIN_WHERE.get(key, f"on {key.replace('_', ' ')} ground")
