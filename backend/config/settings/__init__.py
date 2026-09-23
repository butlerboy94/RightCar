# Settings are split by environment: base.py holds everything shared,
# dev.py / test.py / prod.py each import from base and override what
# differs. Nothing should be imported from this package directly, always
# import a specific environment module (see CLAUDE.md section 4).
