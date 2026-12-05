"""CBSE 2026-27 reference dates, compiled on 5 December 2026.

Sources: CBSE date sheet released 06-11-2026 (the official PDF is a scan, so the
subject dates below were taken from Careers360 and cbsestudymaterials.com, which
agree with each other) and news reports for the other dates.

To update: edit this file and restart the server. Student data is not affected.
"""

DATESHEET_URL = ("https://www.cbse.gov.in/cbsenew/documents/"
                 "Datesheet_ClassX%20_XII_2027_Main_06112026.pdf")

# status: "announced" (published by/reported from CBSE) or "expected" (estimate)
OFFICIAL_DATES = [
    # (classes, category, title, start, end, status, note)
    ((10, 12), "Practical", "Practicals: winter-bound schools", "2026-11-09", "2026-12-19",
     "announced", "Your school sets the exact day for each subject."),
    ((10, 12), "Practical", "Practicals: regular-session schools", "2027-01-01", "2027-02-13",
     "announced", "Your school sets the exact day for each subject."),
    ((10, 12), "Admit card", "Admit card release", "2027-02-01", "2027-02-15",
     "expected", "Estimate based on early February last year. Collect it from your school."),
    ((10, 12), "Board exam", "Board theory exams begin", "2027-02-16", None,
     "announced", ""),
    ((10,), "Board exam", "Class 10 main-subject papers end", "2027-03-09", None,
     "announced", "Check the date sheet for your optional subjects."),
    ((12,), "Board exam", "Class 12 board exams end", "2027-04-09", None,
     "announced", ""),
    ((10,), "Result", "Class 10 result", "2027-04-01", "2027-04-30",
     "expected", "Estimate. CBSE has not announced a result date."),
    ((12,), "Result", "Class 12 result", "2027-05-01", "2027-05-31",
     "expected", "Estimate. CBSE has not announced a result date."),
    ((10,), "Board exam", "Class 10 second board exam", "2027-05-01", "2027-06-30",
     "expected", "Estimated window. Exact dates are not confirmed here."),
]

DATESHEET = {
    10: [
        ("Mathematics (Standard / Basic)", "2027-02-17"),
        ("Home Science", "2027-02-19"),
        ("Science", "2027-02-22"),
        ("Computer Applications / IT / AI", "2027-02-24"),
        ("English", "2027-02-26"),
        ("Sanskrit", "2027-03-01"),
        ("Hindi (Course A / B)", "2027-03-03"),
        ("French", "2027-03-06"),
        ("Social Science", "2027-03-08"),
    ],
    12: [
        ("Physics", "2027-02-16"),
        ("Physical Education", "2027-02-18"),
        ("Accountancy", "2027-02-23"),
        ("Geography", "2027-02-25"),
        ("Chemistry", "2027-02-27"),
        ("Psychology", "2027-03-02"),
        ("English (Core / Elective)", "2027-03-05"),
        ("Mathematics / Applied Mathematics", "2027-03-09"),
        ("Hindi (Core / Elective)", "2027-03-13"),
        ("Economics", "2027-03-16"),
        ("Political Science", "2027-03-19"),
        ("Biology", "2027-03-25"),
        ("History", "2027-03-27"),
        ("Sociology", "2027-03-30"),
        ("Computer Science / IP / IT", "2027-03-31"),
        ("Business Studies", "2027-04-01"),
    ],
}
