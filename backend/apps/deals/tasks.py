# Expiration checks and other scheduled work (CLAUDE.md section 12).
#
# TODO(verify, CLAUDE.md section 18): no per-state timeout durations are
# defined anywhere yet, that is a product decision, not a code one. Once
# they're decided, add a sweep_expired_deals() task here that finds deals
# past their current state's timeout and calls services.expire_deal() for
# each, then register it in config/celery.py's beat_schedule.
