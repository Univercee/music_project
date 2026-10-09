from app.content.service import CourseStructure, TopicStructure
from app.progress.policy import compute_unlocks

COURSE = CourseStructure(
    unlock="sequential",
    topics=(
        TopicStructure(id="t1", lessons=("a", "b")),
        TopicStructure(id="t2", lessons=("c",)),
    ),
)


def test_a_new_learner_sees_only_the_first_lesson() -> None:
    unlocks = compute_unlocks(COURSE, set(), set())
    assert unlocks.topics == {"t1"}
    assert unlocks.lessons == {"a"}
    assert unlocks.checks == set()


def test_passing_a_lesson_test_opens_the_next_lesson() -> None:
    unlocks = compute_unlocks(COURSE, {"a"}, set())
    assert unlocks.lessons == {"a", "b"}
    assert unlocks.checks == set()


def test_the_check_opens_when_all_lessons_are_done() -> None:
    unlocks = compute_unlocks(COURSE, {"a", "b"}, set())
    assert unlocks.checks == {"t1"}
    assert unlocks.topics == {"t1"}  # the next topic still waits for the check


def test_passing_the_check_opens_the_next_topic() -> None:
    unlocks = compute_unlocks(COURSE, {"a", "b"}, {"t1"})
    assert unlocks.topics == {"t1", "t2"}
    assert unlocks.lessons == {"a", "b", "c"}


def test_completed_work_stays_open_after_content_is_reordered() -> None:
    # "b" was completed before "a" was inserted in front of it.
    unlocks = compute_unlocks(COURSE, {"b"}, set())
    assert unlocks.lessons == {"a", "b"}
    assert unlocks.checks == set()


def test_free_courses_open_everything() -> None:
    free = CourseStructure(unlock="free", topics=COURSE.topics)
    unlocks = compute_unlocks(free, set(), set())
    assert unlocks.lessons == {"a", "b", "c"}
    assert unlocks.checks == {"t1", "t2"}
