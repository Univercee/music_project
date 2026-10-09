"""Attempts: one sitting of a practice step, a lesson test or a topic check.

An attempt stores a snapshot of its exercises, solutions included. Grading always
uses that snapshot, so a content release or a newer generator on another replica
cannot change the questions under a learner's feet.
"""
