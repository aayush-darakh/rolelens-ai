import argparse
import json
from collections import Counter
from itertools import permutations
from pathlib import Path
from random import Random

from app.schemas.job import SYNTHETIC_SOURCE
from scripts import DEFAULT_DATASET
from scripts.job_catalog import ROLES

SEED = 20261120
VARIANTS_PER_ROLE = 5

COMPANIES = (
    ("Avenquill Systems", "regional freight planning"),
    ("Bramblevane Labs", "document review for equipment leasing"),
    ("Cilverbay Signal Works", "energy usage reporting"),
    ("Driftmora Software", "site maintenance scheduling"),
    ("Elmquartz Analytics", "merchandising and replenishment"),
    ("Fennelroost Networks", "customer messaging and account workflows"),
    ("Glimmercairn Digital", "regional transit operations"),
    ("Hushmarsh Data Works", "supplier onboarding"),
    ("Ivoryfen Computing", "warehouse exception handling"),
    ("Junivale Systems", "specialty retail inventory"),
    ("Kestrelmoss Technologies", "facilities and asset maintenance"),
    ("Larkcinder Software", "invoice and procurement operations"),
    ("Mallowrift Labs", "metering and demand forecasting"),
    ("Nectarmere Products", "distributed fulfillment operations"),
    ("Orchardquill Works", "equipment servicing and dispatch"),
    ("Praxwillow Systems", "subscription billing"),
    ("Quivermint Digital", "municipal service requests"),
    ("Rillcoral Analytics", "property operations and tenant support"),
    ("Sundrift Fern Software", "parcel pickup and returns"),
    ("Thistlevault Technologies", "factory quality and reporting"),
)

LOCATIONS = (
    "Bengaluru, India",
    "Hyderabad, India",
    "Pune, India",
    "Mumbai, India",
    "Delhi NCR, India",
    "Chennai, India",
    "Singapore",
    "Berlin, Germany",
    "London, United Kingdom",
    "Toronto, Canada",
)

CAREER_STAGES = (
    ("Junior ", "full-time", "Pair with an experienced teammate and own a small improvement."),
    ("", "full-time", "Own delivery from initial requirements through rollout and handoff."),
    ("Senior ", "full-time", "Set technical direction for the work and mentor less experienced teammates."),
    ("", "contract", "Agree on a scoped deliverable and leave clear handoff notes."),
    ("", "internship", "Work on a scoped project with weekly mentor reviews."),
)


def generate_jobs() -> list[dict[str, object]]:
    rng = Random(SEED)
    count = sum(len(roles) for roles in ROLES.values()) * VARIANTS_PER_ROLE
    inactive = set(rng.sample(range(count), 20))
    incomplete = rng.sample(range(count), 24)
    missing_location = set(incomplete[:12])
    missing_work_mode = set(incomplete[12:19])
    missing_employment = set(incomplete[19:])

    jobs = []
    for category, roles in ROLES.items():
        for role_number, role in enumerate(roles, start=1):
            companies = rng.sample(COMPANIES, VARIANTS_PER_ROLE)
            duty_pairs = rng.sample(list(permutations(role.duties, 2)), VARIANTS_PER_ROLE)
            for variant, (company, domain) in enumerate(companies):
                prefix, employment_type, scope = CAREER_STAGES[variant]
                title = prefix + role.title
                if category == "software-internships":
                    title = role.title
                    employment_type = "internship"
                    scope = CAREER_STAGES[-1][2]
                elif employment_type == "internship":
                    title = f"{role.title} Intern"

                first_duty, second_duty = duty_pairs[variant]
                team = f"The team supports {domain}."
                sentences = (team, first_duty, second_duty, scope)
                if variant % 2:
                    sentences = (first_duty, team, second_duty, scope)

                number = len(jobs)
                location = rng.choice(LOCATIONS)
                work_mode = rng.choice(("remote", "hybrid", "onsite"))
                preferred_skills = rng.sample(role.preferred, 2 + variant % 2)
                jobs.append(
                    {
                        "source": SYNTHETIC_SOURCE,
                        "source_job_id": f"{category}-{role_number:02d}-{variant + 1:02d}",
                        "category": category,
                        "is_synthetic": True,
                        "title": title,
                        "company": company,
                        "description": " ".join(sentences),
                        "location": None if number in missing_location else location,
                        "work_mode": None if number in missing_work_mode else work_mode,
                        "employment_type": None if number in missing_employment else employment_type,
                        "required_skills": list(role.required),
                        "preferred_skills": preferred_skills,
                        "is_active": number not in inactive,
                    }
                )
    return jobs


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the deterministic synthetic job dataset.")
    parser.add_argument("--output", type=Path, default=DEFAULT_DATASET, help="JSON output path")
    args = parser.parse_args()

    jobs = generate_jobs()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(jobs, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(jobs)} synthetic jobs with seed {SEED} to {args.output}")
    for category, count in Counter(job["category"] for job in jobs).items():
        print(f"  {category}: {count}")


if __name__ == "__main__":
    main()
