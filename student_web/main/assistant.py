import re

from django.db.models import Count, Q

from .models import Course, Student


STUDENT_WORDS = r'\b(?:students?|learners?|pupils?)\b'
COURSE_WORDS = r'\b(?:courses?|classes?)\b'
MAX_RESULTS = 50


def answer_question(question):
    normalized = re.sub(r'\s+', ' ', question.casefold()).strip()
    normalized = re.sub(r'\bleaners?\b', 'learners', normalized)
    if not normalized:
        return 'Please type a question about learners or courses.'

    asks_students = re.search(STUDENT_WORDS, normalized) is not None
    asks_courses = re.search(COURSE_WORDS, normalized) is not None
    asks_count = re.search(
        r'\b(?:how many|count|number of|total|statistics|stats)\b',
        normalized,
    ) is not None
    status = None
    if re.search(r'\binactive\b', normalized):
        status = Student.Status.INACTIVE
    elif re.search(r'\bactive\b', normalized):
        status = Student.Status.ACTIVE

    course_student_match = re.search(
        r'\b(?:students?|learners?|pupils?)\b.*?\b(?:in|for|taking|enrolled in)\s+(.+)$',
        normalized,
    )
    if asks_students and course_student_match:
        course_name = course_student_match.group(1).strip(" \t\r\n?.!\"'")
        course_name = re.sub(r'\s+(?:course|class)$', '', course_name).strip()
        return _answer_course_students(course_name, status, normalized)

    if asks_students and status:
        students = Student.objects.filter(status=status)
        if asks_count:
            return _count_answer(students.count(), status)
        return _student_list_answer(students, status, normalized)

    if asks_students and asks_count:
        return _count_answer(Student.objects.count())

    if asks_courses:
        courses = Course.objects.annotate(
            learner_count=Count('students'),
        ).order_by('name')
        if asks_count:
            total = courses.count()
            return _plural_count_answer(total, 'course')
        return _course_list_answer(courses)

    search_match = re.search(
        r'\b(?:find|search(?:\s+for)?|look up|show|tell me about|details for|email (?:of|for))\s+(.+)$',
        normalized,
    )
    if asks_students and search_match:
        search_term = search_match.group(1)
        search_term = re.sub(
            r'^(?:(?:the\s+)?(?:student|learner|pupil)\s+|'
            r'(?:email|details|profile|information)\s+(?:of|for)\s+)+',
            '',
            search_term,
        )
        search_term = re.sub(r'[?.!]+$', '', search_term).strip()
        search_term = re.sub(r'\s+(?:please|thanks)$', '', search_term).strip()
        if not search_term:
            return 'Tell me the learner’s name or email to look them up.'
        return _student_search_answer(search_term, normalized)

    if asks_students:
        if asks_count:
            return _count_answer(Student.objects.count())
        return _student_list_answer(Student.objects.all(), None, normalized)

    if asks_courses:
        return _course_list_answer(
            Course.objects.annotate(learner_count=Count('students')).order_by('name'),
        )

    return (
        'I can give verified answers from your student and course records. Try '
        '“show active learners”, “how many students are inactive?”, “list courses”, '
        '“how many students are in Mathematics?”, or “find student Jane Doe”. '
        'I do not have general-knowledge answers connected, so I will not guess.'
    )


def _plural_count_answer(count, label):
    noun = label if count == 1 else '{}s'.format(label)
    verb = 'is' if count == 1 else 'are'
    return 'There {} {} {} in the system.'.format(verb, count, noun)


def _count_answer(count, status=None):
    if status == Student.Status.ACTIVE:
        noun = 'active learner' if count == 1 else 'active learners'
        verb = 'is' if count == 1 else 'are'
    elif status == Student.Status.INACTIVE:
        noun = 'inactive learner' if count == 1 else 'inactive learners'
        verb = 'is' if count == 1 else 'are'
    else:
        noun = 'learner' if count == 1 else 'learners'
        verb = 'is' if count == 1 else 'are'
    return 'There {} {} {} in the database.'.format(verb, count, noun)


def _student_list_answer(queryset, status, question):
    total = queryset.count()
    if not total:
        label = 'active learners' if status == Student.Status.ACTIVE else 'inactive learners'
        if status is None:
            label = 'learners'
        return 'There are no {} in the database.'.format(label)

    students = queryset.order_by('last_name', 'first_name')[:MAX_RESULTS]
    include_email = 'email' in question or 'contact' in question
    label = (
        'Active learners' if status == Student.Status.ACTIVE
        else 'Inactive learners' if status == Student.Status.INACTIVE
        else 'Learners'
    )
    lines = ['{} ({}):'.format(label, total)]
    for student in students:
        line = student.full_name
        if include_email:
            line += ' — {}'.format(student.email)
        lines.append('- {}'.format(line))
    if total > MAX_RESULTS:
        lines.append('Showing the first {} results.'.format(MAX_RESULTS))
    return '\n'.join(lines)


def _answer_course_students(course_name, status, question):
    courses = Course.objects.filter(
        Q(name__icontains=course_name) | Q(code__iexact=course_name),
    ).order_by('name')
    matches = list(courses[:2])
    if not matches:
        return 'I could not find a course matching “{}”.'.format(course_name)
    if len(matches) > 1:
        names = ', '.join(course.name for course in matches)
        return 'I found more than one matching course: {}. Please be more specific.'.format(names)

    course = matches[0]
    students = course.students.all()
    if status:
        students = students.filter(status=status)
    count = students.count()
    status_label = (
        'active ' if status == Student.Status.ACTIVE
        else 'inactive ' if status == Student.Status.INACTIVE
        else ''
    )
    noun = 'learner' if count == 1 else 'learners'
    verb = 'is' if count == 1 else 'are'
    lines = [
        'There {} {} {}{} enrolled in {}.'.format(
            verb,
            count,
            status_label,
            noun,
            course.name,
        ),
    ]
    if count and re.search(r'\b(?:list|show|who|find)\b', question):
        include_email = 'email' in question or 'contact' in question
        for student in students.order_by('last_name', 'first_name')[:MAX_RESULTS]:
            line = student.full_name
            if include_email:
                line += ' — {}'.format(student.email)
            lines.append('- {}'.format(line))
        if count > MAX_RESULTS:
            lines.append('Showing the first {} results.'.format(MAX_RESULTS))
    return '\n'.join(lines)


def _course_list_answer(courses):
    total = courses.count()
    if not total:
        return 'There are no courses in the database yet.'
    lines = ['Courses ({}):'.format(total)]
    for course in courses[:MAX_RESULTS]:
        noun = 'learner' if course.learner_count == 1 else 'learners'
        lines.append('- {} — {} {} enrolled'.format(course.name, course.learner_count, noun))
    if total > MAX_RESULTS:
        lines.append('Showing the first {} results.'.format(MAX_RESULTS))
    return '\n'.join(lines)


def _student_search_answer(search_term, question):
    students = Student.objects.filter(
        Q(first_name__icontains=search_term)
        | Q(last_name__icontains=search_term)
        | Q(email__icontains=search_term),
    ).order_by('last_name', 'first_name')
    total = students.count()
    if not total:
        return 'I could not find a learner matching “{}”.'.format(search_term)

    include_email = 'email' in question or 'contact' in question
    lines = ['I found {} matching learner{}:'.format(total, '' if total == 1 else 's')]
    for student in students[:10]:
        line = '{} — {}'.format(student.full_name, student.get_status_display())
        if include_email:
            line += ' — {}'.format(student.email)
        lines.append('- {}'.format(line))
    if total > 10:
        lines.append('Showing the first 10 results.')
    return '\n'.join(lines)
