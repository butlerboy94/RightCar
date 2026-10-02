# The ops queue's model: a proxy of Deal, so it adds no table, only a
# second admin page over the same rows (apps/ops/admin.py) and the
# permissions that gate each ops action. Giving a staff member the "Ops"
# group (migrations/0002_ops_group.py) grants exactly these plus read
# access to what an investigation needs (CLAUDE.md section 8: ops staff
# see only what they need).
from apps.deals.models import Deal


class OpsDeal(Deal):
    class Meta:
        proxy = True
        verbose_name = "deal (ops queue)"
        verbose_name_plural = "deals (ops queue)"
        # Django adds view, add, change, and delete permissions on its
        # own. Ops never edits a deal, so only these mean anything here.
        permissions = [
            ("add_ops_note", "Can add an ops note to a deal"),
            ("open_dispute", "Can open a dispute on a deal"),
            ("refund_buyer", "Can ask escrow to refund the buyer"),
            ("cancel_deal", "Can cancel a deal that isn't funded yet"),
            ("expire_deal", "Can mark a deal that isn't funded yet as expired"),
        ]
