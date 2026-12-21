import datetime
import uuid
from django.urls import reverse
#from datetime import datetime, date, timedelta

from django.test import TestCase
from tasks.models import (
    Task, Project, Context, Goal,
    DailyPlan, DailyPlanTask,
)
from myauth.models import MyUser
from django.utils import timezone

import time_machine


def mylogin(the_test):
    """Logins with default 'testuser' and returns MyUser object"""

    the_test.client.login(username='testuser', password='testpassword')
    return MyUser.objects.get(username="testuser")

def create_task(user, *args, **kwargs):
    """Create task with random data except for user and specified data and returns the task"""

    if 'name' in kwargs.keys():
        name = kwargs['name']
    else:
        name = "Paint the bedroom #{0}".format(uuid.uuid4())

    if 'project' in kwargs.keys():
        project = kwargs['project']
    else:
        project = create_project(user)

    return Task.objects.create(
        name=name,
        start_date=datetime.date.today(),
        start_time=timezone.now().time(),
        due_date=datetime.date.today() + datetime.timedelta(days=1),
        due_time=timezone.now().time(),
        repeat=Task.NO,
        repeat_from=Task.DUE_DATE,
        length=15,
        priority=Task.BLOCKER,
        note="This is a test task",
        tasklist=Task.NEXT_ACTION,
        project=project,
        user=user,
    )

def create_context(user, *args, **kwargs):
    if 'name' in kwargs.keys():
        name = kwargs['name']
    else:
        name = "Context #{0}".format(uuid.uuid4())

    return Context.objects.create(
        name=name,
        user=user,
    )

def create_project(user, *args, **kwargs):
    if 'name' in kwargs.keys():
        name = kwargs['name']
    else:
        name = "Run a marathon #{0}".format(uuid.uuid4())

    return Project.objects.create(
        name=name,
        description="Run a marathon once in live",
        user=user,
    )

class ProjectTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username='testuser',
            password='testpassword',
        )

    def test_project_pending_tasks(self):
        project = Project.objects.create(
            name="Test Project 1",
            user=MyUser.objects.last(),
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )

        Task.objects.create(
            name="Test Task 1",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=MyUser.objects.last(),
        )

        self.assertEqual(project.pending_tasks().count(), 1)

    def test_task_within_project_gets_due_date(self):
        """
        When a project with end date is modified, all tasks within the project should have an end date equal or before to the project end date.
        """ 
        project = Project.objects.create(
            name="Test Project 1",
            user=MyUser.objects.last(),
            due_date=datetime.date.today(),
        )

        task = Task.objects.create(
            name="Test Task 1",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=MyUser.objects.last(),
        )

        self.assertEqual(task.due_date, project.due_date)

    def test_task_within_project_gets_max_due_date(self):
        """
        When a project with end date is modified, all tasks within the project should have an end date equal or before to the project end date.
        """ 
        project = Project.objects.create(
            name="Test Project 1",
            user=MyUser.objects.last(),
            due_date=datetime.date.today(),
        )

        task = Task.objects.create(
            name="Test Task 1",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=MyUser.objects.last(),
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )

        self.assertEqual(task.due_date, project.due_date)

    def test_if_project_due_date_modified_task_modified(self):
        """If the due_date of a project is modified, the due_date of all tasks related should be modified.""" 
        
        project = Project.objects.create(
            name="Test Project 1",
            user=MyUser.objects.last(),
            due_date=datetime.date.today() + datetime.timedelta(days=10),
        )

        task = Task.objects.create(
            name="Test Task 1",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=MyUser.objects.last(),
        )

        project.due_date = datetime.date.today() + datetime.timedelta(days=5)
        project.save()

        task.refresh_from_db()
        self.assertEqual(task.due_date, project.due_date)

class TaskTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username='testuser',
            password='testpassword',
        )

    def test_task_repeat_enum_display_values(self):
        user = MyUser.objects.get(username="testuser")

        task = Task.objects.create(
            name="Paint the bedroom",
            repeat=Task.NO,
            project=Project.objects.create(name="Test Project", user=user),
            user=user,
        )

        self.assertEqual(task.get_repeat_display(), "No")
        task.repeat = Task.DAILY
        self.assertEqual(task.get_repeat_display(), "Daily")        
        task.repeat = Task.WEEKLY
        self.assertEqual(task.get_repeat_display(), "Weekly") 
        task.repeat = Task.BIWEEKLY
        self.assertEqual(task.get_repeat_display(), "Biweekly") 
        task.repeat = Task.MONTHLY
        self.assertEqual(task.get_repeat_display(), "Monthly") 
        task.repeat = Task.BIMONTHLY
        self.assertEqual(task.get_repeat_display(), "Bimonthly")
        task.repeat = Task.QUATERLY
        self.assertEqual(task.get_repeat_display(), "Quaterly")
        task.repeat = Task.SEMIANNUALLY
        self.assertEqual(task.get_repeat_display(), "Semiannually")
        task.repeat = Task.YEARLY
        self.assertEqual(task.get_repeat_display(), "Yearly")   

    def test_task_repeat_from_enum_display_values(self):
        user = MyUser.objects.get(username="testuser")

        task = Task.objects.create(
            name="Paint the bedroom",
            repeat=Task.WEEKLY,
            repeat_from=Task.DUE_DATE,
            project=Project.objects.create(name="Test Project", user=user),
            user=user,
        )

        self.assertEqual(task.get_repeat_from_display(), "Due Date")
        task.repeat_from = Task.COMPLETION_DATE
        self.assertEqual(task.get_repeat_from_display(), "Completion Date")        

    def test_task_priority_enum_display_values(self):
        user = MyUser.objects.get(username="testuser")

        task = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.BLOCKER,
            user=user,
        )

        self.assertEqual(task.get_priority_display(), "Blocker")
        task.priority = Task.CRITICAL
        self.assertEqual(task.get_priority_display(), "Critical")
        task.priority = Task.MAJOR
        self.assertEqual(task.get_priority_display(), "Major")
        task.priority = Task.NORMAL
        self.assertEqual(task.get_priority_display(), "Normal")
        task.priority = Task.MINOR
        self.assertEqual(task.get_priority_display(), "Minor")

    def test_task_priority_enum_values_order(self):
        user = MyUser.objects.get(username="testuser")

        task1 = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.BLOCKER,
            user=user,
        )

        task2 = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.CRITICAL,
            user=user,
        )

        task3 = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.MAJOR,
            user=user,
        )

        task4 = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.NORMAL,
            user=user,
        )

        task5 = Task.objects.create(
            name="Paint the bedroom",
            priority=Task.MINOR,
            user=user,
        )

        self.assertEqual(task1.priority > task2.priority, True)
        self.assertEqual(task2.priority > task3.priority, True)
        self.assertEqual(task3.priority > task4.priority, True)
        self.assertEqual(task4.priority > task5.priority, True)                

    def test_task_tasklist_enum_display_values(self):
        user = MyUser.objects.get(username="testuser")

        task = Task.objects.create(
            name="Paint the bedroom",
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        self.assertEqual(task.get_tasklist_display(), "Next Action")
        task.tasklist = Task.SOMEDAY_MAYBE
        self.assertEqual(task.get_tasklist_display(), "Someday / Maybe")
        task.tasklist = Task.SUPPORT_MATERIAL
        self.assertEqual(task.get_tasklist_display(), "Support Material")
        task.tasklist = Task.NOT_THIS_WEEK
        self.assertEqual(task.get_tasklist_display(), "Not This Week")
    
    def test_task_repeat_daily_no_start_no_due_completion(self):
        task = Task()
        task.name = "Test Task"
        task.repeat = Task.DAILY
        task.repeat_from = Task.COMPLETION_DATE
        self.assertEqual(task.next_start_date, None)
        self.assertEqual(task.next_due_date, None)

    # def test_task_repeat_daily_yes_start_no_due_completion(self):
    #     task = Task()
    #     task.name = "Test Task"
    #     task.repeat = Task.DAILY
    #     task.repeat_from = Task.COMPLETION_DATE
    #     task.start_date = datetime.datetime.strptime("03/04/20", '%d/%m/%y').date()
    #     self.assertEqual(task.next_start_date, datetime.date.today() + datetime.timedelta(days=1))
    #     self.assertEqual(task.next_due_date, None)

    # def test_task_repeat_daily_no_start_yes_due_completion(self):
    #     task = Task()
    #     task.name = "Test Task"
    #     task.repeat = Task.DAILY
    #     task.repeat_from = Task.COMPLETION_DATE
    #     task.due_date = datetime.datetime.strptime("03/04/20", "%d/%m/%y").date()
    #     self.assertEqual(task.next_start_date, None)
    #     self.assertEqual(task.next_due_date, datetime.date.today() + datetime.timedelta(days=1))
        
    # def test_task_repeat_daily_yes_start_yes_due_completion(self):
    #     task = Task()
    #     task.name = "Test Task"
    #     task.repeat = Task.DAILY
    #     task.repeat_from = Task.COMPLETION_DATE
    #     task.start_date = datetime.datetime.strptime("03/04/20", '%d/%m/%y').date()
    #     task.due_date = datetime.datetime.strptime("03/04/20", '%d/%m/%y').date()
    #     self.assertEqual(task.next_start_date, datetime.date.today() + datetime.timedelta(days=1))
    #     self.assertEqual(task.next_due_date, datetime.date.today() + datetime.timedelta(days=1))

    def test_task_next_date_weekly_from_completion(self):
        task = Task()
        task.name = "Test Task"
        task.repeat = Task.WEEKLY
        task.repeat_from = Task.COMPLETION_DATE
        self.assertEqual(task.next_start_date, None)
        self.assertEqual(task.next_due_date, None)

    # def test_task_next_date_weekly_from_due(self):
    #     task = Task()
    #     task.name = "Test Task"
    #     task.repeat = Task.WEEKLY
    #     task.due_date = datetime.datetime.strptime("03/04/20", '%d/%m/%y').date()
    #     task.repeat_from = Task.DUE_DATE
    #     self.assertEqual(task.next_start_date, None)
    #     self.assertEqual(task.next_due_date, task.due_date + datetime.timedelta(days=7))

    def test_task_project_order(self):
        """Checks that new project task sets project_order correctly"""
        user = MyUser.objects.get(username="testuser")

        project = Project.objects.create(
            name="Test Project",
            user=user,
        )
        task1 = Task.objects.create(
            name="Test Task 1",
            project=project,
            user=user,
        )
        task2 = Task.objects.create(
            name="Test Task 1",
            project=project,
            user=user,
        )        
        self.assertEqual(task1.project_order, 1)
        self.assertEqual(task2.project_order, 2)


    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_next_business_day_friday(self):
        date = Task.next_business_day()
        
        self.assertEqual(datetime.date.today(), datetime.date(2021, 4, 9))
        self.assertEqual(date, datetime.date.today()+datetime.timedelta(days=3))

    @time_machine.travel(datetime.date(2021, 4, 8))
    def test_next_business_day_monday(self):
        date = Task.next_business_day()

        self.assertEqual(date, datetime.date.today()+datetime.timedelta(days=1))

    @time_machine.travel(datetime.date(2025, 9, 28))
    def test_next_business_day_sunday(self):
        current_date = datetime.date.today()
        next_day = Task.next_business_day(current_date)

        self.assertEqual(next_day, datetime.date(2025, 9, 29))


class UpdatePlannedEndDateTests(TestCase):
    """
    Regression tests for Task.update_planned_end_date(), which plans
    the next actions list into 8h-per-working-day groups starting
    today.
    """

    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')

    @time_machine.travel(datetime.datetime(2026, 12, 21, 10, 0))
    def test_far_future_start_task_does_not_move_earlier_groups(self):
        """
        A task that starts far in the future is planned at its start
        date, but the tasks that come before it in the list keep their
        own (earlier) planned dates.

        The plan is requested with 'ignore' because the nextactions
        list itself no longer shows future-start tasks; the daily plan
        selection still plans them for future days.

        Regression test: the grouping loop used to fast-forward a
        shared plan_date variable, and the assignment loop then started
        from that value, shifting the whole plan (first task included)
        to the future start date.
        """
        early = Task.objects.create(
            name='Due today', user=self.user, tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today(), length=1,
        )
        middle = Task.objects.create(
            name='Due tomorrow', user=self.user, tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=1), length=1,
        )
        future = Task.objects.create(
            name='Starts in April', user=self.user, tasklist=Task.NEXT_ACTION,
            start_date=datetime.date(2027, 4, 5), length=1,
        )

        Task.get_task_plan('nextactions', None, None, 'ignore', self.user)

        early.refresh_from_db()
        middle.refresh_from_db()
        future.refresh_from_db()
        self.assertEqual(early.planned_end_date, datetime.date(2026, 12, 21))
        self.assertEqual(middle.planned_end_date, datetime.date(2026, 12, 21))
        self.assertGreaterEqual(future.planned_end_date, datetime.date(2027, 4, 5))


class NextActionsOrderingRulesTests(TestCase):
    """
    Unit tests for Task._apply_nextactions_ordering_rules(), which
    positions not-yet-started and blocked tasks in the next actions
    list.

    The tasks are created in the Someday/Maybe list on purpose: every
    Task.save() re-plans the whole next actions list (see
    reschedule_flexible_tasks), which would overwrite the due/planned
    dates these tests need to pin.
    """

    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')

    def _task(self, **kwargs):
        kwargs.setdefault('user', self.user)
        kwargs.setdefault('tasklist', Task.SOMEDAY_MAYBE)
        return Task.objects.create(**kwargs)

    def test_future_start_task_after_tasks_planned_before_its_start_date(self):
        task_a = self._task(
            name='A', due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        task_b = self._task(
            name='B', due_date=datetime.date.today() + datetime.timedelta(days=7),
        )
        # Due in 10 days, but planned to be done in 3 days.
        task_c = self._task(
            name='C',
            due_date=datetime.date.today() + datetime.timedelta(days=10),
            planned_end_date=datetime.date.today() + datetime.timedelta(days=3),
        )
        # Starts in 5 days (its due date would make the database order
        # put it right after task_a).
        future = self._task(
            name='F',
            start_date=datetime.date.today() + datetime.timedelta(days=5),
            due_date=datetime.date.today() + datetime.timedelta(days=2),
        )

        # The order the database query gives (by due date).
        ordered = Task._apply_nextactions_ordering_rules(
            [task_a, future, task_b, task_c]
        )

        # The task planned 3 days from now must come before the one
        # starting in 5 days, even though its due date is later.
        self.assertEqual([t.name for t in ordered], ['A', 'B', 'C', 'F'])

    def test_blocked_task_after_future_start_blocker(self):
        blocker = self._task(
            name='Blocker',
            start_date=datetime.date.today() + datetime.timedelta(days=5),
        )
        blocked = self._task(
            name='Blocked',
            status=Task.BLOCKED,
            blocked_by=blocker,
            # Overdue, so the database order alone would put it first.
            due_date=datetime.date.today() - datetime.timedelta(days=1),
        )
        other = self._task(
            name='Other',
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )

        ordered = Task._apply_nextactions_ordering_rules(
            [blocked, other, blocker]
        )

        # The blocker is placed by its start date, and the blocked task
        # follows it even though it is more overdue.
        self.assertEqual([t.name for t in ordered], ['Other', 'Blocker', 'Blocked'])

    def test_future_start_blocked_task_not_before_its_start_date(self):
        blocker = self._task(
            name='Blocker',
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        task_x = self._task(
            name='X',
            due_date=datetime.date.today() + datetime.timedelta(days=3),
        )
        blocked = self._task(
            name='Blocked',
            status=Task.BLOCKED,
            blocked_by=blocker,
            start_date=datetime.date.today() + datetime.timedelta(days=5),
            due_date=datetime.date.today() + datetime.timedelta(days=2),
        )

        ordered = Task._apply_nextactions_ordering_rules(
            [blocker, blocked, task_x]
        )

        # The blocked task goes after its blocker, but never before the
        # tasks due/planned around its own start date.
        self.assertEqual([t.name for t in ordered], ['Blocker', 'X', 'Blocked'])


class GoalModelTests(TestCase):

    def setUp(self):    
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.goal = Goal.objects.create(name='Test Goal', user=self.user)

    def test_str_method(self):
        """Test the string representation of the Goal model."""
        self.assertEqual(str(self.goal), 'Test Goal')

    def test_get_absolute_url(self):
        """Test the get_absolute_url method."""
        self.assertEqual(self.goal.get_absolute_url(), reverse('goal_detail', kwargs={'pk': self.goal.pk}))

    def test_unique_together(self):
        """Test the unique_together constraint."""
        with self.assertRaises(Exception):
            Goal.objects.create(name='Test Goal', user=self.user)

    def test_pending_tasks(self):
        """Test the pending_tasks method."""
        # Create some tasks related to the goal
        task1 = Task.objects.create(
            name='Task 1',
            goal=self.goal,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today(),
            start_time=timezone.now().time(),
            user = self.user
        )

        task2 = Task.objects.create(
            name='Task 2',
            goal=self.goal,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today(),
            start_time=None,
            user = self.user
        )

        task3 = Task.objects.create(
            name='Task 3',
            goal=self.goal,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today() - datetime.timedelta(days=1),
            user = self.user
        )

        task4 = Task.objects.create(
            name='Task 4',
            goal=self.goal,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            start_date=None,
            user = self.user
        )

        project = Project.objects.create(
            name='Project 1',
            status=Project.OPEN,
            user = self.user
        )

        task5 = Task.objects.create(
            name='Task 5',
            goal=self.goal,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=1,
            user = self.user
        )

        pending_tasks = self.goal.pending_tasks()
        
        self.assertIn(task1, pending_tasks)
        self.assertIn(task2, pending_tasks)
        self.assertIn(task3, pending_tasks)
        self.assertIn(task4, pending_tasks)
        self.assertIn(task5, pending_tasks)
        self.assertEqual(pending_tasks.count(), 5)

    def test_ordering(self):
        """Test the ordering of the Goal model."""
        goal2 = Goal.objects.create(name='Another Goal', user=self.user)
        goals = Goal.objects.all()
        self.assertEqual(goals[0], goal2)
        self.assertEqual(goals[1], self.goal)

    def test_chain_pending_tasks(self):
        """Each task after the first gets blocked by the task right before it, in goal order."""
        task1 = Task.objects.create(
            name='Task 1', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )
        task2 = Task.objects.create(
            name='Task 2', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=2, user=self.user,
        )
        task3 = Task.objects.create(
            name='Task 3', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=3, user=self.user,
        )

        self.goal.chain_pending_tasks()

        task1.refresh_from_db()
        task2.refresh_from_db()
        task3.refresh_from_db()

        self.assertIsNone(task1.blocked_by)
        self.assertEqual(task1.status, Task.PENDING)

        self.assertEqual(task2.blocked_by, task1)
        self.assertEqual(task2.status, Task.BLOCKED)

        self.assertEqual(task3.blocked_by, task2)
        self.assertEqual(task3.status, Task.BLOCKED)

    def test_pending_and_blocked_tasks_includes_blocked(self):
        """pending_and_blocked_tasks() returns both PENDING and BLOCKED tasks."""
        task1 = Task.objects.create(
            name='Task 1', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )
        task2 = Task.objects.create(
            name='Task 2', goal=self.goal, status=Task.BLOCKED,
            blocked_by=task1, tasklist=Task.NEXT_ACTION, goal_position=2,
            user=self.user,
        )
        done_task = Task.objects.create(
            name='Done Task', goal=self.goal, status=Task.DONE,
            tasklist=Task.NEXT_ACTION, goal_position=3, user=self.user,
        )

        tasks = self.goal.pending_and_blocked_tasks()

        self.assertIn(task1, tasks)
        self.assertIn(task2, tasks)
        self.assertNotIn(done_task, tasks)
        self.assertEqual(tasks.count(), 2)

    def test_chain_pending_tasks_no_op_with_fewer_than_two_tasks(self):
        """A goal with 0 or 1 pending task is left untouched."""
        self.goal.chain_pending_tasks()  # no tasks at all

        task1 = Task.objects.create(
            name='Task 1', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )

        self.goal.chain_pending_tasks()  # single task

        task1.refresh_from_db()
        self.assertIsNone(task1.blocked_by)
        self.assertEqual(task1.status, Task.PENDING)


class DailyPlanModelTests(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(
            username='testuser', password='testpassword',
        )

    def _task(self, name='Planned task', **kwargs):
        return Task.objects.create(name=name, user=self.user, **kwargs)

    def _plan(self, date=None):
        if date is None:
            date = timezone.localdate() + datetime.timedelta(days=1)
        return DailyPlan.objects.create(user=self.user, date=date)

    def test_str(self):
        plan = DailyPlan.objects.create(
            user=self.user, date=datetime.date(2026, 11, 16),
        )
        self.assertEqual(str(plan), 'Daily plan 2026-11-16')

    def test_get_absolute_url(self):
        plan = DailyPlan.objects.create(
            user=self.user, date=datetime.date(2026, 11, 16),
        )
        self.assertEqual(
            plan.get_absolute_url(),
            reverse('daily_plan_detail', kwargs={'plan_date': plan.date}),
        )

    def test_unique_user_and_date(self):
        date = timezone.localdate() + datetime.timedelta(days=1)
        DailyPlan.objects.create(user=self.user, date=date)
        with self.assertRaises(Exception):
            DailyPlan.objects.create(user=self.user, date=date)

    def test_add_task_assigns_sequential_positions(self):
        plan = self._plan()
        task1 = self._task('One')
        task2 = self._task('Two')
        task3 = self._task('Three')
        plan.add_task(task1)
        plan.add_task(task2)
        plan.add_task(task3)
        self.assertEqual(list(plan.tasks), [task1, task2, task3])

    def test_add_task_is_idempotent(self):
        plan = self._plan()
        task = self._task('One')
        plan.add_task(task)
        ok, error = plan.add_task(task)
        self.assertTrue(ok)
        self.assertIsNone(error)
        self.assertEqual(plan.plan_tasks.count(), 1)

    def test_add_task_rejects_ninth_task(self):
        plan = self._plan()
        tasks = [self._task(f'Task {i}') for i in range(9)]
        for task in tasks[:DailyPlan.MAX_TASKS]:
            ok, error = plan.add_task(task)
            self.assertTrue(ok)
        ok, error = plan.add_task(tasks[DailyPlan.MAX_TASKS])
        self.assertFalse(ok)
        self.assertIn(str(DailyPlan.MAX_TASKS), error)
        self.assertEqual(plan.plan_tasks.count(), DailyPlan.MAX_TASKS)

    def test_remove_task(self):
        plan = self._plan()
        task1 = self._task('One')
        task2 = self._task('Two')
        plan.add_task(task1)
        plan.add_task(task2)
        plan.remove_task(task1)
        self.assertEqual(list(plan.tasks), [task2])

    def test_pending_and_done_tasks(self):
        plan = self._plan()
        pending = self._task('Pending')
        done = self._task('Done')
        done.status = Task.DONE
        done.done_datetime = timezone.now()
        done.save()
        plan.add_task(pending)
        plan.add_task(done)
        self.assertEqual(list(plan.pending_tasks), [pending])
        self.assertEqual(list(plan.done_tasks), [done])

    def test_is_locked_when_date_arrives(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        future_plan = DailyPlan.objects.create(user=self.user, date=tomorrow)
        self.assertFalse(future_plan.is_locked)
        today_plan = DailyPlan.objects.create(
            user=self.user, date=timezone.localdate()
        )
        self.assertTrue(today_plan.is_locked)

    def test_locked_plan_rejects_membership_changes(self):
        plan = DailyPlan.objects.create(
            user=self.user, date=timezone.localdate()
        )
        task = self._task()
        ok, error = plan.add_task(task)
        self.assertFalse(ok)
        self.assertEqual(plan.plan_tasks.count(), 0)

        # Set up membership directly, then check removal is blocked too.
        DailyPlanTask.objects.create(daily_plan=plan, task=task, position=1)
        ok, error = plan.remove_task(task)
        self.assertFalse(ok)
        self.assertEqual(plan.plan_tasks.count(), 1)

        ok, error = plan.set_tasks([])
        self.assertFalse(ok)
        self.assertEqual(plan.plan_tasks.count(), 1)

    def test_set_tasks_replaces_membership_in_order(self):
        plan = self._plan()
        task1 = self._task('One')
        task2 = self._task('Two')
        task3 = self._task('Three')
        plan.add_task(task1)
        plan.add_task(task2)
        ok, error = plan.set_tasks([task3, task1])
        self.assertTrue(ok)
        self.assertEqual(list(plan.tasks), [task3, task1])

    def test_set_tasks_rejects_more_than_max(self):
        plan = self._plan()
        tasks = [self._task(f'Task {i}') for i in range(9)]
        ok, error = plan.set_tasks(tasks)
        self.assertFalse(ok)
        self.assertEqual(plan.plan_tasks.count(), 0)
