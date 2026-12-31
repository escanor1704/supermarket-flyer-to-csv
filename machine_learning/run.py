# run.py - runs the machine_learning steps in order; a failed step stops the run
# Use (inside the machine_learning folder):
#   python run.py      -> all steps
#   python run.py 2    -> start at step 2 (uses data/catalogue/products.csv from step 1)
# Run data_analysis first: it puts its offers table into Backblaze, and step 1 downloads it from there.
import sys

from pipeline import catalogue, check_groups, features

STEPS = [
    (1, "catalogue", catalogue.main),
    (2, "features", features.main),
    (3, "check groups", check_groups.main),
    # the next steps are added here one by one
]

start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
for number, name, step in STEPS:
    if number < start:
        continue
    print(f"=== step {number} {name} ===")
    step()
print("\nall steps done")