"""Moderation: handing users and content over for a decision, and deciding.

Any admin can open a case about a user, a course or a standalone lesson. Deciding
it (blocking, or dismissing the case) takes a permission that root grants per
admin, one for cases about users and one for cases about content. Nobody edits
or deletes what was handed over: the only outcomes are "blocked" and "left alone",
and a block can be lifted.
"""
