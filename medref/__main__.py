"""Allow `python -m medref`."""
from medref.main import main

if __name__ == "__main__":
    raise SystemExit(main())
