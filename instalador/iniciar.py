import sys

from piko.cli import principal

raise SystemExit(principal(sys.argv[1:]))
