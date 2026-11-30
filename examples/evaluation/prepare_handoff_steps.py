"""Select previously unseen long task groups from the pinned local checkout."""
import argparse
from pathlib import Path
from prepare_backtrace import HERE, PRIOR, prepare

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--port", type=int, default=11543)
    args = parser.parse_args()
    prepare(args.checkout, args.destination, args.port, seed="handoff-step-v2",
            prior=[*PRIOR, HERE / "backtrace-split.json"], methods=("backtrace", "handoff_steps"))
