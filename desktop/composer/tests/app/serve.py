"""The real Composer service with a made-up reader, for a run of the app by hand (see front.mjs).

    HIVE_COMPOSER=<empty folder> BETTERLEAKS=<program> python desktop/composer/tests/app/serve.py

Only the reading of a robot is made up. Routes, store, run states and checks are those of the service.
"""

import sys
from pathlib import Path

from hive_composer.service import main

main.READER = [sys.executable, str(Path(__file__).with_name("reader.py"))]
sys.exit(main.main())
