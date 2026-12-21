from django.utils import timezone
import datetime
import math

from django.db import models
from django.urls import reverse
from django.conf import settings
from django.db.models import Q, Sum
from django.core.cache import cache

import holidays

ONE_DAY = datetime.timedelta(days=1)
HOLIDAYS_ES_VC = holidays.CountryHoliday('ES', prov='VC')


def weekdays_between(start_date, end_date):
    # Generate the range of dates
    day_generator = (start_date + datetime.timedelta(days=x) for x in range((end_date - start_date).days + 1))
    # Count the weekdays
    return sum(1 for day in day_generator if day.weekday() < 5)


class Task(models.Model):
    NO = 0
    DAILY = 1
    DAILYBD = 2
    EVERY_OTHER_DAY = 3
    WEEKLY = 7
    BIWEEKLY = 15
    MONTHLY = 30
    BIMONTHLY = 60
    QUATERLY = 90
    SEMIANNUALLY = 180
    YEARLY = 360
    END_OF_MONTH = 31

    REPEAT = (
        (NO, 'No'),
        (DAILY, 'Daily'),
        (DAILYBD, 'Daily (BD)'),
        (EVERY_OTHER_DAY, 'Every Other Day'),
        (WEEKLY, 'Weekly'),
        (BIWEEKLY, 'Biweekly'),
        (MONTHLY, 'Monthly'),
        (BIMONTHLY, 'Bimonthly'),
        (QUATERLY, 'Quaterly'),
        (SEMIANNUALLY, 'Semiannually'),
        (YEARLY, 'Yearly'),
    )

    REPEAT_TO_DAYS = {
        DAILY: 1,
        DAILYBD: 1,
        EVERY_OTHER_DAY: 2,
        WEEKLY: 7,
        BIWEEKLY: 14,
        MONTHLY: 30,
        BIMONTHLY: 60,
        QUATERLY: 90,
        SEMIANNUALLY: 180,
        YEARLY: 360,
    }

    DUE_DATE = 0
    COMPLETION_DATE = 1

    REPEAT_FROM = (
        (DUE_DATE, 'Due Date'),
        (COMPLETION_DATE, 'Completion Date'),
    )

    BLOCKER = 3
    CRITICAL = 2
    MAJOR = 1
    NORMAL = 0
    MINOR = -1

    PRIORITY = (
        (BLOCKER, 'Blocker'),
        (CRITICAL, 'Critical'),
        (MAJOR, 'Major'),
        (NORMAL, 'Normal'),
        (MINOR, 'Minor'),
    )

    NEXT_ACTION = 0
    SOMEDAY_MAYBE = 1
    SUPPORT_MATERIAL = 2
    NOT_THIS_WEEK = 3

    TASK_LIST = (
        (NEXT_ACTION, 'Next Action'),
        (SOMEDAY_MAYBE, 'Someday / Maybe'),
        (SUPPORT_MATERIAL, 'Support Material'),
        (NOT_THIS_WEEK, 'Not This Week'),
    )

    PENDING = 0
    DONE = 1
    BLOCKED = 2

    STATUS = (
        (PENDING, 'Pending'),
        (DONE, 'Done'),
        (BLOCKED, 'Blocked')
    )

    DEFAULT_PROJECT_ORDER = 1

    name = models.CharField(max_length=500)
    start_date = models.DateField(blank=True, null=True)
    start_time = models.TimeField(blank=True, null=True)
    due_date = models.DateField(blank=True, null=True)
    due_time = models.TimeField(blank=True, null=True)
    planned_end_date = models.DateField(blank=True, null=True)
    dep_due_date = models.DateField(blank=True, null=True)
    dep_due_time = models.TimeField(blank=True, null=True)
    flexible_due_date = models.BooleanField(default=False)
    repeat = models.IntegerField(choices=REPEAT, default=NO)
    repeat_from = models.IntegerField(choices=REPEAT_FROM, default=DUE_DATE)
    length = models.DecimalField(max_digits=5, decimal_places=1, blank=True, null=True)
    priority = models.IntegerField(choices=PRIORITY, default=NORMAL)
    tasklist = models.IntegerField(choices=TASK_LIST, default=NEXT_ACTION)
    status = models.IntegerField(choices=STATUS, default=PENDING)
    note = models.TextField(blank=True)
    deliverable_name = models.CharField(
        max_length=500,
        blank=True,
        help_text='Name/description of the deliverable produced by this task, if any. '
                   'Leave blank if this task has no deliverable.',
    )
    creation_datetime = models.DateTimeField(auto_now_add=True)
    modification_datetime = models.DateTimeField(auto_now=True)
    ready_datetime = models.DateTimeField(blank=True, null=True)
    done_datetime = models.DateTimeField(blank=True, null=True)
    project = models.ForeignKey(
        'Project', on_delete=models.CASCADE, blank=True, null=True)
    project_order = models.IntegerField(default=DEFAULT_PROJECT_ORDER)
    goal_position = models.IntegerField(
        default=0,
        help_text="Manual rank of this task within its goal's own task list "
                   "(1..N, reassigned wholesale whenever the goal is "
                   "reordered). Meaningless for tasks without a goal.",
    )
    day_position = models.IntegerField(
        default=0,
        help_text="Tiebreaker used only among a user's tasks that share the "
                   "same due_date and priority in the main task-list "
                   "ordering (e.g. the 'move to end of day' action). "
                   "Unrelated to goal_position.",
    )
    contexts = models.ManyToManyField(
        'Context', related_name="tasks", blank=True)
    folder = models.ForeignKey(
        'Folder', related_name="tasks", on_delete=models.CASCADE, blank=True, null=True)
    goal = models.ForeignKey(
        'Goal', related_name="tasks", on_delete=models.CASCADE, blank=True, null=True)
    blocked_by = models.ForeignKey('Task', on_delete=models.SET_NULL, blank=True, null=True)
    assignee = models.ForeignKey('Assignee', on_delete=models.CASCADE, blank=True, null=True)
    milestone = models.BooleanField(default=False)
    tracked_time_seconds = models.PositiveIntegerField(
        default=0,
        help_text='Cumulative time logged from the task timer (stop).',
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE)


    def next_in_goal(self):
        if self.goal:
            pending_tasks = self.goal.pending_tasks()
            position = [i for i, task in enumerate(pending_tasks) if task == self][0]
            if len(pending_tasks) > (position+1):
                return pending_tasks[position+1]
            else:
                return None
        else:
            return None


    def next_in_project(self):
        if self.project:
            pending_tasks = list(self.project.pending_tasks())
            if not pending_tasks or self not in pending_tasks:
                return None
            position = list(pending_tasks).index(self)
            if len(pending_tasks) > (position+1):
                return pending_tasks[position+1]
            else:
                return None
        else:
            return None

    def move_to_end_of_day(self):
        """
        Move this task to the end of the list of tasks that currently tie
        with it (same user, status, due_date and priority), without
        touching any other attribute.

        `due_date`/`priority` are resolved before `day_position` in the
        task-list ordering (see Task.get_task_plan), so tasks sharing those
        two values are the ones actually competing on `day_position`. We
        bump this task's `day_position` just past the highest value in
        that group so it sorts last among them, while still correctly
        staying above/below tasks with a different priority on the same
        day.

        Note: this intentionally uses `day_position`, not `goal_position`.
        `goal_position` is a separate, goal-scoped manual rank (reassigned
        wholesale whenever a Goal is reordered); reusing it here would
        collide with that feature for tasks that belong to a goal, since a
        task can need both an independent "position within its goal" and
        an independent "tiebreak for this day" at the same time.
        """
        tied_tasks = Task.objects.filter(
            user=self.user,
            status=self.status,
            due_date=self.due_date,
            priority=self.priority,
        ).exclude(pk=self.pk)

        max_position = tied_tasks.aggregate(
            models.Max('day_position')
        )['day_position__max'] or 0

        self.day_position = max_position + 1
        self.save(update_fields=['day_position'])

    @classmethod
    def next_slack_day(cls, user, after_date=None):
        """
        Find the next working day where the sum of task hours is less than 8.

        Args:
            user: The user whose tasks to check
            after_date: If provided, search starts the day after this date
                        instead of tomorrow.

        Returns:
            datetime.date: The next slack day
        """
        holiday_ranges = HolidayPeriod.get_holiday_ranges()
        if after_date:
            current_date = after_date + ONE_DAY
        else:
            current_date = datetime.date.today() + ONE_DAY

        # Start searching
        while True:
            if cls.is_working_day(current_date, holiday_ranges):
                total_hours = cls.objects.filter(
                    user=user,
                    status=cls.PENDING,
                    due_date=current_date
                ).aggregate(
                    total=Sum('length')
                )['total'] or 0

                # If total hours is less than 8, this is a slack day
                if total_hours < 8:
                    return current_date

            # Move to next day
            current_date = current_date + ONE_DAY

    @classmethod
    def get_ordered_tasklist(cls, tasklist_slug, status, start_date, user):
        """
        Return the tasks of one of the special tasklists ('nextactions',
        'somedaymaybe' or 'notthisweek') in the exact order shown on its
        list page. For any other slug, return the user's tasks newest
        first, like get_task_plan() does.

        The 'nextactions' list shows the next actions that have
        already started plus the ones blocked by another task, which
        _apply_nextactions_ordering_rules() places right after the
        task that blocks them. Next actions whose start date is still
        in the future are not shown, unless start_date == 'ignore'
        (used by the daily plan selection, which plans future days).

        Side-effect free: unlike get_task_plan(), it does not refresh
        planned_end_date, so it is safe to call from read-only views
        such as the goal detail page.
        """
        from django.db.models import Q, F, Case, When, IntegerField, DateTimeField

        if status:
            search_key = 'status'
            search_value = getattr(cls, status.upper())
            search_filter = Q(**{search_key: search_value})
        else:
            search_filter = Q(status=cls.PENDING) | Q(status=cls.BLOCKED)

        is_nextactions = tasklist_slug == 'nextactions'

        if start_date and start_date == 'ignore':
            query = Q()
        else:
            # Only tasks that have already started are shown. The daily
            # plan selection passes 'ignore' above because it plans
            # future days, so future-start next actions are candidates
            # there.
            q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
            q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
            q3 = Q(start_date__lt=datetime.date.today())
            q4 = Q(start_date__isnull=True)
            query = q1 | q2 | q3 | q4

        if (tasklist_slug is None) or (tasklist_slug not in ['nextactions', 'somedaymaybe', 'notthisweek']):
            return cls.objects.filter(user=user).filter(search_filter).order_by('-modification_datetime')
        else:
            if tasklist_slug == 'nextactions':
                tasklist = cls.NEXT_ACTION
            elif tasklist_slug == 'notthisweek':
                tasklist = cls.NOT_THIS_WEEK
            else:
                tasklist = cls.SOMEDAY_MAYBE

            # Blocked tasks are shown in the next actions list too,
            # right after the task that blocks them.
            if is_nextactions:
                status_filter = Q(status__in=[cls.PENDING, cls.BLOCKED])
            else:
                status_filter = Q(status=cls.PENDING)

            tasks_wo_project = cls.objects.filter(
                            user=user,
                            tasklist=tasklist,
                            project__isnull=True).filter(status_filter).filter(query).annotate(
                                overdue=Case(
                                        When(due_date__lte=datetime.datetime.now(), then=1),
                                        default=2,
                                        output_field=IntegerField()
                                    ),
                                first_field=
                                    Case(
                                        When(due_date__lte=datetime.datetime.now(), then=None),
                                        default=F('due_date'),
                                        output_field=DateTimeField()
                                    ),
                                second_field=
                                    Case(
                                        When(due_date__lte=datetime.datetime.now(), then=F('priority')),
                                        default=None,
                                        output_field=IntegerField()
                                    )
                                )

            last_task_from_each_project = cls.objects.filter(
                user=user,
                project__isnull=False,
                project__status=Project.OPEN,
            ).filter(status_filter).order_by('project_id', 'project_order').distinct('project_id')

            q5 = Q(tasklist=tasklist)
            query = query & q5

            last_task_from_each_project = cls.objects.filter(pk__in=last_task_from_each_project).filter(query).annotate(
                                overdue=Case(
                                        When(due_date__lte=datetime.datetime.now(), then=1),
                                        default=2,
                                        output_field=IntegerField()
                                    ),
                                first_field=
                                    Case(
                                        When(due_date__lte=datetime.datetime.now(), then=None),
                                        default=F('due_date'),
                                        output_field=DateTimeField()
                                    ),
                                second_field=
                                    Case(
                                        When(due_date__lte=datetime.datetime.now(), then=F('priority')),
                                        default=None,
                                        output_field=IntegerField()
                                    )
                                )

            tasks = tasks_wo_project.union(last_task_from_each_project).order_by(
                'overdue', 'first_field', '-second_field', 'due_date', '-priority', 'day_position', 'ready_datetime'
            )

            task_list = list(tasks)

            if is_nextactions:
                task_list = cls._apply_nextactions_ordering_rules(task_list)

            sorted_ids = [obj.id for obj in task_list]

            # Create a Case expression for custom ordering
            preserved_order = Case(
                *[When(id=pk, then=pos) for pos, pk in enumerate(sorted_ids)],
                output_field=IntegerField()
            )

            # Create a QuerySet ordered by the custom Case expression
            tasks = cls.objects.filter(id__in=sorted_ids).order_by(preserved_order).select_related(
                'timer_session', 'blocked_by',
            )

            return tasks

    @classmethod
    def has_started(cls, task):
        """
        True when the task's start date/time has already arrived, so it
        can be worked on right now. Tasks without a start date have
        always started.
        """
        if task.start_date is None:
            return True
        today = datetime.date.today()
        if task.start_date < today:
            return True
        if task.start_date > today:
            return False
        if task.start_time is None:
            return True
        return task.start_time <= datetime.datetime.now().time()

    @classmethod
    def nextactions_schedule_key(cls, task):
        """
        The date a task is scheduled around in the next actions list:
        its start date if it has not started yet, otherwise its due date
        or planned end date, whichever comes first. None when a started
        task has neither (such tasks are not date-constrained).
        """
        if not cls.has_started(task):
            return task.start_date
        dates = [
            d for d in (task.due_date, task.planned_end_date)
            if d is not None
        ]
        return min(dates) if dates else None

    @classmethod
    def _last_scheduled_on_or_before(cls, tasks, limit):
        """
        Index of the last task of `tasks` scheduled on or before `limit`
        (see nextactions_schedule_key), or None when there is none.
        """
        last = None
        for i, task in enumerate(tasks):
            key = cls.nextactions_schedule_key(task)
            if key is not None and key <= limit:
                last = i
        return last

    @classmethod
    def _apply_nextactions_ordering_rules(cls, task_list):
        """
        Reorder a next actions list (in the order the database gave it)
        so that:

        1. A task whose start date is still in the future appears after
           every task that is due (due_date) or planned
           (planned_end_date) on or before that start date.
        2. A task blocked by another task of the list appears after its
           blocker (whole chains included, for multi-level blocking).

        Tasks that already respect both rules keep the relative order
        the database gave them. Blocked tasks whose blocker is not part
        of the list keep their database position too.
        """
        in_list = {t.pk for t in task_list}
        children = {}
        anchors = []
        for task in task_list:
            if task.blocked_by_id in in_list:
                children.setdefault(task.blocked_by_id, []).append(task)
            else:
                anchors.append(task)

        # Rule 1: move the tasks that have not started yet to their
        # position in the schedule, earliest start date first.
        not_started = [t for t in anchors if not cls.has_started(t)]
        if not_started:
            not_started.sort(
                key=lambda t: (t.start_date, t.start_time or datetime.time.min)
            )
            placed = [t for t in anchors if cls.has_started(t)]
            for task in not_started:
                boundary = cls._last_scheduled_on_or_before(
                    placed, task.start_date
                )
                placed.insert(boundary + 1 if boundary is not None else 0, task)
            anchors = placed

        # Rule 2: place every task blocked by another task of the list
        # after its blocker, but never earlier than the position rule 1
        # gives it (so a future-start blocked task still respects its
        # start date when possible).
        ordered = anchors
        unplaced = [t for t in task_list if t.blocked_by_id in in_list]
        while unplaced:
            progress = False
            remaining = []
            for task in unplaced:
                positions = {t.pk: i for i, t in enumerate(ordered)}
                blocker_pos = positions.get(task.blocked_by_id)
                if blocker_pos is None:
                    # The blocker itself still has to be placed (chain).
                    remaining.append(task)
                    continue
                if cls.has_started(task):
                    insert_at = blocker_pos + 1
                else:
                    boundary = cls._last_scheduled_on_or_before(
                        ordered, task.start_date
                    )
                    insert_at = (
                        blocker_pos + 1
                        if boundary is None
                        else max(blocker_pos, boundary) + 1
                    )
                ordered.insert(insert_at, task)
                progress = True
            if not progress:
                break
            unplaced = remaining

        # Anything left over (blocked_by cycles, which should never
        # happen) keeps its database order at the end of the list.
        placed_pks = {t.pk for t in ordered}
        for task in task_list:
            if task.pk not in placed_pks:
                ordered.append(task)

        return ordered

    @classmethod
    def get_task_plan(cls, tasklist_slug, available_time, status, start_date, user):
        """
        The tasks of a tasklist in the order shown on its list page.

        On top of get_ordered_tasklist(), it refreshes planned_end_date
        for the special tasklists and, when available_time is given,
        returns only the tasks that fit in that much time (scheduler).
        """
        tasks = cls.get_ordered_tasklist(tasklist_slug, status, start_date, user)

        if (tasklist_slug is None) or (tasklist_slug not in ['nextactions', 'somedaymaybe', 'notthisweek']):
            return tasks

        Task.update_planned_end_date(tasks)

        # Scheduler
        if not available_time:
            return tasks

        selected_task_ids = []

        total_required_time = 0
        for task in tasks:
            task_length = task.length or 1
            if total_required_time + task_length <= available_time:
                selected_task_ids.append(task.id)
                total_required_time += task_length

        selected_tasks = cls.objects.filter(id__in=selected_task_ids).select_related(
            'timer_session'
        )
        return selected_tasks

    @classmethod
    def update_planned_end_date(cls, tasks):
        import pytz
        import datetime

        madrid_tz = pytz.timezone('Europe/Madrid')
        now = timezone.localtime(timezone.now(), madrid_tz)
        today_six_pm = now.replace(hour=18, minute=0, second=0, microsecond=0)

        # If it's already past 18:00, the result will be negative
        delta = today_six_pm - now
        if delta < datetime.timedelta(0):
            delta = datetime.timedelta(0)

        first_group = True

        holiday_ranges = HolidayPeriod.get_holiday_ranges()

        # Each group is planned on its own date. The date is tracked per
        # group while grouping (not recomputed afterwards), because a
        # not-yet-started task fast-forwards *its* group to the task's
        # start date without moving the date of the earlier groups.
        groups = []  # (group_date, [tasks]) pairs
        current_group = []
        current_group_date = datetime.date.today()
        if not cls.is_working_day(current_group_date, holiday_ranges):
            current_group_date = cls.next_business_day(current_group_date, holiday_ranges)
        group_sum = 0

        for task in tasks:
            # A task cannot be worked on before its start date:
            # fast-forward the plan to that day (next working day when
            # the start date falls on a weekend or holiday).
            if task.start_date and task.start_date > current_group_date:
                if current_group:
                    groups.append((current_group_date, current_group))
                    current_group = []
                    group_sum = 0
                first_group = False
                current_group_date = task.start_date
                if not cls.is_working_day(current_group_date, holiday_ranges):
                    current_group_date = cls.next_business_day(current_group_date, holiday_ranges)

            if first_group and current_group_date == datetime.date.today():
                working_time_available_time = delta.total_seconds() / 3600
            else:
                working_time_available_time = 8

            task_length = task.length or 1
            if float(group_sum) + float(task_length) > working_time_available_time:
                groups.append((current_group_date, current_group))
                current_group = [task]
                group_sum = float(task_length)
                current_group_date = cls.next_business_day(current_group_date, holiday_ranges)
                first_group = False
            else:
                current_group.append(task)
                group_sum += float(task_length)

        if current_group:
            groups.append((current_group_date, current_group))

        tasks_to_update = []
        for group_date, group in groups:
            for task in group:
                if task.planned_end_date != group_date:
                    task.planned_end_date = group_date
                    tasks_to_update.append(task)

        if tasks_to_update:
            cls.objects.bulk_update(tasks_to_update, ['planned_end_date'])


    @classmethod
    def is_working_day(cls, date, holiday_ranges=[]):
        if not holiday_ranges:
            holiday_ranges = HolidayPeriod.get_holiday_ranges()
        if date.weekday() in holidays.WEEKEND or date in HOLIDAYS_ES_VC or any(date >= start_date and date <= end_date for start_date, end_date in holiday_ranges):
            return False
        return True

    @classmethod
    def next_business_day(cls, reference_date=None, holiday_ranges=[]):
        if not holiday_ranges:
            holiday_ranges = HolidayPeriod.get_holiday_ranges()
        if not reference_date:
            reference_date = datetime.date.today()
        next_day = reference_date + ONE_DAY
        while next_day.weekday() in holidays.WEEKEND or next_day in HOLIDAYS_ES_VC or any(next_day >= start_date and next_day <= end_date for start_date, end_date in holiday_ranges):
            next_day = next_day + ONE_DAY
        return next_day

    @classmethod
    def add_business_days(cls, reference_date, num_days, holiday_ranges=[]):
        """Add a specified number of business days to a date."""
        if not holiday_ranges:
            holiday_ranges = HolidayPeriod.get_holiday_ranges()
        current_date = reference_date
        days_added = 0
        while days_added < num_days:
            current_date = current_date + ONE_DAY
            if cls.is_working_day(current_date, holiday_ranges):
                days_added += 1
        return current_date

    @classmethod
    def reschedule_flexible_tasks(cls, user):
        """
        Ensure no pending flexible-due-date task has a due_date on or before
        any late non-flexible task.  A task is "late" when its
        planned_end_date > due_date.

        Moves flexible tasks one at a time (earliest due_date first),
        recalculating planned dates after each move so that the freed
        capacity may resolve the lateness of remaining non-flexible tasks.
        Stops as soon as no late non-flexible tasks remain.
        """
        holiday_ranges = HolidayPeriod.get_holiday_ranges()

        late_non_flexible_q = Q(
            flexible_due_date=False,
            planned_end_date__isnull=False,
            planned_end_date__gt=models.F('due_date'),
        )

        cls.get_task_plan('nextactions', None, None, None, user)

        for _ in range(50):
            max_late_date = cls.objects.filter(
                late_non_flexible_q,
                user=user,
                status=cls.PENDING,
                due_date__isnull=False,
            ).aggregate(max_date=models.Max('due_date'))['max_date']

            if max_late_date is None:
                break

            flex_task = cls.objects.filter(
                user=user,
                status=cls.PENDING,
                flexible_due_date=True,
                due_date__isnull=False,
                due_date__lte=max_late_date,
            ).order_by('due_date').first()

            if flex_task is None:
                break

            candidate = max_late_date
            for _ in range(365):
                candidate = cls.next_business_day(candidate, holiday_ranges)
                has_conflict = cls.objects.filter(
                    late_non_flexible_q,
                    user=user,
                    status=cls.PENDING,
                    due_date=candidate,
                ).exists()
                if has_conflict:
                    continue
                total_hours = cls.objects.filter(
                    user=user,
                    status=cls.PENDING,
                    due_date=candidate,
                ).aggregate(total=Sum('length'))['total'] or 0
                if total_hours < 8:
                    break

            if flex_task.due_date == candidate:
                break

            cls.objects.filter(pk=flex_task.pk).update(due_date=candidate)

            cls.get_task_plan('nextactions', None, None, None, user)

    @classmethod
    def pull_back_flexible_tasks(cls, user):
        """
        After capacity is freed (e.g. a task marked done), try to move
        pending flexible-due-date tasks to earlier dates without causing
        any non-flexible task to become late.

        Processes one task at a time (latest due_date first),
        recalculating planned dates after each move.
        Stops when no more tasks can be moved earlier.
        """
        holiday_ranges = HolidayPeriod.get_holiday_ranges()

        late_non_flexible_q = Q(
            flexible_due_date=False,
            planned_end_date__isnull=False,
            planned_end_date__gt=models.F('due_date'),
        )

        cls.get_task_plan('nextactions', None, None, None, user)

        tried_pks = set()

        for _ in range(50):
            if cls.objects.filter(
                late_non_flexible_q,
                user=user,
                status=cls.PENDING,
                due_date__isnull=False,
            ).exists():
                break

            flex_task = cls.objects.filter(
                user=user,
                status=cls.PENDING,
                flexible_due_date=True,
                due_date__isnull=False,
                due_date__gt=datetime.date.today(),
            ).exclude(pk__in=tried_pks).order_by('-due_date').first()

            if flex_task is None:
                break

            original_due_date = flex_task.due_date
            task_length = float(flex_task.length or 1)

            candidate = datetime.date.today() + ONE_DAY
            if not cls.is_working_day(candidate, holiday_ranges):
                candidate = cls.next_business_day(datetime.date.today(), holiday_ranges)

            best_candidate = None
            for _ in range(365):
                if candidate >= original_due_date:
                    break
                total_hours = cls.objects.filter(
                    user=user,
                    status=cls.PENDING,
                    due_date=candidate,
                ).exclude(pk=flex_task.pk).aggregate(
                    total=Sum('length')
                )['total'] or 0
                if float(total_hours) + task_length <= 8:
                    best_candidate = candidate
                    break
                candidate = cls.next_business_day(candidate, holiday_ranges)

            if best_candidate is None:
                tried_pks.add(flex_task.pk)
                continue

            cls.objects.filter(pk=flex_task.pk).update(due_date=best_candidate)
            cls.get_task_plan('nextactions', None, None, None, user)

            if cls.objects.filter(
                late_non_flexible_q,
                user=user,
                status=cls.PENDING,
                due_date__isnull=False,
            ).exists():
                cls.objects.filter(pk=flex_task.pk).update(due_date=original_due_date)
                cls.get_task_plan('nextactions', None, None, None, user)
                tried_pks.add(flex_task.pk)
                continue

    def __str__(self):
        return self.name

    def is_actionable(self):
        if (self.tasklist != Task.NEXT_ACTION) or (self.start_date > datetime.date.today()):
            return False
        else:
            return True

    def get_next_start_date(self):
        if self.start_date == None:
            return None

        # Set reference dates
        if self.repeat_from == Task.COMPLETION_DATE:
            start_date_reference = datetime.date.today()
        elif self.repeat_from == Task.DUE_DATE:
            start_date_reference = self.start_date

        # Calcule new dates
        if self.repeat == Task.DAILY:
            next_start_date = start_date_reference + datetime.timedelta(1)
        if self.repeat == Task.DAILYBD:
            next_start_date = Task.next_business_day(start_date_reference)
        elif self.repeat == Task.EVERY_OTHER_DAY:
            next_start_date = start_date_reference + datetime.timedelta(2)
            if not Task.is_working_day(next_start_date):
                next_start_date = Task.next_business_day(next_start_date)
        elif self.repeat == Task.WEEKLY:
            next_start_date = start_date_reference + datetime.timedelta(7)
        elif self.repeat == Task.MONTHLY:
            next_start_date = start_date_reference + datetime.timedelta(30)

        return next_start_date

    def get_next_due_date(self):
        if self.due_date == None:
            return None

        if self.repeat_from == Task.COMPLETION_DATE:
            due_date_reference = datetime.date.today()
        elif self.repeat_from == Task.DUE_DATE:
            due_date_reference = self.due_date

        # Calcule new dates
        if self.repeat == Task.DAILY:
            next_due_date = due_date_reference + datetime.timedelta(1)
        if self.repeat == Task.DAILYBD:
            next_due_date = Task.next_business_day(due_date_reference)
        elif self.repeat == Task.EVERY_OTHER_DAY:
            next_due_date = due_date_reference + datetime.timedelta(2)
            if not Task.is_working_day(next_due_date):
                next_due_date = Task.next_business_day(next_due_date)
        elif self.repeat == Task.WEEKLY:
            next_due_date = due_date_reference + datetime.timedelta(7)
        elif self.repeat == Task.MONTHLY:
            next_due_date = due_date_reference + datetime.timedelta(30)

        return next_due_date

    next_start_date = property(get_next_start_date)
    next_due_date = property(get_next_due_date)

    def get_absolute_url(self):
        return reverse('task_detail', kwargs={'pk': self.pk})

    def save(self, *args, **kwargs):
        ### On creation, set ready_time
        if self._state.adding:
            self.ready_datetime = timezone.now()
            if self.project is not None:
                self.project_order = self.project.task_set.count() + 1
                if self.project.due_date is not None:
                    if self.due_date is None:
                        self.due_date = self.project.due_date
                    elif self.project.due_date < self.due_date:
                        self.due_date = self.project.due_date
            if self.goal is not None:
                self.goal_position = self.goal.tasks.count() + 1


        super().save(*args, **kwargs)

        Task.reschedule_flexible_tasks(self.user)
        Task.pull_back_flexible_tasks(self.user)

        # # Avoid infinite loop: only update other tasks if this is not a due_date-only update
        # # We check if only 'due_date' is being updated to prevent recursion
        # # If 'update_fields' is present and only 'due_date' is being updated, skip this block
        # update_fields = kwargs.get('update_fields', None)
        # if update_fields is not None and update_fields == ['due_date']:
        #     return

        # if self.goal and self.goal.due_date:
        #     tasks = self.goal.pending_tasks_wo_order()

        #     holiday_ranges = HolidayPeriod.get_holiday_ranges()

        #     num_working_days = Goal.weekdays_between(datetime.date.today(), self.goal.due_date, holiday_ranges)
        #     if num_working_days <= 0:
        #         working_days_per_task = 0
        #     else:
        #         if num_working_days >= len(tasks):
        #             # One day is rested from the amount of tasks because the first day does not count
        #             if len(tasks) == 1:
        #                 amount_of_tasks = 1
        #             else:
        #                 amount_of_tasks = len(tasks)-1
        #             working_days_per_task = math.floor(num_working_days / amount_of_tasks)
        #         else:
        #             working_days_per_task = num_working_days / len(tasks)
        #             tasks_per_day = math.ceil(1 / working_days_per_task)

        #     due_date = datetime.date.today()+datetime.timedelta(1)
        #     tasks_to_update = []
        #     if working_days_per_task >= 1 or working_days_per_task == 0:
        #         for task in tasks:
        #             if not Task.is_working_day(due_date):
        #                 due_date = Task.next_business_day(due_date, holiday_ranges)
        #             if task.due_date != due_date:
        #                 task.due_date = due_date
        #                 tasks_to_update.append(task)
        #             due_date = due_date + datetime.timedelta(days=working_days_per_task)
        #     else:
        #         due_date = Task.next_business_day(due_date, holiday_ranges)
        #         for i in range(0, len(tasks), tasks_per_day):
        #             chunk = tasks[i:i+tasks_per_day]
        #             for task in chunk:
        #                 if task.due_date != due_date:
        #                     task.due_date = due_date
        #                     tasks_to_update.append(task)
        #             due_date = Task.next_business_day(due_date, holiday_ranges)

        #     if tasks_to_update:
        #         Task.objects.bulk_update(tasks_to_update, ['due_date'])



    def update_ready_datetime(self):
        self.ready_datetime = timezone.now()
        self.save()

    def update_next_dates(self):
        self.start_date = self.next_start_date
        self.due_date = self.next_due_date
        self.save()

    @property
    def is_time_constrained(self):
        if self.due_date and self.planned_end_date and (self.planned_end_date > self.due_date):
            return True
        else:
            return False

    @property
    def display_deliverable(self):
        """Deliverable string to show for this task, combining the task's own
        deliverable (if any) with its goal's deliverable (if any).

        - If only the task has a deliverable, show the task's deliverable.
        - If only the goal has a deliverable, show the goal's deliverable.
        - If both have a deliverable, show both separated by a colon,
          task deliverable first, then goal deliverable.
        - If neither has a deliverable, returns an empty string.
        """
        task_deliverable = self.deliverable_name or ''
        goal_deliverable = self.goal.deliverable_name if self.goal else ''
        if task_deliverable and goal_deliverable:
            return f'{task_deliverable}: {goal_deliverable}'
        return task_deliverable or goal_deliverable

        # if self.goal:
        #     if self.goal.is_time_constrained:
        #         return True

        # if not self.due_date:
        #     return False
        # elif (datetime.datetime.today().date() >= self.due_date):
        #     return True
        # else:
        #     if not self.length:
        #         self.length = 0
        #     return ((self.length / 60) > weekdays_between(datetime.datetime.today().date(), self.due_date))




    class Meta:
        ordering = ['ready_datetime']


class Project(models.Model):

    OPEN = 0
    ABANDONED = 1
    FINISHED = 2

    STATUS = (
        (OPEN, 'Open'),
        (ABANDONED, 'Abandoned'),
        (FINISHED, 'Finished'),
    )

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    creation_datetime = models.DateTimeField(auto_now_add=True)
    modification_datetime = models.DateTimeField(auto_now=True)
    status = models.IntegerField(choices=STATUS, default=OPEN)
    due_date = models.DateField(blank=True, null=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def pending_tasks(self):
        return self.task_set.filter(status__in=[Task.PENDING, Task.BLOCKED]).order_by('creation_datetime')

    def next_task(self):
        q1 = Q(start_date=datetime.date.today()) & Q(
            start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        query = q1 | q2 | q3 | q4

        next_tasks = self.task_set.filter(status=Task.PENDING).filter(
            query).order_by('project_order')
        if len(next_tasks) >= 1:
            return next_tasks[0]
        else:
            return None

    def get_absolute_url(self):
        return reverse('project_detail', kwargs={'pk': self.pk})

    def save(self, *args, **kwargs):
        """
        Persist the project first (so it has a PK), then ensure all pending tasks
        within the project have a due_date that is <= the project due_date.
        """
        update_fields = kwargs.get("update_fields")
        super().save(*args, **kwargs)

        # Only propagate if due_date is set and either we're doing a full save
        # or due_date is explicitly being updated.
        if self.due_date is None:
            return
        if update_fields is not None and "due_date" not in update_fields:
            return

        for task in self.task_set.filter(status=Task.PENDING):
            if task.due_date is None or self.due_date < task.due_date:
                task.due_date = self.due_date
                task.save(update_fields=["due_date"])

    class Meta:
        ordering = ['name']


class Context(models.Model):
    name = models.CharField(max_length=100)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,
                             on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('context_detail', kwargs={'pk': self.pk})

    def pending_tasks(self):
        q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        in_the_future = q1 | q2 | q3 | q4

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
        )

        last_task_from_each_project = self.tasks.filter(
            status=Task.PENDING,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project)

        return tasks_wo_project.union(last_task_from_each_project).order_by('due_date', 'ready_datetime')

    def active_pending_tasks(self):
        q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        in_the_future = q1 | q2 | q3 | q4

        q5 = Q(tasklist=Task.NEXT_ACTION)
        active_task = in_the_future & q5

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
        ).filter(active_task)

        last_task_from_each_project = self.tasks.filter(
            status=Task.PENDING,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project).filter(active_task)

        return tasks_wo_project.union(last_task_from_each_project).order_by('due_date', 'ready_datetime')

    def done_tasks(self):
        return self.tasks.filter(status=Task.DONE).order_by('-modification_datetime')

    class Meta:
        ordering = ['name']
        unique_together = (('name', 'user'),)


class Folder(models.Model):
    name = models.CharField(max_length=100)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("folder_detail", kwargs={"pk": self.pk})

    def pending_tasks(self):
        q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        in_the_future = q1 | q2 | q3 | q4

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
        )

        last_task_from_each_project = self.tasks.filter(
            status=Task.PENDING,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project)

        return tasks_wo_project.union(last_task_from_each_project).order_by('due_date', 'ready_datetime')

    class Meta:
        ordering = ["name"]
        unique_together = (("name", "user"),)


class TaskTimeEntry(models.Model):
    """One row per timer stop; used for per-day / folder time reports."""

    task = models.ForeignKey(
        'Task', on_delete=models.CASCADE, related_name='time_entries'
    )
    seconds = models.PositiveIntegerField()
    work_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.task_id} {self.work_date} {self.seconds}s'


class TaskTimerSession(models.Model):
    """Server-side active/paused timer so elapsed time survives reload and other tabs."""

    task = models.OneToOneField(
        'Task',
        on_delete=models.CASCADE,
        related_name='timer_session',
    )
    accumulated_seconds = models.PositiveIntegerField(default=0)
    segment_started_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def total_elapsed_seconds(self, now=None):
        now = now or timezone.now()
        total = int(self.accumulated_seconds)
        if self.segment_started_at:
            delta = (now - self.segment_started_at).total_seconds()
            if delta > 0:
                total += int(delta)
        return min(total, 86400 * 2)

    class Meta:
        verbose_name = 'Task timer session'

    def __str__(self):
        return f'task={self.task_id} acc={self.accumulated_seconds} seg={self.segment_started_at}'


class Goal(models.Model):
    OPEN = 1
    CLOSED = 0

    STATUS = (
        (OPEN, 'OPEN'),
        (CLOSED, 'CLOSED'),
    )

    name = models.CharField(max_length=100)
    references = models.TextField(blank=True)
    due_date = models.DateField(blank=True, null=True)
    status = models.IntegerField(choices=STATUS, default=OPEN)
    roadmap = models.BooleanField(default=False)
    deliverable_name = models.CharField(
        max_length=500,
        blank=True,
        help_text='Name/description of the deliverable produced by this goal, if any. '
                   'Leave blank if this goal has no deliverable.',
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("goal_detail", kwargs={"pk": self.pk})

    @classmethod
    def weekdays_between(cls, start_date, end_date, holiday_ranges=[]):
        # Generate the range of dates
        if not isinstance(end_date, datetime.date):
            return 0
        day_generator = (start_date + datetime.timedelta(days=x) for x in range((end_date - start_date).days + 1))
        # Count the weekdays
        return sum(1 for day in day_generator if day.weekday() < 5 and not any(start_date <= day <= end_date for start_date, end_date in holiday_ranges))

    def update_goal_tasks_due_date(self):
        tasks = self.pending_tasks_wo_order()
        holiday_ranges = HolidayPeriod.get_holiday_ranges()

        if self.due_date:
            if not tasks:
                return

            # First assignment date is tomorrow or the next business day
            due_date = datetime.date.today() + datetime.timedelta(1)
            if not Task.is_working_day(due_date, holiday_ranges):
                due_date = Task.next_business_day(due_date, holiday_ranges)

            # Calculate working days from first assignment date to goal due date
            num_working_days = Goal.weekdays_between(due_date, self.due_date, holiday_ranges)

            tasks_to_update = []

            if num_working_days <= 0:
                # No working days left: assign all tasks to goal due date
                for task in tasks:
                    if task.due_date != self.due_date:
                        task.due_date = self.due_date
                        tasks_to_update.append(task)
            elif num_working_days >= len(tasks):
                # More (or equal) working days than tasks: space tasks evenly
                if len(tasks) == 1:
                    working_days_per_task = 0
                else:
                    working_days_per_task = math.floor((num_working_days - 1) / (len(tasks) - 1))

                for task in tasks:
                    # Ensure task due_date doesn't exceed goal due_date
                    if due_date > self.due_date:
                        due_date = self.due_date
                    if task.due_date != due_date:
                        task.due_date = due_date
                        tasks_to_update.append(task)
                    # Add working days, not calendar days
                    if working_days_per_task > 0:
                        due_date = Task.add_business_days(due_date, working_days_per_task, holiday_ranges)
            else:
                # More tasks than working days: distribute extra tasks to first days
                base_tasks_per_day = len(tasks) // num_working_days
                extra_tasks = len(tasks) % num_working_days
                task_idx = 0
                day = 0
                while task_idx < len(tasks):
                    # First 'extra_tasks' days get one additional task
                    count = base_tasks_per_day + (1 if day < extra_tasks else 0)
                    for task in tasks[task_idx:task_idx+count]:
                        if task.due_date != due_date:
                            task.due_date = due_date
                            tasks_to_update.append(task)
                    task_idx += count
                    day += 1
                    if task_idx < len(tasks):
                        due_date = Task.next_business_day(due_date, holiday_ranges)

            if tasks_to_update:
                Task.objects.bulk_update(tasks_to_update, ['due_date'])
        else:
            due_date = datetime.date.today() + datetime.timedelta(1)

            if not Task.is_working_day(due_date, holiday_ranges):
                due_date = Task.next_business_day(due_date, holiday_ranges)

            for task in tasks:
                task.due_date = due_date
                task.save()
                due_date = Task.next_business_day(due_date, holiday_ranges)

    def assign_slack_days(self):
        """
        Assign each pending task to a unique slack day (< 8 hours scheduled),
        using Task.next_slack_day to find available days sequentially.
        No two tasks from this goal will share the same slack day; each
        subsequent task is assigned to the next available slack day after
        the previous one.
        """
        tasks = list(self.pending_tasks_wo_order())
        if not tasks:
            return

        last_assigned = None
        for task in tasks:
            slack_day = Task.next_slack_day(self.user, after_date=last_assigned)
            last_assigned = slack_day
            if task.due_date != slack_day:
                task.due_date = slack_day
                task.save(update_fields=['due_date'])

    def chain_pending_tasks(self):
        """
        Chain pending tasks in goal order: every task after the first is set
        to be blocked by the task immediately before it.
        """
        tasks = list(self.pending_tasks_wo_order())
        if len(tasks) < 2:
            return
        tasks_to_update = []
        previous = tasks[0]
        for task in tasks[1:]:
            task.blocked_by = previous
            task.status = Task.BLOCKED
            tasks_to_update.append(task)
            previous = task
        Task.objects.bulk_update(tasks_to_update, ['blocked_by', 'status'])

    def pending_tasks(self):
        q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        in_the_future = q1 | q2 | q3 | q4

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status=Task.PENDING,
            #tasklist=Task.NEXT_ACTION,
        )

        last_task_from_each_project = self.tasks.filter(
            status=Task.PENDING,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project)

        return tasks_wo_project.union(last_task_from_each_project).order_by('due_date', 'goal_position', 'ready_datetime')

    def pending_and_blocked_tasks(self):
        """
        Like pending_tasks(), but also includes BLOCKED tasks, so the
        goal's task table can show the full chain set up by
        chain_pending_tasks() instead of just the single next actionable
        task.
        """
        statuses = [Task.PENDING, Task.BLOCKED]

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status__in=statuses,
        )

        last_task_from_each_project = self.tasks.filter(
            status__in=statuses,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project)

        return tasks_wo_project.union(last_task_from_each_project).order_by('due_date', 'goal_position', 'ready_datetime')

    def pending_tasks_wo_order(self):
        q1 = Q(start_date=datetime.date.today()) & Q(start_time__lte=datetime.datetime.now())
        q2 = Q(start_date=datetime.date.today()) & Q(start_time__isnull=True)
        q3 = Q(start_date__lt=datetime.date.today())
        q4 = Q(start_date__isnull=True)
        in_the_future = q1 | q2 | q3 | q4

        tasks_wo_project = self.tasks.filter(
            project__isnull=True,
            status=Task.PENDING,
            #tasklist=Task.NEXT_ACTION,
        )

        last_task_from_each_project = self.tasks.filter(
            status=Task.PENDING,
            project__isnull=False,
            project__status=Project.OPEN
        ).order_by('project_id', 'project_order').distinct('project_id')

        last_task_from_each_project = Task.objects.filter(pk__in=last_task_from_each_project)

        return tasks_wo_project.union(last_task_from_each_project).order_by('goal_position', 'ready_datetime')

    @property
    def total_task_length(self):
        #return self.tasks.aggregate(total_length=models.Sum('length'))['total_length'] or 0
        #return self.pending_tasks().sum('length')
        #return self.pending_tasks().aggregate(Sum('length'))
        total_length = 0
        for task in self.pending_tasks():
            if task.length:
                total_length += task.length
        return total_length

    @property
    def speed_req(self):
        days_between = Goal.weekdays_between(datetime.datetime.today().date(), self.due_date)
        if days_between == 0:
            days_between = 1
        return math.ceil(self.total_task_length / 60 / days_between)

    @property
    def is_time_constrained(self):
        total_length = 0
        for task in self.pending_tasks().all():
            if task.length:
                total_length += task.length
        if not self.due_date:
            return False
        return (total_length / 60) > weekdays_between(datetime.datetime.today().date(), self.due_date)

    class Meta:
        ordering = ["name"]
        unique_together = (("name", "user"),)


class Assignee(models.Model):
    name = models.CharField(max_length=100)
    creation_datetime = models.DateTimeField(auto_now_add=True)
    modification_datetime = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('assignee_detail', kwargs={'pk': self.pk})

    class Meta:
        ordering = ['name']
        unique_together = (('name', 'user'),)


class HolidayPeriod(models.Model):
    name = models.CharField(max_length=100)
    start_date = models.DateField(db_index=True)
    end_date = models.DateField(db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('holidayperiod_detail', kwargs={'pk': self.pk})

    class Meta:
        ordering = ['start_date']
        unique_together = (('name', 'user'),)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        cache.delete('holiday_ranges')

    def delete(self, *args, **kwargs):
        super().delete(*args, **kwargs)
        cache.delete('holiday_ranges')

    @classmethod
    def get_holiday_ranges(cls):
        holiday_ranges = cache.get('holiday_ranges')
        if not holiday_ranges:
            holiday_ranges = list(HolidayPeriod.objects.values_list('start_date', 'end_date'))
            cache.set('holiday_ranges', holiday_ranges, timeout=3600) # 1 hour
        return holiday_ranges


class DailyPlan(models.Model):
    """
    The fixed set of tasks (up to MAX_TASKS) committed to one specific date.

    A plan is normally built at the end of a working day, from the daily
    plan selection page, for the next business day. Task membership is
    frozen once the planned date arrives (see is_locked); until then the
    draft can still be edited by re-opening the selection page.
    """

    MAX_TASKS = 8

    date = models.DateField(db_index=True)
    creation_datetime = models.DateTimeField(auto_now_add=True)
    modification_datetime = models.DateTimeField(auto_now=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)

    class Meta:
        ordering = ['-date']
        unique_together = (('user', 'date'),)

    def __str__(self):
        return f'Daily plan {self.date}'

    def get_absolute_url(self):
        return reverse('daily_plan_detail', kwargs={'plan_date': self.date})

    @property
    def is_locked(self):
        """A plan becomes immutable once its date has arrived."""
        return self.date <= timezone.localdate()

    @property
    def tasks(self):
        """All plan tasks, in committed order (by position)."""
        return Task.objects.filter(
            dailyplan_tasks__daily_plan=self,
        ).order_by('dailyplan_tasks__position')

    @property
    def pending_tasks(self):
        return self.tasks.filter(status=Task.PENDING)

    @property
    def done_tasks(self):
        return self.tasks.filter(status=Task.DONE)

    def add_task(self, task):
        """
        Append a task at the end of the plan.

        Returns (ok, error_message); error_message is None on success.
        """
        if self.is_locked:
            return False, 'This daily plan is locked: its date has already arrived.'
        if DailyPlanTask.objects.filter(daily_plan=self, task=task).exists():
            return True, None
        if self.plan_tasks.count() >= self.MAX_TASKS:
            return False, f'A daily plan can hold at most {self.MAX_TASKS} tasks.'
        max_position = self.plan_tasks.aggregate(
            models.Max('position')
        )['position__max'] or 0
        DailyPlanTask.objects.create(
            daily_plan=self, task=task, position=max_position + 1
        )
        return True, None

    def remove_task(self, task):
        """Remove a task from the plan. Returns (ok, error_message)."""
        if self.is_locked:
            return False, 'This daily plan is locked: its date has already arrived.'
        DailyPlanTask.objects.filter(daily_plan=self, task=task).delete()
        return True, None

    def set_tasks(self, tasks):
        """
        Replace plan membership with `tasks`, in the given order.

        Returns (ok, error_message).
        """
        if self.is_locked:
            return False, 'This daily plan is locked: its date has already arrived.'
        if len(tasks) > self.MAX_TASKS:
            return False, f'A daily plan can hold at most {self.MAX_TASKS} tasks.'
        DailyPlanTask.objects.filter(daily_plan=self).delete()
        DailyPlanTask.objects.bulk_create([
            DailyPlanTask(daily_plan=self, task=task, position=position)
            for position, task in enumerate(tasks, start=1)
        ])
        return True, None


class DailyPlanTask(models.Model):
    """Ordered membership row: a task and its position within a daily plan."""

    daily_plan = models.ForeignKey(
        DailyPlan, on_delete=models.CASCADE, related_name='plan_tasks'
    )
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name='dailyplan_tasks'
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['position']
        unique_together = (('daily_plan', 'task'),)

    def __str__(self):
        return f'#{self.position} {self.task} ({self.daily_plan})'
