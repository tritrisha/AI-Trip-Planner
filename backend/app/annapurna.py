import re
from datetime import datetime
from zoneinfo import ZoneInfo

from .places import normalize

ROUTE_SOURCE = "https://www.taan.org.np/trekking-trails/annapurna-and-mustang/established/annapurna-base-camp-abc-trek"
REFERENCES = [
    {"label": "Annapurna Conservation Area entry permit", "url": "https://epermit.ntnc.org.np/"},
    {"label": "Nepal Tourism Board guide and TIMS requirements", "url": "https://ntb.gov.np/plan-your-trip/before-you-come/tims-card"},
    {"label": "CDC guidance on altitude and acclimatization", "url": "https://www.cdc.gov/yellow-book/hcp/environmental-hazards-risks/high-altitude-travel-and-altitude-illness.html"},
]
ABC_PATTERN = r"(?:abc(?: trek| hike)?|ann[au]purna base ?camp|annapurna sanctuary)"


def abc_requested(query):
    text = normalize(query)
    if re.search(r"\b(?:avoid|skip|no|without) (?:the )?" + ABC_PATTERN + r"\b", text):
        return False
    return bool(re.search(r"\b" + ABC_PATTERN + r"\b", text))


def stage(label, morning, afternoon, evening, anchors):
    return {"label": label, "schedule": {"morning": morning, "afternoon": afternoon, "evening": evening},
            "anchors": anchors}


KATHMANDU_START = (
    stage("Arrive in Kathmandu", "Arrive in Kathmandu and settle in near your meeting point.",
          "Meet the guide and check ACAP, TIMS, winter gear and route access.",
          "Rest in Kathmandu and confirm your Pokhara transfer.", ("kathmandu",)),
    stage("Kathmandu → Pokhara", "Transfer from Kathmandu to Pokhara by your booked road or air service.",
          "Check in at Pokhara and review the roadhead, pickup and lodging plan with your guide.",
          "Stay in Pokhara and prepare your day pack.", ("pokhara",)),
)
POKHARA_START = (
    stage("Prepare in Pokhara", "Arrive in Pokhara and meet your licensed trekking guide.",
          "Confirm ACAP and TIMS requirements, weather, gear and the roadhead transfer.",
          "Stay in Pokhara and confirm the first trail lodging.", ("pokhara",)),
)
TREK_STAGES = (
    stage("Pokhara → Nayapul / Ghandruk", "Drive toward Nayapul or the guide-confirmed Ghandruk roadhead.",
          "Walk the confirmed approach to Ghandruk and check in.",
          "Stay in Ghandruk and review the route to Chhomrong.", ("ghandruk",)),
    stage("Ghandruk → Chhomrong", "Leave Ghandruk with your guide for the Chhomrong stage.",
          "Reach Chhomrong at the group's pace and confirm the next trail conditions.",
          "Stay in Chhomrong.", ("chhomrong",)),
    stage("Chhomrong → Bamboo", "Cross the Chhomrong area and continue via Sinuwa toward Bamboo.",
          "Reach Bamboo and check the upper valley trail with your guide.",
          "Stay in Bamboo.", ("bamboo",)),
    stage("Bamboo → Himalaya", "Follow the Modi Khola valley from Bamboo via Dovan.",
          "Stop in Himalaya and review the group's adjustment to altitude.",
          "Stay in Himalaya and keep the evening light.", ("himalaya",)),
    stage("Himalaya → Deurali", "Continue from Himalaya toward Deurali if your guide confirms the trail is open.",
          "Stop in Deurali to keep this ascent stage short.",
          "Stay in Deurali and reassess altitude symptoms before going higher.", ("deurali",)),
    stage("Deurali → Machhapuchhre Base Camp", "Trek from Deurali toward Machhapuchhre Base Camp with your guide.",
          "Stop at Machhapuchhre Base Camp and reassess weather and altitude.",
          "Stay at Machhapuchhre Base Camp if conditions and the group's health allow.", ("machhapuchhre|mbc",)),
    stage("Annapurna Base Camp → descend to MBC", "Visit Annapurna Base Camp (4,130 m) only if the group and trail conditions allow.",
          "Descend to Machhapuchhre Base Camp (MBC) with your guide.",
          "Stay at MBC or descend lower if advised by your guide.", ("annapurna base camp|abc", "machhapuchhre|mbc")),
    stage("Descend toward Bamboo", "Descend from MBC via Deurali and Himalaya.",
          "Continue toward Bamboo if time and conditions allow; stop earlier at Dovan if needed.",
          "Stay at the guide-confirmed lower lodge.", ("bamboo", "descend|descent")),
    stage("Bamboo → Jhinu Danda", "Follow the return route through Sinuwa and Chhomrong.",
          "Descend to Jhinu Danda and confirm the road pickup.",
          "Stay in Jhinu Danda.", ("jhinu",)),
    stage("Jhinu Danda → Pokhara", "Walk to your guide-confirmed road pickup from Jhinu Danda.",
          "Take the arranged transfer back to Pokhara.",
          "Stay in Pokhara and recover.", ("pokhara",)),
)
KATHMANDU_END = (
    stage("Pokhara → Kathmandu", "Transfer from Pokhara to Kathmandu if transport is operating.",
          "Check in and keep time free for any arrival delay.",
          "Stay in Kathmandu before onward travel.", ("kathmandu",)),
    stage("Kathmandu buffer / departure", "Use the Kathmandu buffer for delays or recovery.",
          "Depart from Kathmandu only if your trek and transfers finished on schedule.",
          "Keep the rest of the day flexible.", ("kathmandu",)),
)
POKHARA_END = (
    stage("Pokhara buffer / departure", "Keep the final day in Pokhara free for weather and trail delays.",
          "Leave Pokhara only if the trek and road transfers finished on schedule.",
          "Keep the evening flexible.", ("pokhara",)),
)


def annapurna_plan(schedule, name, start_date=None):
    from_kathmandu = normalize(name) == "kathmandu"
    supported_base = from_kathmandu or normalize(name) == "pokhara"
    if from_kathmandu:
        stages = KATHMANDU_START + TREK_STAGES + KATHMANDU_END
    elif supported_base:
        stages = POKHARA_START + TREK_STAGES + POKHARA_END
    else:
        stages = KATHMANDU_START + TREK_STAGES + KATHMANDU_END
    minimum_days = len(stages)
    details = {
        "name": "Annapurna Base Camp (ABC) Trek",
        "base": name,
        "trailhead": "Nayapul / Ghandruk approach from Pokhara. The guide confirms the roadhead.",
        "approach": ("Transfer from Kathmandu to Pokhara first. " if from_kathmandu else
                     "Reach Pokhara before the trek. " if not supported_base else "") +
                    "Arrange a road transfer from Pokhara toward Nayapul or the Ghandruk roadhead.",
        "route": "Ghandruk → Chhomrong → Bamboo → Himalaya → Deurali → Machhapuchhre Base Camp → Annapurna Base Camp.",
        "return_plan": "Descend through the valley via Bamboo and Chhomrong to Jhinu Danda, then transfer back to Pokhara." +
                       (" Continue to Kathmandu with a buffer before departure." if from_kathmandu else ""),
        "preparation": "Confirm ACAP entry, guide and TIMS requirements, lodging and winter trail conditions. "
                       "Agree an acclimatization and turnaround plan with your guide. Do not ascend with symptoms of altitude illness.",
        "source": ROUTE_SOURCE, "references": REFERENCES, "minimum_days": minimum_days,
    }
    if start_date and start_date < datetime.now(ZoneInfo("Asia/Kolkata")).date():
        details["date_notice"] = "Your saved start date has already passed. Review the route here and choose future dates before booking."
    if not supported_base:
        details.update(status="needs_base_transfer", message="Start the ABC route from Pokhara, or use Kathmandu as your arrival city and allow time for the transfer.")
        schedule[0] = {"morning": "Arrange travel to Pokhara before starting the Annapurna Base Camp trek.",
                       "afternoon": "Confirm trail access and a licensed guide before committing to trek dates.",
                       "evening": "Keep travel flexible until the trek window is confirmed."}
    elif len(schedule) < minimum_days:
        details.update(status="needs_more_time", message=f"This route uses {minimum_days} trip days from {name}, including transfers and a buffer. Extend the dates to include the full route.")
        schedule[0] = {"morning": "Ask a licensed guide to confirm the time needed for the Annapurna Base Camp trek.",
                       "afternoon": "Review the start, return travel and acclimatization days before choosing new dates.",
                       "evening": "Keep accommodation and transport flexible until you confirm the route."}
    else:
        remaining = len(schedule) - minimum_days
        buffer = tuple(stage(
            "Extra weather / recovery buffer",
            f"Keep extra buffer day {index + 1} free for weather, recovery or transfer delays.",
            f"Reconfirm return logistics on buffer day {index + 1}.",
            "Dinner and rest",
            ("buffer",),
        ) for index in range(remaining))
        stages = stages[:-1] + buffer + stages[-1:]
        schedule[:] = [dict(item["schedule"]) for item in stages]
        details.update(status="multi_day_route", stages=[
            {"day": index, "label": item["label"], "anchors": item["anchors"]}
            for index, item in enumerate(stages, 1)
        ])
    return details
