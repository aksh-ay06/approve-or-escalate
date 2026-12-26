"""Medicare national coverage criteria, one entry per thing a reviewer must see in the record.

Sources: NCD 20.4 (effective 2023-07-31), NCD 160.7 (1995-08-07), NCD 230.18 (2002-01-01).
"""

from __future__ import annotations

from dataclasses import dataclass

NCD_URL = "https://www.cms.gov/medicare-coverage-database/view/ncd.aspx?ncdid={}&ncdver={}"


@dataclass(frozen=True)
class Criterion:
    id: str
    title: str
    rule: str
    exclusion: bool = False


@dataclass(frozen=True)
class Service:
    name: str
    ncd: str
    url: str
    criteria: tuple[Criterion, ...]
    not_checked: tuple[str, ...]


SERVICES = {
    "icd": Service("Implantable defibrillator", "NCD 20.4", NCD_URL.format(110, 5), (
        Criterion("icd_cause", "Non-ischemic cardiomyopathy", "The patient has severe non-ischemic dilated cardiomyopathy, with no history of "
                  "sustained ventricular tachycardia or cardiac arrest. Any other reason for the device goes to a clinician."),
        Criterion("icd_class", "Heart failure class II or III", "The patient's current heart failure is NYHA class II or III."),
        Criterion("icd_lvef", "Ejection fraction of 35% or less", "The most recent LVEF is 35% or less, measured by echocardiogram, nuclear "
                  "imaging, cardiac MRI or catheter angiography."),
        Criterion("icd_therapy", "Three months of medical therapy", "The patient has been on optimal medical therapy for heart failure for at "
                  "least 3 months."),
        Criterion("icd_sdm", "Shared decision visit", "A physician, PA, NP or clinical nurse specialist held a shared decision making visit "
                  "using an evidence-based decision tool on ICDs."),
        Criterion("icd_recent", "No recent heart attack or procedure", "No heart attack in the past 40 days, no bypass, angioplasty or stent in "
                  "the past 3 months, and no findings that make the patient a candidate for revascularization.", True),
        Criterion("icd_other", "Stable, with no excluding condition", "The patient is clinically stable, with no irreversible brain damage, no "
                  "non-cardiac disease likely to cause death within a year, and no atrial fibrillation or similar rhythm with a poorly "
                  "controlled rate.", True),
    ), ("Whether the hospital and implanting physician are eligible",)),
    "scs": Service("Permanent spinal cord stimulator", "NCD 160.7", NCD_URL.format(240, 1), (
        Criterion("scs_pain", "Chronic intractable pain", "The patient has chronic intractable pain, and the implant is a late or last resort."),
        Criterion("scs_tried", "Other treatments tried", "Other treatments (medication, surgery, physical or psychological therapy) were tried and "
                  "did not work, or were judged unsuitable for this patient."),
        Criterion("scs_team", "Team evaluation, including psychological", "A multidisciplinary team screened and evaluated the patient before "
                  "implantation, with both a physical and a psychological evaluation, and did not advise against going ahead."),
        Criterion("scs_trial", "Pain relief with a temporary electrode", "A trial with a temporarily implanted electrode was completed and relieved "
                  "the pain."),
    ), ("Whether the facility has the required staff and equipment",)),
    "sns": Service("Permanent sacral nerve stimulator", "NCD 230.18", NCD_URL.format(249, 1), (
        Criterion("sns_reason", "Covered bladder condition", "The patient has urge incontinence, urgency-frequency syndrome or urinary retention."),
        Criterion("sns_tried", "Conventional therapy did not work", "Documented behavioral, drug or surgical therapy was tried and failed."),
        Criterion("sns_surgery", "Suitable for surgery", "The patient is an appropriate candidate for surgery with anesthesia."),
        Criterion("sns_trial", "At least 50% better in the trial", "Test stimulation improved symptoms by 50% or more, measured with voiding diaries "
                  "the patient kept."),
        Criterion("sns_excluded", "No excluded cause", "The symptoms are not from stress incontinence, urinary obstruction, or a neurologic disease "
                  "such as diabetes with peripheral nerve involvement.", True),
    ), ("Whether the device is used within its FDA labeling",)),
}
