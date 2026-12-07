import re
from dataclasses import asdict, dataclass

from .annapurna import abc_requested, annapurna_plan
from .places import normalize


@dataclass(frozen=True)
class Trek:
    name: str
    base: str
    trailhead: str
    approach: str
    route: str
    return_plan: str
    preparation: str
    hike_morning: str
    hike_afternoon: str
    minimum_days: int = 1


TREKS = {
    "dharamshala": Trek(
        "Triund Trek", "Dharamshala / McLeod Ganj", "Gallu near Dharamkot",
        "From Dharamshala, take a local taxi to Dharamkot or Gallu, depending on road access. Confirm the drop-off and a pickup time before setting out.",
        "Start at Gallu and follow the established trail toward Triund ridge. Ask locally about the trail, weather and a realistic turnaround time before leaving.",
        "Descend the same way to Gallu and take the arranged ride back to McLeod Ganj or Dharamshala.",
        "Confirm the route is open and ask about local registration, permits or camping rules. Carry water, food, layers and a downloaded map.",
        "Travel to Gallu and start the Triund Trek via Dharamkot.",
        "Descend to Gallu before dark and take your arranged ride back to Dharamshala.",
    ),
    "manali": Trek(
        "Jogini Falls hike", "Manali", "Vashisht village",
        "Take a local taxi or walk from Manali to Vashisht. Confirm where the village footpath starts.",
        "Walk the established Vashisht–Jogini Falls route with a local guide if you are unfamiliar with it. Stay on the path near the waterfall.",
        "Retrace the trail to Vashisht and return to Manali. Allow extra time if the trail is slippery or crowded.",
        "Check trail access and weather locally. Bring suitable shoes, water and layers.",
        "Get to Vashisht and hike toward Jogini Falls.",
        "Walk back to Vashisht and take a local ride to Manali.",
    ),
    "bir": Trek(
        "Rajgundha Valley trek", "Bir Billing", "Billing side access",
        "Arrange road transport from Bir toward Billing. Ask a local operator to confirm the exact drop-off and pickup. The final road section can be rough or require walking.",
        "Use the locally confirmed Billing-side route to Rajgundha. Ask a guide to fit the route to your experience and road conditions.",
        "Agree on your return before leaving Bir. Depending on the route and road access, retrace the route to Billing or use an arranged vehicle via Barot.",
        "Set aside a separate day for the trek. Confirm road access, trail conditions, guiding costs, and whether you need an overnight stay.",
        "Transfer from Bir toward Billing and follow the locally confirmed Rajgundha Valley route.",
        "Meet your arranged pickup or follow the agreed return route before daylight runs out.",
        2,
    ),
    "rishikesh": Trek(
        "Neer Garh Waterfall trek", "Rishikesh", "Neer Garh waterfall access",
        "Arrange local transport from Rishikesh toward the Neer Garh waterfall entrance. Confirm the turn-off, any entry fee and pickup point.",
        "Follow the marked waterfall footpath from the access point. Keep away from fast water and slippery rocks.",
        "Walk back to the entrance and return to Rishikesh by local transport.",
        "Check for rain-related closures, trail conditions and opening times locally.",
        "Travel to the Neer Garh entrance and walk the waterfall trail.",
        "Return along the same path and take your ride back to Rishikesh.",
    ),
    "munnar": Trek(
        "Chokramudi Peak trek", "Munnar", "Chokramudi access near Munnar",
        "Book a local trekking operator from Munnar and confirm the current Chokramudi trailhead and transfer. Do not assume a map pin is the authorized entry point.",
        "Use the route confirmed by the operator for Chokramudi. The climb has steep sections. Ask about route length, turnaround time and current access.",
        "Descend by your agreed route and meet the arranged vehicle for the return to Munnar.",
        "Confirm the current access and guide arrangements before travel. Ask for a quote covering transfers, guiding and entry fees.",
        "Transfer from Munnar to the operator-confirmed trailhead for the Chokramudi Peak trek.",
        "Descend by the agreed route and take the prearranged ride back to Munnar.",
    ),
    "pokhara": Trek(
        "Australian Camp hike", "Pokhara", "Kande area",
        "Arrange a road transfer from Pokhara to the Kande area. Confirm the exact trailhead and pickup with a local operator.",
        "Hike toward Australian Camp on the route confirmed by your guide or operator. Choose a day outing with a realistic turnaround time.",
        "Return to the agreed roadside pickup and take the arranged ride to Pokhara.",
        "Check local weather, guide and permit requirements for the route, and ask for a separate transfer and guide quote.",
        "Transfer from Pokhara toward Kande and hike to Australian Camp.",
        "Walk back to the agreed pickup point and return to Pokhara.",
    ),
}

SOURCES = {
    "dharamshala": "https://himachaltourism.gov.in/destination/dharamshala/",
    "manali": "https://himachaltourism.gov.in/destination/manali/",
    "bir": "https://hpkangra.nic.in/tourist-place/rajgundha-valley/",
    "rishikesh": "https://www.uttarakhandtourism.gov.in/destination/rishikesh",
    "munnar": "https://www.keralatourism.org/destination/chokramudi-munnar/789/",
    "pokhara": "https://trade.ntb.gov.np/ntb-pokhara-updates-march-and-april-2021/",
}


def wants_trek(text):
    words = r"(?:trek(?:s|king)?|hik(?:e|es|ing)|trail walk)"
    if re.search(r"\b(?:no|avoid|skip|without|don t want any)\s+(?:any\s+)?" + words + r"\b", normalize(text)):
        return False
    return abc_requested(text) or bool(re.search(r"\b" + words + r"\b", normalize(text)))


def trek_for(destination_id, name):
    if destination_id in TREKS:
        return destination_id
    if normalize(name) in {"mcleod ganj", "mcleodganj", "dharamkot"}:
        return "dharamshala"
    return None


def named_trek(query):
    if abc_requested(query):
        return "pokhara"
    return next((key for key, profile in TREKS.items()
                      if re.search(r"\b" + re.escape(normalize(profile.name).split(" trek")[0].split(" hike")[0]) + r"\b",
                                   normalize(query))), None)


def apply_trek(schedule, destination_id, name, query, start_date=None):
    if abc_requested(query):
        return annapurna_plan(schedule, name, start_date)
    selected = trek_for(destination_id, name)
    mentioned = named_trek(query)
    if selected and (not mentioned or selected == mentioned):
        profile = TREKS[selected]
        details = asdict(profile)
        details["source"] = SOURCES[selected]
        if len(schedule) < profile.minimum_days:
            details["status"] = "needs_more_time"
            details["message"] = f"Allow at least {profile.minimum_days} trip days to include this route from {name}."
            schedule[0].update(morning="Confirm a shorter local walk or extend the trip.",
                               afternoon="Check road access, trail conditions and return transport.")
            return details
        index = 1 if len(schedule) > 1 else 0
        if index:
            schedule[0].update(
                morning=f"Arrive in {name} and check in near your trek base.",
                afternoon=f"Confirm {profile.trailhead}, local access, gear and transport.",
            )
        schedule[index].update(morning=profile.hike_morning, afternoon=profile.hike_afternoon)
        details["status"] = "route"
        if re.search(r"\b(?:[2-9]|1[0-4]|multi) day (?:trek|hike)\b", normalize(query)):
            details["message"] = "This is a locally sourced route suggestion. Confirm a multi-day package and logistics with a local trek operator."
        return details
    schedule[0].update(morning=f"Ask a local guide in {name} for an open route that fits your group.",
                       afternoon="Confirm trailhead transfers, turnaround time and the return pickup before booking.")
    return {
        "status": "route_unverified",
        "base": name,
        "message": "The requested trek needs local verification for this destination.",
        "approach": "Ask the local tourism office or a guide for the official trail name, start point and conditions.",
        "route": "Request the expected walking time, difficulty and any guide or permit requirements.",
        "return_plan": "Confirm the turnaround time and a return ride from the trailhead before heading out.",
    }
