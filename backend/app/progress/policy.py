"""Unlock rules. The only place that decides what a learner may open.

Pure function of the course shape and of what has been passed, so it is trivial
to test and to change.
"""

from __future__ import annotations

from collections.abc import Set
from dataclasses import dataclass

from app.content.service import CourseStructure


@dataclass(frozen=True, slots=True)
class Unlocks:
    topics: frozenset[str]
    lessons: frozenset[str]
    checks: frozenset[str]


def compute_unlocks(
    course: CourseStructure, completed_lessons: Set[str], passed_topics: Set[str]
) -> Unlocks:
    """Sequential courses open step by step:

    - the first topic is open; the next one opens once the previous check is passed;
    - in an open topic the first lesson is open; the next opens once the previous
      lesson's test is passed;
    - a topic's check opens once all its lessons are completed.

    Anything already completed stays open, even if content was reordered since.
    """
    if course.unlock == "free":
        return Unlocks(
            topics=frozenset(topic.id for topic in course.topics),
            lessons=frozenset(lesson for topic in course.topics for lesson in topic.lessons),
            checks=frozenset(topic.id for topic in course.topics),
        )

    topics: set[str] = set()
    lessons: set[str] = set()
    checks: set[str] = set()
    previous_topic_passed = True
    for topic in course.topics:
        topic_open = previous_topic_passed or topic.id in passed_topics
        if topic_open:
            topics.add(topic.id)
        previous_lesson_done = True
        for lesson in topic.lessons:
            if (topic_open and previous_lesson_done) or lesson in completed_lessons:
                lessons.add(lesson)
            previous_lesson_done = lesson in completed_lessons
        all_done = all(lesson in completed_lessons for lesson in topic.lessons)
        if (topic_open and all_done) or topic.id in passed_topics:
            checks.add(topic.id)
        previous_topic_passed = topic.id in passed_topics
    return Unlocks(frozenset(topics), frozenset(lessons), frozenset(checks))
