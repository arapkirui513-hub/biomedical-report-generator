import random
import sqlite3
from datetime import date, timedelta

DB_PATH = "report.db"
RECORD_COUNT = 200

EQUIPMENT_TYPES = [
    ("patient_monitor", 0.22),
    ("infusion_pump", 0.18),
    ("ventilator", 0.15),
    ("dialysis_machine", 0.10),
    ("imaging_equipment", 0.10),
    ("defibrillator", 0.08),
    ("anesthesia_machine", 0.07),
    ("sterilizer", 0.07),
    ("other", 0.03),
]

ISSUE_TYPES = [
    ("malfunction", 0.25),
    ("calibration", 0.18),
    ("alarm_fault", 0.15),
    ("physical_damage", 0.12),
    ("connectivity", 0.10),
    ("power_supply", 0.09),
    ("consumable_supply", 0.06),
    ("unknown", 0.05),
]

ISSUE_TO_TEAM = {
    "malfunction": "biomedical engineering",
    "calibration": "biomedical engineering",
    "alarm_fault": "biomedical engineering",
    "physical_damage": "facilities",
    "power_supply": "facilities",
    "connectivity": "ICT support",
    "consumable_supply": "nursing / supply chain",
    "unknown": "vendor escalation",
}

BASE_URGENCY_WEIGHTS = {
    "low": 0.35,
    "normal": 0.40,
    "high": 0.18,
    "critical": 0.07,
}

HIGH_STAKES_EQUIPMENT = {
    "ventilator",
    "dialysis_machine",
    "defibrillator",
}

ANCHORS = {
    "ventilator": "alarm_fault",
    "patient_monitor": "connectivity",
    "dialysis_machine": "power_supply",
}


def weighted_choice(items):
    values = [item[0] for item in items]
    weights = [item[1] for item in items]
    return random.choices(values, weights=weights, k=1)[0]


def choose_issue(equipment_type):
    anchor_issue = ANCHORS.get(equipment_type)

    if anchor_issue and random.random() < 0.45:
        return anchor_issue

    return weighted_choice(ISSUE_TYPES)


def choose_urgency(equipment_type):
    weights = BASE_URGENCY_WEIGHTS.copy()

    if equipment_type in HIGH_STAKES_EQUIPMENT:
        weights["low"] -= 0.10
        weights["normal"] -= 0.05
        weights["high"] += 0.10
        weights["critical"] += 0.05

    return random.choices(
        list(weights.keys()),
        weights=list(weights.values()),
        k=1,
    )[0]


def choose_confidence(equipment_type, issue_type):
    if equipment_type == "other" or issue_type == "unknown":
        return round(random.uniform(0.40, 0.70), 3)

    return round(random.uniform(0.80, 0.99), 3)


def random_date():
    days_ago = random.randint(0, 29)
    return (date.today() - timedelta(days=days_ago)).isoformat()


def build_record():
    equipment_type = weighted_choice(EQUIPMENT_TYPES)
    issue_type = choose_issue(equipment_type)
    urgency = choose_urgency(equipment_type)
    assigned_team = ISSUE_TO_TEAM[issue_type]
    confidence = choose_confidence(equipment_type, issue_type)
    created_at = random_date()

    return (
        equipment_type,
        issue_type,
        urgency,
        assigned_team,
        confidence,
        created_at,
    )


def seed():
    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS maintenance_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            equipment_type TEXT NOT NULL,
            issue_type TEXT NOT NULL,
            urgency TEXT NOT NULL,
            assigned_team TEXT NOT NULL,
            confidence REAL NOT NULL,
            created_at DATE NOT NULL
        )
        """
    )

    # Clear existing rows so rerunning the seed always produces
    # exactly RECORD_COUNT rows.
    conn.execute("DELETE FROM maintenance_reports")

    records = [build_record() for _ in range(RECORD_COUNT)]

    conn.executemany(
        """
        INSERT INTO maintenance_reports (
            equipment_type,
            issue_type,
            urgency,
            assigned_team,
            confidence,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        records,
    )

    conn.commit()

    count = conn.execute(
        "SELECT COUNT(*) FROM maintenance_reports"
    ).fetchone()[0]

    conn.close()

    print(
        f"Seeded {count} synthetic maintenance_reports rows into {DB_PATH}"
    )


if __name__ == "__main__":
    seed()