"""Command line use:   python -m marketpilot.cli request.json     (or pipe JSON on stdin)"""
import json, sys

from marketpilot.api import dispatch
from marketpilot.contracts.common import make_error


def main(argv):
    try:
        raw = open(argv[1], encoding="utf-8").read() if len(argv) > 1 else sys.stdin.read()
        request = json.loads(raw)
    except (OSError, json.JSONDecodeError) as e:
        print(json.dumps(make_error({}, "BAD_REQUEST", f"cannot read the request: {e}"), ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(dispatch(request), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
