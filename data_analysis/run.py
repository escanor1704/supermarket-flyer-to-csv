# run.py - runs the data_analysis steps in order; a failed step stops the run
# Use (inside the data_analysis folder):
#   python run.py      -> all steps
#   python run.py 2    -> start at step 2 (no download, uses the files already in data/raw)
import sys

from pipeline import clean, get, profile_data

STEPS = [
    (1, "get", get.main),
    (2, "profile", profile_data.main),
    (3, "clean", clean.main),
    # the next steps are added here one by one
]

start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
for number, name, step in STEPS:
    if number < start:
        continue
    print(f"=== step {number} {name} ===")
    step()
print("\nall steps done")