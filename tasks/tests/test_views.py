import datetime
import json
import time
import uuid

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import authenticate, login
from django.test import LiveServerTestCase
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from selenium import webdriver
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
import time_machine

from myauth.models import MyUser
from tasks.models import (
    Task,
    Project,
    Context,
    Goal,
    HolidayPeriod,
    Folder,
    TaskTimeEntry,
    TaskTimerSession,
    DailyPlan,
    DailyPlanTask,
)
from django.utils import timezone


def mylogin(the_test):
    """Logins with default 'testuser' and returns MyUser object"""

    the_test.client.login(username="testuser", password="testpassword")
    return MyUser.objects.get(username="testuser")


def create_task(user, *args, **kwargs):
    """Create task with random data except for user and specified data and returns the task"""

    if "name" in kwargs.keys():
        name = kwargs["name"]
    else:
        name = "Paint the bedroom #{0}".format(uuid.uuid4())

    if "project" in kwargs.keys():
        project = kwargs["project"]
    else:
        project = create_project(user)

    return Task.objects.create(
        name=name,
        start_date=datetime.date.today(),
        start_time=datetime.datetime.now().time(),
        due_date=datetime.date.today() + datetime.timedelta(days=1),
        due_time=datetime.datetime.now().time(),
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
    if "name" in kwargs.keys():
        name = kwargs["name"]
    else:
        name = "Context #{0}".format(uuid.uuid4())

    return Context.objects.create(
        name=name,
        user=user,
    )


def create_project(user, *args, **kwargs):
    if "name" in kwargs.keys():
        name = kwargs["name"]
    else:
        name = "Run a marathon #{0}".format(uuid.uuid4())

    return Project.objects.create(
        name=name,
        description="Run a marathon once in live",
        user=user,
    )


def wait_for_ajax(driver):
    wait = WebDriverWait(driver, 15)
    try:
        wait.until(lambda driver: driver.execute_script("return jQuery.active") == 0)
        wait.until(
            lambda driver: driver.execute_script("return document.readyState")
            == "complete"
        )
    except Exception as e:
        pass

class TaskPostponeViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    @time_machine.travel(datetime.date(2021, 4, 8))
    def test_postpone_wo_due_date(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        time.sleep(1)

        response = self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 1}),
            {"id": task_before.id, "ndays": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(1))
        self.assertEqual(task_after.due_date, None)

    @time_machine.travel(datetime.date(2021, 4, 8))
    def test_postpone_7_days_wo_due_date(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 7",
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        time.sleep(1)

        response = self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 7}),
            {"id": task_before.id, "ndays": 7},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(7))
        self.assertEqual(task_after.due_date, None)

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_postpone_wo_due_date_today_is_friday(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        time.sleep(1)

        response = self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 1}),
            {"id": task_before.id, "ndays": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(3))
        self.assertEqual(task_after.due_date, None)

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_postpone_w_due_date_in_future(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user,
            due_date=datetime.date.today() + datetime.timedelta(10),
        )

        time.sleep(1)

        self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 1}),
            {"id": task_before.id, "ndays": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(3))
        self.assertEqual(task_after.due_date, datetime.date.today() + datetime.timedelta(10))

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_postpone_w_due_date_in_past(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user,
            due_date=datetime.date.today() - datetime.timedelta(10),
        )

        time.sleep(1)

        self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 1}),
            {"id": task_before.id, "ndays": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(3))
        self.assertEqual(task_after.due_date, datetime.date.today() + datetime.timedelta(3))

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_postpone_w_start_and_due_date_in_past(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task_before = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user,
            due_date=datetime.date.today() - datetime.timedelta(10),
            start_date=datetime.date.today() - datetime.timedelta(10),
        )

        time.sleep(1)

        self.client.post(
            reverse("task_postpone", kwargs={"pk": task_before.id, "ndays": 1}),
            {"id": task_before.id, "ndays": 1},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        task_after = Task.objects.get(id=task_before.id)
        self.assertEqual(task_after.start_date, datetime.date.today() + datetime.timedelta(3))
        self.assertEqual(task_after.due_date, datetime.date.today() + datetime.timedelta(3))


class TaskMoveToEndOfDayViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_move_to_end_of_day_puts_task_last_among_ties(self):
        user = mylogin(self)
        due_date = datetime.date.today() + datetime.timedelta(5)

        task1 = Task.objects.create(
            name="Task 1", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.NORMAL,
        )
        task2 = Task.objects.create(
            name="Task 2", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.NORMAL,
        )
        task3 = Task.objects.create(
            name="Task 3", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.NORMAL,
        )

        response = self.client.post(
            reverse("task_move_to_end_of_day", kwargs={"pk": task1.id}),
            {"id": task1.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)

        task_list = Task.get_task_plan("nextactions", None, None, None, user)
        ids_in_order = [task.id for task in task_list]
        self.assertEqual(ids_in_order, [task2.id, task3.id, task1.id])

    def test_move_to_end_of_day_does_not_change_other_attributes(self):
        user = mylogin(self)
        due_date = datetime.date.today() + datetime.timedelta(5)

        task1 = Task.objects.create(
            name="Task 1", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.MAJOR, note="keep me",
        )

        self.client.post(
            reverse("task_move_to_end_of_day", kwargs={"pk": task1.id}),
            {"id": task1.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        task1.refresh_from_db()
        self.assertEqual(task1.due_date, due_date)
        self.assertEqual(task1.priority, Task.MAJOR)
        self.assertEqual(task1.note, "keep me")

    def test_move_to_end_of_day_only_competes_with_same_priority(self):
        user = mylogin(self)
        due_date = datetime.date.today() + datetime.timedelta(5)

        high_prio_task = Task.objects.create(
            name="High prio", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.CRITICAL,
        )
        low_prio_task = Task.objects.create(
            name="Low prio", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.MINOR,
        )

        self.client.post(
            reverse("task_move_to_end_of_day", kwargs={"pk": low_prio_task.id}),
            {"id": low_prio_task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        # Priority still dominates the ordering: the CRITICAL task stays first
        # even though the MINOR one was just "moved to the end".
        task_list = Task.get_task_plan("nextactions", None, None, None, user)
        ids_in_order = [task.id for task in task_list]
        self.assertEqual(ids_in_order, [high_prio_task.id, low_prio_task.id])

    def test_move_to_end_of_day_does_not_disturb_goal_position(self):
        """
        Regression test: day_position (used by move_to_end_of_day) and
        goal_position (used by the Goal drag-and-drop ordering) must be
        fully independent, since a task can belong to a goal *and* appear
        in the Next Actions list at the same time.
        """
        user = mylogin(self)
        goal = Goal.objects.create(name="Test Goal", user=user)
        due_date = datetime.date.today() + datetime.timedelta(5)

        goal_task1 = Task.objects.create(
            name="Goal Task 1", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.NORMAL,
            goal=goal, goal_position=1,
        )
        goal_task2 = Task.objects.create(
            name="Goal Task 2", user=user, tasklist=Task.NEXT_ACTION,
            due_date=due_date, priority=Task.NORMAL,
            goal=goal, goal_position=2,
        )

        self.client.post(
            reverse("task_move_to_end_of_day", kwargs={"pk": goal_task1.id}),
            {"id": goal_task1.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        goal_task1.refresh_from_db()
        goal_task2.refresh_from_db()

        # day_position moved goal_task1 after goal_task2 in the Next Actions list...
        self.assertGreater(goal_task1.day_position, goal_task2.day_position)

        # ...but its goal_position (its rank within the Goal's own task list)
        # is untouched, so the goal's drag-and-drop order is unaffected.
        self.assertEqual(goal_task1.goal_position, 1)
        self.assertEqual(goal_task2.goal_position, 2)
        self.assertEqual(
            list(goal.pending_tasks()), [goal_task1, goal_task2]
        )


class TaskListViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_no_tasks(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("task_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There are no tasks in this list.")

    def test_tasks_no_nextactions(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There are no tasks in this list.")

    def test_tasks_one_nextaction(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Example of next action",
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        Task.objects.create(
            name="Example of someday / maybe",
            tasklist=Task.SOMEDAY_MAYBE,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Example of next action>"],
            transform=repr,
        )
        self.assertContains(response, "+7")

    def test_tasks_no_somedaymaybe(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(
            reverse("task_list_tasklist", args=("somedaymaybe",))
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There are no tasks in this list.")

    def test_tasks_one_somedaymaybe(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Example of next action",
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        Task.objects.create(
            name="Example of someday/maybe",
            tasklist=Task.SOMEDAY_MAYBE,
            user=MyUser.objects.first(),
        )
        response = self.client.get(
            reverse("task_list_tasklist", args=("somedaymaybe",))
        )
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Example of someday/maybe>"],
            transform=repr,
        )

    def test_tasks_no_auth_nextaction(self):
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 302)

    def test_tasks_no_auth_nonexistant(self):
        response = self.client.get("/tasks/nonexistant/")
        self.assertEqual(response.status_code, 302)

    def test_list_with_one_task(self):
        user = mylogin(self)
        create_task(user, name="Paint the bedroom")
        response = self.client.get(reverse("task_list"))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Paint the bedroom>"],
            transform=repr,
        )

    def test_task_mark_done_not_repeat(self):
        self.client.login(username="testuser", password="testpassword")
        task = Task.objects.create(
            name="Testing AJAX task",
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        r = self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(response.context["task_list"], [])
        task = Task.objects.get(id=task.id)
        self.assertEqual(task.status, Task.DONE)

    def test_project_task_mark_done_next_updates_ready_datetime(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        project = Project.objects.create(
            name="Test Project 1",
            user=user,
        )

        task1 = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            project=project,
            user=user,
        )

        task2 = Task.objects.create(
            name="Project Task 2",
            tasklist=Task.NEXT_ACTION,
            project=project,
            user=user,
        )

        difference = (task2.ready_datetime - task1.ready_datetime).total_seconds()
        self.assertLess(difference, 1)

        time.sleep(1)

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task1.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        task1 = Task.objects.get(name="Project Task 1")
        task2 = Task.objects.get(name="Project Task 2")
        difference = (task2.ready_datetime - task1.ready_datetime).total_seconds()
        self.assertGreater(difference, 1)

    def test_task_mark_as_done_repeat_daily_wo_due_date_w_start_date(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        task = Task.objects.create(
            name="Testing AJAX task",
            repeat=Task.DAILY,
            repeat_from=Task.COMPLETION_DATE,
            start_date=datetime.date.today(),
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The new instance is shown even though it starts tomorrow.
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing AJAX task>"],
            transform=repr,
        )
        tasks_list = Task.objects.filter(
            name="Testing AJAX task", user=user, status=Task.PENDING
        )
        self.assertEqual(len(tasks_list), 1)
        task = tasks_list[0]
        self.assertEqual(task.status, Task.PENDING)
        self.assertEqual(task.start_date, datetime.date.today() + datetime.timedelta(1))

    def test_task_mark_as_done_repeat_daily_wo_due_date_w_start_date_future(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.first()

        task = Task.objects.create(
            name="Testing AJAX task",
            repeat=Task.DAILY,
            repeat_from=Task.COMPLETION_DATE,
            start_date=datetime.date.today() + datetime.timedelta(5),
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The new instance is shown even though it starts tomorrow.
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing AJAX task>"],
            transform=repr,
        )

        tasks_list = Task.objects.filter(
            name="Testing AJAX task", user=user, status=Task.PENDING
        )
        self.assertEqual(len(tasks_list), 1)
        task = tasks_list[0]
        self.assertEqual(task.status, Task.PENDING)
        self.assertEqual(task.start_date, datetime.date.today() + datetime.timedelta(1))

    def test_task_mark_as_done_repeat_daily_wo_due_date_w_start_date_today(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.first()

        task = Task.objects.create(
            name="Testing AJAX task",
            repeat=Task.DAILY,
            repeat_from=Task.COMPLETION_DATE,
            start_date=datetime.date.today(),
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The new instance is shown even though it starts tomorrow.
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing AJAX task>"],
            transform=repr,
        )

        tasks_list = Task.objects.filter(
            name="Testing AJAX task", user=user, status=Task.PENDING
        )
        self.assertEqual(len(tasks_list), 1)
        task = tasks_list[0]
        self.assertEqual(task.status, Task.PENDING)
        self.assertEqual(task.start_date, datetime.date.today() + datetime.timedelta(1))

    def test_task_mark_as_done_repeat_daily_wo_due_date_w_start_date_past(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.first()

        task = Task.objects.create(
            name="Testing AJAX task",
            repeat=Task.DAILY,
            repeat_from=Task.COMPLETION_DATE,
            start_date=datetime.date.today() - datetime.timedelta(5),
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The new instance is shown even though it starts tomorrow.
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing AJAX task>"],
            transform=repr,
        )

        tasks_list = Task.objects.filter(
            name="Testing AJAX task", user=user, status=Task.PENDING
        )
        self.assertEqual(len(tasks_list), 1)
        task = tasks_list[0]
        self.assertEqual(task.status, Task.PENDING)
        self.assertEqual(task.start_date, datetime.date.today() + datetime.timedelta(1))


    def test_task_start_date_past_appear(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Testing tasks in the past",
            start_date=datetime.date.today() - datetime.timedelta(1),
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing tasks in the past>"],
            transform=repr,
        )


    def test_task_start_date_today_appear(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Testing task with start_date today",
            start_date=datetime.date.today(),
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing task with start_date today>"],
            transform=repr,
        )

    def test_task_start_date_future_appears(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Testing tasks in the future",
            start_date=datetime.date.today() + datetime.timedelta(1),
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing tasks in the future>"],
            transform=repr,
        )

    def test_task_start_date_future_appears_after_tasks_due_before_it(self):
        user = mylogin(self)
        due_before_start = Task.objects.create(
            name="Due in 1 day",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        due_after_start = Task.objects.create(
            name="Due in 10 days",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=10),
        )
        future = Task.objects.create(
            name="Starts in 5 days",
            user=user,
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today() + datetime.timedelta(days=5),
            # Due date chosen so the database order alone would put this
            # task between the other two.
            due_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The task that starts in 5 days goes after both tasks that are
        # due/planned before its start date, and before nothing else
        # remains: it lands at the end of the dated group.
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(due_before_start), repr(due_after_start), repr(future)],
            transform=repr,
        )

    def test_task_start_date_today_time_future_appears(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Testing tasks starting later today",
            start_date=datetime.date.today(),
            start_time=datetime.datetime.now() + datetime.timedelta(minutes=10),
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing tasks starting later today>"],
            transform=repr,
        )

    def test_task_start_date_today_time_past_does_appear(self):
        self.client.login(username="testuser", password="testpassword")
        Task.objects.create(
            name="Testing tasks in the past",
            start_date=datetime.date.today(),
            start_time=datetime.datetime.now() - datetime.timedelta(hours=1),
            tasklist=Task.NEXT_ACTION,
            user=MyUser.objects.first(),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Testing tasks in the past>"],
            transform=repr,
        )

    def test_blocked_task_shown_after_its_blocker(self):
        user = mylogin(self)
        blocker = Task.objects.create(
            name="Blocker",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        blocked = Task.objects.create(
            name="Blocked",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.BLOCKED,
            blocked_by=blocker,
            # More urgent than its blocker, but it cannot be done first.
            due_date=datetime.date.today() - datetime.timedelta(days=1),
        )
        other = Task.objects.create(
            name="Other",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The blocked task is shown right after its blocker, even
        # though its own due date is earlier.
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(blocker), repr(blocked), repr(other)],
            transform=repr,
        )

    def test_blocked_chain_shown_in_chain_order(self):
        user = mylogin(self)
        task1 = Task.objects.create(
            name="First",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        task2 = Task.objects.create(
            name="Second",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.BLOCKED,
            blocked_by=task1,
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        task3 = Task.objects.create(
            name="Third",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.BLOCKED,
            blocked_by=task2,
            # Overdue, so the database order alone would put it first.
            due_date=datetime.date.today() - datetime.timedelta(days=1),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(task1), repr(task2), repr(task3)],
            transform=repr,
        )

    def test_blocked_task_whose_blocker_is_not_in_the_list_keeps_its_position(self):
        user = mylogin(self)
        Task.objects.create(
            name="In another list",
            user=user,
            tasklist=Task.SOMEDAY_MAYBE,
        )
        blocked = Task.objects.create(
            name="Blocked by a someday/maybe task",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.BLOCKED,
            blocked_by=Task.objects.get(name="In another list"),
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        other = Task.objects.create(
            name="Other",
            user=user,
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=2),
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # Without its blocker in the list, the blocked task keeps the
        # position its due date gives it.
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(blocked), repr(other)],
            transform=repr,
        )

    def test_task_reorder_handle_exists(self):
        user = mylogin(self)
        project = create_project(user)
        task1 = create_task(user=user, project=project)
        task2 = create_task(user=user, project=project)
        task3 = create_task(user=user, project=project)
        task4 = create_task(user=user, project=project)
        task5 = create_task(user=user, project=project)


    def test_project_task_start_date_future_shown_wo_end_date(self):
        user = mylogin(self)
        project = create_project(user)
        task1 = Task.objects.create(
            name="Testing task 1",
            start_date=datetime.date.today() + datetime.timedelta(5),
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=1,
            user=user,
        )
        Task.objects.create(
            name="Testing task 2",
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=2,
            user=user,
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        # The project's first task is shown even though it has not
        # started yet; the rest of the project waits for its turn.
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(task1)],
            transform=repr,
        )

    def test_project_task_start_date_future_shown_w_due_date(self):
        user = mylogin(self)
        project = create_project(user)
        task1 = Task.objects.create(
            name="Testing task 1",
            start_date=datetime.date.today() + datetime.timedelta(5),
            due_date=datetime.date.today() + datetime.timedelta(15),
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=1,
            user=user,
        )
        Task.objects.create(
            name="Testing task 2",
            tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(15),
            project=project,
            project_order=2,
            user=user,
        )
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(task1)],
            transform=repr,
        )

    def test_tasks_in_context(self):
        user = mylogin(self)
        context = create_context(user)
        task1 = Task.objects.create(
            name="Pending Task",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            user=user,
        )
        task1.contexts.add(context)
        task2 = Task.objects.create(
            name="Task that is done",
            tasklist=Task.NEXT_ACTION,
            status=Task.DONE,
            user=user,
        )
        task2.contexts.add(context)
        response = self.client.get(reverse("context_detail", args=(context.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending Task")
        self.assertNotContains(response, "Task that is done")

    def test_show_all_pending_tasks_in_all_tasks(self):
        user = mylogin(self)

        task1 = Task.objects.create(
            name="Pending Task",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            user=user,
        )

        task2 = Task.objects.create(
            name="Task that is done",
            tasklist=Task.NEXT_ACTION,
            status=Task.DONE,
            user=user,
        )

        task4 = Task.objects.create(
            name="Task in the future",
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today() + datetime.timedelta(5),
            status=Task.PENDING,
            user=user,
        )

        task4 = Task.objects.create(
            name="Task in context",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            user=user,
        )

        project = Project.objects.create(
            name="Test project 1",
            user=user,
        )

        task5 = Task.objects.create(
            name="First task in project",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=user,
        )

        task6 = Task.objects.create(
            name="Second task in project",
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            project=project,
            user=user,
        )

        response = self.client.get(reverse("task_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending Task")
        self.assertContains(response, "Task in the future")
        self.assertNotContains(response, "Task that is done")
        self.assertContains(response, "Task in context")
        self.assertContains(response, "First task in project")
        self.assertContains(response, "Second task in project")

    def test_tasks_correct_order(self):
        self.client.login(username="testuser", password="testpassword")

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task1",
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.NORMAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task2",
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.NORMAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Task1>", "<Task: Task2>"],
            transform=repr,
        )


    def test_tasks_correct_order_dif_priority(self):
        self.client.login(username="testuser", password="testpassword")

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task1",
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.NORMAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task2",
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.CRITICAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Task2>", "<Task: Task1>"],
            transform=repr,
        )


    def test_tasks_correct_order_priority_over_date_when_overdue(self):
        """ Task1 has due date today, but priority commitment,
            Task2 has due date yesterday, but priority normal.
            Task1 should be above Task2 in nextactions """

        self.client.login(username="testuser", password="testpassword")

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task1",
                "due_date": datetime.date.today() - datetime.timedelta(days=2),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.NORMAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        self.client.post(
            reverse("task_add"),
            {
                "name": "Task2",
                "due_date": datetime.date.today() - datetime.timedelta(days=1),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.CRITICAL,
                "tasklist": Task.NEXT_ACTION,
            },
        )

        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            ["<Task: Task2>", "<Task: Task1>"],
            transform=repr,
        )


class TestSaveNewOrdering(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_nextactions_show_first_task_from_by_order_from_project(self):
        user = mylogin(self)

        project = Project.objects.create(
            name="Test Project",
            user=user,
        )

        task1 = Task.objects.create(
            name="First Task",
            repeat=Task.NO,
            repeat_from=Task.COMPLETION_DATE,
            priority=Task.CRITICAL,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=2,
            user=user,
        )

        task2 = Task.objects.create(
            name="Second Task",
            repeat=Task.NO,
            repeat_from=Task.COMPLETION_DATE,
            priority=Task.CRITICAL,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            project=project,
            project_order=1,
            user=user,
        )

        task1.project_order = 2
        task1.save()
        task2.project_order = 1
        task2.save()

        self.assertEqual(task1.project_order, 2)
        self.assertEqual(task2.project_order, 1)
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["task_list"],
            [repr(task2)],
            transform=repr,
        )

class TestSaveNewOrderingGoal(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username="testuser", password="testpassword")
        self.client.login(username="testuser", password="testpassword")
        self.goal = Goal.objects.create(name="Test Goal", user=self.user)
        # Create 3 tasks for this goal
        self.task1 = Task.objects.create(name="Task 1", goal=self.goal, user=self.user, goal_position=1)
        self.task2 = Task.objects.create(name="Task 2", goal=self.goal, user=self.user, goal_position=2)
        self.task3 = Task.objects.create(name="Task 3", goal=self.goal, user=self.user, goal_position=3)

    def test_save_new_ordering_goal(self):
        # New order: task3, task1, task2
        new_order = f"{self.task3.id},{self.task1.id},{self.task2.id}"
        response = self.client.post(
            reverse("save_task_ordering_goal"),
            {"ordering": new_order}
        )
        # Should redirect to the goal's detail page
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, self.goal.get_absolute_url())

        # Refresh from DB and check new positions
        self.task1.refresh_from_db()
        self.task2.refresh_from_db()
        self.task3.refresh_from_db()
        self.assertEqual(self.task3.goal_position, 1)
        self.assertEqual(self.task1.goal_position, 2)
        self.assertEqual(self.task2.goal_position, 3)


class TaskUpdateTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_task_update_success(self):
        """Test successful task update"""
        user = mylogin(self)

        task = Task.objects.create(
            name="Some Task",
            repeat=Task.NO,
            repeat_from=Task.COMPLETION_DATE,
            priority=Task.CRITICAL,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        response = self.client.post(
            reverse("task_update", kwargs={"pk": task.id}),
            {
                "name": "Pending Task",
                "repeat": "0",
                "repeat_from": "0",
                "priority": "0",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        # self.assertEqual(response.context['form'].errors, [])
        self.assertEqual(response.status_code, 302)

        task.refresh_from_db()
        self.assertEqual(task.name, "Pending Task")

    def test_task_update_task_with_blocking(self):
        user = mylogin(self)

        task = Task.objects.create(
            name="Paint the bedroom",
            repeat=Task.NO,
            repeat_from=Task.COMPLETION_DATE,
            priority=Task.CRITICAL,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        response = self.client.post(
            reverse("task_update", kwargs={"pk": task.id}),
            {
                "name": "Buy paint -> Paint the bedroom",
                "repeat": "0",
                "repeat_from": "0",
                "priority": "0",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        task1 = Task.objects.get(name="Buy paint")
        self.assertEqual(task1.status, Task.PENDING)
        task2 = Task.objects.get(name="Paint the bedroom")
        self.assertEqual(task2.status, Task.BLOCKED)
        self.assertEqual(task2.blocked_by, task1)

    def test_task_update_same_tasks_num(self):
        """Test same tasks num after update"""
        user = mylogin(self)

        task = Task.objects.create(
            name="Some Task",
            repeat=Task.NO,
            repeat_from=Task.COMPLETION_DATE,
            priority=Task.CRITICAL,
            status=Task.PENDING,
            tasklist=Task.NEXT_ACTION,
            user=user,
        )

        before_tasks_num = Task.objects.count()

        response = self.client.post(
            reverse("task_update", kwargs={"pk": task.id}),
            {
                "name": "Pending Task",
                "repeat": "0",
                "repeat_from": "0",
                "priority": "0",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        task.refresh_from_db()

        after_tasks_num = Task.objects.count()

        self.assertEqual(before_tasks_num, after_tasks_num)


# class TestTaskUpdateSelenium(StaticLiveServerTestCase):
#     def setUp(self):
#         MyUser.objects.create_user(
#             username="testuser",
#             password="testpassword",
#         )

#     def test_same_tasks_num_after_update(self):
#         user = mylogin(self)

#         service = Service(ChromeDriverManager().install())
#         selenium = webdriver.Chrome(service=service)
#         selenium.get("{0}/accounts/login".format(self.live_server_url))
#         username_field = selenium.find_element(By.ID, "id_username")
#         password_field = selenium.find_element(By.ID, "id_password")
#         submit_button = selenium.find_element(By.ID, "submit_button")

#         current_url = selenium.current_url

#         username_field.send_keys("testuser")
#         password_field.send_keys("testpassword")
#         submit_button.send_keys(Keys.RETURN)

#         WebDriverWait(selenium, 15).until(EC.url_changes(current_url))

#         task = Task.objects.create(
#             name="Some Task",
#             repeat=Task.NO,
#             repeat_from=Task.COMPLETION_DATE,
#             priority=Task.CRITICAL,
#             status=Task.PENDING,
#             tasklist=Task.NEXT_ACTION,
#             user=user,
#         )

#         before_tasks_num = Task.objects.count()

#         selenium.get("{0}/tasks/{1}/edit/".format(self.live_server_url, task.id))
#         name_field = selenium.find_element(By.ID, "id_name")
#         submit_button = selenium.find_element(By.ID, "submit_button")

#         current_url = selenium.current_url

#         name_field.send_keys("Modified task name")
#         submit_button.send_keys(Keys.RETURN)

#         WebDriverWait(selenium, 15).until(EC.url_changes(current_url))

#         after_tasks_num = Task.objects.count()

#         self.assertEqual(before_tasks_num, after_tasks_num)


class TaskDeleteTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_task_delete_success(self):
        user = mylogin(self)
        task = create_task(user, name="Task to Update")
        url = reverse("task_detail", args=(task.id,))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, task.name)

        url = reverse("task_delete", args=(task.id,))
        response = self.client.post(url)

        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse("task_list_tasklist", args=("nextactions",)))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(response.context["task_list"], [])


class TaskNewFormTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_task_form(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("task_add"))
        self.assertContains(response, '<input type="date" name="start_date"')
        self.assertContains(response, '<input type="time" name="start_time"')
        self.assertContains(response, '<input type="date" name="due_date"')
        self.assertContains(response, '<input type="time" name="due_time"')
        self.assertContains(response, '<select name="project"')


class TaskDetailViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_task_detail(self):
        user = mylogin(self)
        task = create_task(user)
        url = reverse("task_detail", args=(task.id,))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, task.name)
        self.assertContains(response, 'task-timer-cell')
        self.assertContains(response, 'Total logged time')

    def test_task_detail_done_hides_timer_widget(self):
        user = mylogin(self)
        task = create_task(user)
        task.status = Task.DONE
        task.save(update_fields=['status'])
        response = self.client.get(reverse("task_detail", args=(task.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'task-timer-cell')

    def test_task_detail_shows_mark_done_for_pending(self):
        user = mylogin(self)
        task = create_task(user)
        response = self.client.get(reverse("task_detail", args=(task.id,)))
        self.assertContains(response, 'task_detail_mark_done')
        self.assertContains(response, 'Mark as done')

    def test_task_detail_hides_mark_done_when_done(self):
        user = mylogin(self)
        task = create_task(user)
        task.status = Task.DONE
        task.save(update_fields=['status'])
        response = self.client.get(reverse("task_detail", args=(task.id,)))
        self.assertNotContains(response, 'task_detail_mark_done')

    def test_task_detail_404(self):
        user = mylogin(self)
        task = create_task(user)
        url = reverse("task_detail", args=(777,))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)


class TaskCreateViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_task_create_view_get(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("task_add"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<select name="tasklist"')

    def test_task_create_view_post(self):
        self.client.login(username="testuser", password="testpassword")

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
                #'user':MyUser.objects.get(username="testuser"),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(
            response,
            reverse(
                "task_list_tasklist",
                kwargs={
                    "tasklist_slug": "nextactions",
                },
            ),
            target_status_code=200,
        )
        self.assertEqual(Task.objects.last().name, "Paint the bedroom")

    def test_task_create_submit_and_open_redirects_to_detail(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Detail redirect task",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "",
                "tasklist": Task.NEXT_ACTION,
                "submit_action": "open",
            },
        )
        self.assertEqual(response.status_code, 302)
        task = Task.objects.get(name="Detail redirect task")
        self.assertRedirects(
            response,
            reverse("task_detail", kwargs={"pk": task.pk}),
            target_status_code=200,
        )

    def test_task_create_view_with_next(self):
        """ Test that if a next field is passed with the form, after the creation of the task the user is redirected to the path passed in next."""
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        project = Project.objects.create(
            name="Test Project 1",
            user=user,
        )

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
                "next": "/projects/{0}/".format(project.id),
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(
            response,
            reverse("project_detail", kwargs={"pk": project.id}),
            target_status_code=200,
        )

    def test_task_create_view_context_next(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("task_add") + "?next=/some/next/url/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("next", response.context)
        self.assertEqual(response.context["next"], "/some/next/url/")

    def test_task_create_with_block(self):
        self.client.login(username="testuser", password="testpassword")

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom -> Make your bed",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        task1 = Task.objects.get(name="Paint the bedroom")
        self.assertEqual(task1.status, Task.PENDING)
        task2 = Task.objects.get(name="Make your bed")
        self.assertEqual(task2.status, Task.BLOCKED)
        self.assertEqual(task2.blocked_by, task1)

    def test_task_create_with_two_blocks(self):
        self.client.login(username="testuser", password="testpassword")

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom -> Make your bed -> Go for a walk",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        task1 = Task.objects.get(name="Paint the bedroom")
        self.assertEqual(task1.status, Task.PENDING)
        task2 = Task.objects.get(name="Make your bed")
        self.assertEqual(task2.status, Task.BLOCKED)
        self.assertEqual(task2.blocked_by, task1)
        task3 = Task.objects.get(name="Go for a walk")
        self.assertEqual(task2.status, Task.BLOCKED)
        self.assertEqual(task3.blocked_by, task2)

    def test_task_create_project_and_two_tasks(self):
        self.client.login(username="testuser", password="testpassword")

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom => Make your bed => Go for a walk",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        project = Project.objects.get(name="Paint the bedroom")
        self.assertEqual(project.status, Project.OPEN)
        task1 = Task.objects.get(name="Make your bed")
        self.assertEqual(task1.status, Task.PENDING)
        self.assertEqual(task1.project, project)
        self.assertEqual(task1.blocked_by, None)
        task2 = Task.objects.get(name="Go for a walk")
        self.assertEqual(task2.status, Task.PENDING)
        self.assertEqual(task1.project, project)
        self.assertEqual(task2.blocked_by, None)

    def test_task_create_two_tasks(self):
        self.client.login(username="testuser", password="testpassword")

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom | Make your bed",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
            },
        )

        task1 = Task.objects.get(name="Paint the bedroom")
        self.assertEqual(task1.status, Task.PENDING)
        self.assertEqual(task1.blocked_by, None)
        task2 = Task.objects.get(name="Make your bed")
        self.assertEqual(task2.status, Task.PENDING)
        self.assertEqual(task2.blocked_by, None)

    def test_task_create_form_shows_only_user_contexts(self):
        user1 = MyUser.objects.create_user(
            username="testuser1",
            password="testpassword",
        )

        user2 = MyUser.objects.create_user(
            username="testuser2",
            password="testpassword",
        )

        context1 = Context.objects.create(
            name="Context 1",
            user=user1,
        )

        context2 = Context.objects.create(
            name="Context 2",
            user=user2,
        )

        task1 = Task.objects.create(
            name="Task 1",
            tasklist=Task.NEXT_ACTION,
            user=user1,
        )
        task1.contexts.add(context1)

        task2 = Task.objects.create(
            name="Task 2",
            tasklist=Task.NEXT_ACTION,
            user=user2,
        )
        task2.contexts.add(context2)

        self.client.login(username="testuser1", password="testpassword")
        response = self.client.get(reverse("task_add"))
        self.assertEqual(response.status_code, 200)
        # Contexts use Select2/DAL: options are not embedded in HTML; assert on the form queryset.
        form = response.context["form"]
        ctx_qs = form.fields["contexts"].queryset
        self.assertIn(context1, ctx_qs)
        self.assertNotIn(context2, ctx_qs)

    def test_task_create_username_cannot_come_from_user(self):
        self.client.login(username="testuser", password="testpassword")

        self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
                "user": 66,
            },
        )
        self.assertEqual(Task.objects.last().name, "Paint the bedroom")
        self.assertNotEqual(Task.objects.last().user.id, 66)

    def test_task_create_nothing_if_unauthenticated(self):
        self.client.post(
            reverse("task_add"),
            {
                "name": "Paint the bedroom",
                "start_date": datetime.date.today(),
                "start_time": datetime.datetime.now().time(),
                "due_date": datetime.date.today() + datetime.timedelta(days=1),
                "due_time": datetime.datetime.now().time(),
                "repeat": Task.NO,
                "repeat_from": Task.DUE_DATE,
                "length": 15,
                "priority": Task.BLOCKER,
                "note": "This is a test task",
                "tasklist": Task.NEXT_ACTION,
            },
        )
        self.assertEqual(Task.objects.last(), None)

    def test_task_create_ready_datetime_equal_creation_datetime(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        project = Project.objects.create(
            name="Test Project 1",
            user=user,
        )

        task = Task.objects.create(
            name="Project Task 1",
            tasklist=Task.NEXT_ACTION,
            project=project,
            user=user,
        )

        task = Task.objects.get(name="Project Task 1")

        difference = (task.ready_datetime - task.creation_datetime).total_seconds()
        self.assertLess(difference, 1)

    def test_task_create_view_form_kwargs(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(
            reverse("task_add") + "?context_id=42&project_id=99&folder_id=7&goal_id=5"
        )
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertEqual(form.user.username, "testuser")
        self.assertEqual(form.context_id, "42")
        self.assertEqual(form.project_id, "99")
        self.assertEqual(form.folder_id, "7")
        self.assertEqual(form.goal_id, "5")

    @time_machine.travel(datetime.date(2025, 9, 28))
    def test_task_create_repeat_w_goal_holiday_and_due_date(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        HolidayPeriod.objects.create(
            name="Holiday Period 1",
            start_date=datetime.date(2025, 10, 9),
            end_date=datetime.date(2025, 10, 9),
            user=user,
        )

        goal1 = Goal.objects.create(
            name="Goal 1",
            user=user,
            due_date=datetime.date(2025, 10, 12),
        )

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Write 1000 words",
                "tasklist": Task.NEXT_ACTION,
                "priority": Task.NORMAL,
                "repeat": Task.EVERY_OTHER_DAY,
                "repeat_from": Task.DUE_DATE,
                "length": 1,
                "user": user.id,
                "goal": goal1.id,
            },
        )

        self.assertEqual(response.status_code, 302)
        tasks = Task.objects.filter(goal=goal1).order_by('goal_position')
        self.assertEqual(len(tasks), 5)
        self.assertEqual(tasks[0].due_date, datetime.date(2025, 9, 29))
        self.assertEqual(tasks[1].due_date, datetime.date(2025, 10, 1))
        self.assertEqual(tasks[2].due_date, datetime.date(2025, 10, 3))
        self.assertEqual(tasks[3].due_date, datetime.date(2025, 10, 6))
        self.assertEqual(tasks[4].due_date, datetime.date(2025, 10, 8))


    @time_machine.travel(datetime.date(2025, 9, 28))
    def test_task_create_repeat_w_goal_and_due_date(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        goal1 = Goal.objects.create(
            name="Goal 1",
            user=user,
            due_date=datetime.date(2025, 10, 12),
        )

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Write 1000 words",
                "tasklist": Task.NEXT_ACTION,
                "priority": Task.NORMAL,
                "repeat": Task.EVERY_OTHER_DAY,
                "repeat_from": Task.DUE_DATE,
                "length": 1,
                "user": user.id,
                "goal": goal1.id,
            },
        )

        self.assertEqual(response.status_code, 302)
        tasks = Task.objects.filter(goal=goal1).order_by('goal_position')
        self.assertEqual(len(tasks), 6)
        self.assertEqual(tasks[0].due_date, datetime.date(2025, 9, 29))
        self.assertEqual(tasks[1].due_date, datetime.date(2025, 10, 1))
        self.assertEqual(tasks[2].due_date, datetime.date(2025, 10, 3))
        self.assertEqual(tasks[3].due_date, datetime.date(2025, 10, 6))
        self.assertEqual(tasks[4].due_date, datetime.date(2025, 10, 8))
        self.assertEqual(tasks[5].due_date, datetime.date(2025, 10, 10))


    @time_machine.travel(datetime.date(2025, 9, 28))
    def test_task_create_repeat_w_goal_and_due_date_end_year(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        goal1 = Goal.objects.create(
            name="Goal 1",
            user=user,
            due_date=datetime.date(2025, 12, 31),
        )

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Write 1000 words",
                "tasklist": Task.NEXT_ACTION,
                "priority": Task.NORMAL,
                "repeat": Task.DAILYBD,
                "repeat_from": Task.DUE_DATE,
                "length": 1,
                "user": user.id,
                "goal": goal1.id,
            },
        )

        self.assertEqual(response.status_code, 302)
        tasks = Task.objects.filter(goal=goal1).order_by('goal_position')
        self.assertEqual(len(tasks), 65)
        self.assertLessEqual(tasks.last().due_date, datetime.date(2025, 12, 31))


    @time_machine.travel(datetime.date(2025, 9, 29))
    def test_mark_task_as_done_should_not_move_tasks_to_today(self):
        self.client.login(username="testuser", password="testpassword")
        user = MyUser.objects.get(username="testuser")

        goal1 = Goal.objects.create(
            name="Goal 1",
            user=user,
            due_date=datetime.date(2025, 10, 13),
        )

        response = self.client.post(
            reverse("task_add"),
            {
                "name": "Write 1000 words",
                "tasklist": Task.NEXT_ACTION,
                "priority": Task.NORMAL,
                "repeat": Task.EVERY_OTHER_DAY,
                "repeat_from": Task.DUE_DATE,
                "length": 1,
                "user": user.id,
                "goal": goal1.id,
            },
        )

        self.assertEqual(response.status_code, 302)
        tasks = Task.objects.filter(goal=goal1).order_by('goal_position')
        self.assertEqual(len(tasks), 6)
        self.assertEqual(tasks[0].due_date, datetime.date(2025, 9, 30))
        self.assertEqual(tasks[1].due_date, datetime.date(2025, 10, 2))
        self.assertEqual(tasks[2].due_date, datetime.date(2025, 10, 6))
        self.assertEqual(tasks[3].due_date, datetime.date(2025, 10, 8))
        self.assertEqual(tasks[4].due_date, datetime.date(2025, 10, 10))
        self.assertEqual(tasks[5].due_date, datetime.date(2025, 10, 13))

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": tasks[0].id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        tasks = Task.objects.filter(goal=goal1).order_by('goal_position')
        self.assertEqual(len(tasks), 6)
        self.assertEqual(tasks[0].due_date, datetime.date(2025, 9, 30))
        self.assertEqual(tasks[1].due_date, datetime.date(2025, 10, 2))
        self.assertEqual(tasks[2].due_date, datetime.date(2025, 10, 6))
        self.assertEqual(tasks[3].due_date, datetime.date(2025, 10, 8))
        self.assertEqual(tasks[4].due_date, datetime.date(2025, 10, 10))
        self.assertEqual(tasks[5].due_date, datetime.date(2025, 10, 13))

class ProjectListViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_no_projects(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("project_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There are no projects.")

    def test_list_with_one_project(self):
        user = mylogin(self)
        create_project(user, name="Run a marathon")
        response = self.client.get(reverse("project_list"))
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(
            response.context["project_list"],
            ["<Project: Run a marathon>"],
            transform=repr,
        )


class ProjectDetailViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_when_project_task_done_does_not_appear(self):
        self.client.login(username="testuser", password="testpassword")

        project = Project.objects.create(
            name="Test project 1",
            user=MyUser.objects.last(),
        )

        task = Task.objects.create(
            name="Paint the bedroom",
            tasklist=Task.NEXT_ACTION,
            project=project,
            user=MyUser.objects.last(),
        )

        response = self.client.get(reverse("project_detail", args=(project.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Paint the bedroom")

        self.client.post(
            reverse("task_mark_as_done"),
            {"id": task.id, "value": "1"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        response = self.client.get(reverse("project_detail", args=(project.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Paint the bedroom")


# class TestTaskListSelenium(StaticLiveServerTestCase):
#     def setUp(self):
#         MyUser.objects.create_user(
#             username="testuser",
#             password="testpassword",
#         )

#     def test_new_task_button_to_new_form(self):
#         user = mylogin(self)

#         task1 = Task.objects.create(
#             name="Task 1",
#             user=user,
#         )

#         selenium = webdriver.Chrome()
#         selenium.get("{0}/accounts/login".format(self.live_server_url))
#         username_field = selenium.find_element(By.ID, "id_username")
#         password_field = selenium.find_element(By.ID, "id_password")
#         submit_button = selenium.find_element(By.ID, "submit_button")

#         current_url = selenium.current_url

#         username_field.send_keys("testuser")
#         password_field.send_keys("testpassword")
#         submit_button.send_keys(Keys.RETURN)

#         WebDriverWait(selenium, 15).until(EC.url_changes(current_url))

#         task = Task.objects.create(
#             name="Task 1",
#             tasklist=Task.NEXT_ACTION,
#             priority=Task.BLOCKER,
#             user=MyUser.objects.last(),
#         )

#         task = Task.objects.create(
#             name="Task 2",
#             tasklist=Task.NEXT_ACTION,
#             priority=Task.BLOCKER,
#             user=MyUser.objects.last(),
#         )

#         selenium.get("{0}/tasks".format(self.live_server_url))

#         current_url = selenium.current_url
#         submit_button = selenium.find_element(By.ID, "new_task_button")
#         submit_button.click()

#         WebDriverWait(selenium, 15).until(EC.url_changes(current_url))
#         assert '<form action=""' in selenium.page_source


# class TestProjectDetail(StaticLiveServerTestCase):
#     def setUp(self):
#         MyUser.objects.create_user(
#             username="testuser",
#             password="testpassword",
#         )

#     def test_mark_task_as_done(self):
#         user = mylogin(self)

#         project = Project.objects.create(
#             name="Project 1",
#             user=user,
#         )

#         task1 = Task.objects.create(
#             name="Task 1",
#             project=project,
#             user=user,
#         )

#         task2 = Task.objects.create(
#             name="Task 2",
#             project=project,
#             user=user,
#         )

#         response = self.client.get(reverse("project_detail", args=(project.id,)))
#         self.assertEqual(response.status_code, 200)
#         self.assertContains(response, 'id="tasks_row_{0}"'.format(task1.id))
#         self.assertContains(response, 'id="tasks_row_{0}"'.format(task2.id))

#         selenium = webdriver.Chrome()
#         selenium.get("{0}/accounts/login".format(self.live_server_url))
#         username_field = selenium.find_element(By.ID, "id_username")
#         password_field = selenium.find_element(By.ID, "id_password")
#         submit_button = selenium.find_element(By.ID, "submit_button")

#         current_url = selenium.current_url

#         username_field.send_keys("testuser")
#         password_field.send_keys("testpassword")
#         submit_button.send_keys(Keys.RETURN)

#         WebDriverWait(selenium, 15).until(EC.url_changes(current_url))

#         selenium.get("{0}/projects/{1}".format(self.live_server_url, project.id))
#         assert "Task 2" in selenium.page_source

#         trs = selenium.find_elements(By.XPATH, "//tbody/tr")
#         self.assertEqual(len(trs), 2)

#         task2_checkbox = selenium.find_element(By.ID, "checkbox_{0}".format(task2.id))
#         task2_checkbox.click()
#         wait_for_ajax(selenium)

#         trs = selenium.find_elements(By.XPATH, "//tbody/tr")
#         assert "Task 2" not in selenium.page_source
#         self.assertEqual(len(trs), 1)


class TestContextViews(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_context_create_view(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("context_add"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/context_form.html")

    def test_context_list_view(self):
        self.client.login(username="testuser", password="testpassword")
        response = self.client.get(reverse("context_list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/context_list.html")

    def test_context_detail_view(self):
        self.client.login(username="testuser", password="testpassword")
        context = Context.objects.create(
            name="home",
            user=MyUser.objects.last(),
        )
        response = self.client.get(reverse("context_detail", args=(context.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "tasks/context_detail.html")
        self.assertContains(response, "home")

    def test_context_detail_view_one_task(self):
        self.client.login(username="testuser", password="testpassword")
        context = Context.objects.create(
            name="home",
            user=MyUser.objects.last(),
        )
        task = Task.objects.create(
            name="Test Task 1",
            user=MyUser.objects.last(),
        )
        task.contexts.add(context)
        response = self.client.get(reverse("context_detail", args=(context.id,)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Task 1")


class GoalCreateTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')

    def test_create_goal(self):
        response = self.client.post(reverse('goal_add'), {'name': 'Test Goal', 'status': Goal.OPEN})
        self.assertEqual(response.status_code, 302)  # Redirect after successful creation
        self.assertEqual(Goal.objects.count(), 1)
        self.assertEqual(Goal.objects.first().name, 'Test Goal')
        self.assertEqual(Goal.objects.first().user, self.user)

class GoalDetailTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.goal = Goal.objects.create(name='Test Goal', user=self.user)

    def test_goal_detail_view(self):
        response = self.client.get(reverse('goal_detail', args=[self.goal.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.goal.name)

    def test_goal_detail_shows_nextactions_position(self):
        task1 = Task.objects.create(
            name='Blocker Task', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )
        task2 = Task.objects.create(
            name='Blocked Task', goal=self.goal, status=Task.BLOCKED,
            blocked_by=task1, tasklist=Task.NEXT_ACTION, goal_position=2,
            user=self.user,
        )
        response = self.client.get(reverse('goal_detail', args=[self.goal.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'NA position')
        tasks = {t.pk: t for t in response.context['task_list']}
        self.assertEqual(tasks[task1.pk].nextactions_position, 1)
        # Blocked tasks are shown in the next actions list too, right
        # after their blocker.
        self.assertEqual(tasks[task2.pk].nextactions_position, 2)

    def test_goal_detail_shows_blocked_tasks_and_blocker(self):
        task1 = Task.objects.create(
            name='Blocker Task', goal=self.goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )
        task2 = Task.objects.create(
            name='Blocked Task', goal=self.goal, status=Task.BLOCKED,
            blocked_by=task1, tasklist=Task.NEXT_ACTION, goal_position=2,
            user=self.user,
        )
        response = self.client.get(reverse('goal_detail', args=[self.goal.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Blocker Task')
        self.assertContains(response, 'Blocked Task')
        self.assertContains(response, task1.get_absolute_url())

class GoalListTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        Goal.objects.create(name='Test Goal', user=self.user)

    def test_goal_list_view(self):
        response = self.client.get(reverse('goal_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Test Goal')

    def test_goal_list_shows_due_date_task_count_and_early_nextactions_position(self):
        goal = Goal.objects.get(name='Test Goal')
        goal.due_date = datetime.date(2026, 12, 31)
        goal.save()
        task1 = Task.objects.create(
            name='First Task', goal=goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=1, user=self.user,
        )
        Task.objects.create(
            name='Second Task', goal=goal, status=Task.PENDING,
            tasklist=Task.NEXT_ACTION, goal_position=2, user=self.user,
        )
        response = self.client.get(reverse('goal_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dec. 31, 2026')
        self.assertContains(response, 'Early NA position')
        goals = {g.pk: g for g in response.context['goal_list']}
        self.assertEqual(goals[goal.pk].early_nextactions_position, 1)

class GoalUpdateTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.goal = Goal.objects.create(name='Test Goal', user=self.user)

    def test_update_goal(self):
        response = self.client.post(reverse('goal_update', args=[self.goal.id]), {'name': 'Updated Goal', 'status': Goal.OPEN})
        self.assertEqual(response.status_code, 302)  # Redirect after successful update
        self.goal.refresh_from_db()
        self.assertEqual(self.goal.name, 'Updated Goal')

class GoalDeleteTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.goal = Goal.objects.create(name='Test Goal', user=self.user)

    def test_delete_goal(self):
        response = self.client.post(reverse('goal_delete', args=[self.goal.id]))
        self.assertEqual(response.status_code, 302)  # Redirect after successful delete
        self.assertEqual(Goal.objects.count(), 0)


class GoalMassEditTasksTest(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.goal = Goal.objects.create(name='Test Goal', user=self.user)
        self.t1 = Task.objects.create(
            name='Task 1', user=self.user, goal=self.goal,
            tasklist=Task.NEXT_ACTION, status=Task.PENDING, priority=Task.NORMAL,
        )
        self.t2 = Task.objects.create(
            name='Task 2', user=self.user, goal=self.goal,
            tasklist=Task.NEXT_ACTION, status=Task.PENDING, priority=Task.NORMAL,
        )

    def test_mass_edit_sets_priority_on_all_tasks(self):
        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'priority': str(Task.CRITICAL)},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertEqual(self.t1.priority, Task.CRITICAL)
        self.assertEqual(self.t2.priority, Task.CRITICAL)

    def test_mass_edit_no_change_leaves_priority_untouched(self):
        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'priority': ''},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.priority, Task.NORMAL)

    def test_mass_edit_clear_due_date_clears_all_tasks(self):
        self.t1.due_date = datetime.date.today()
        self.t1.due_time = datetime.time(10, 0)
        self.t1.save()
        self.t2.due_date = datetime.date.today()
        self.t2.due_time = datetime.time(11, 0)
        self.t2.save()

        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'clear_due_date': 'on'},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertIsNone(self.t1.due_date)
        self.assertIsNone(self.t1.due_time)
        self.assertIsNone(self.t2.due_date)
        self.assertIsNone(self.t2.due_time)

    def test_mass_edit_clear_due_date_takes_precedence_over_due_date(self):
        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'clear_due_date': 'on', 'due_date': '2030-01-01'},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.assertIsNone(self.t1.due_date)

    def test_mass_edit_chain_blocked_by_previous(self):
        self.t1.goal_position = 1
        self.t1.save()
        self.t2.goal_position = 2
        self.t2.save()

        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'chain_blocked_by_previous': 'on'},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertIsNone(self.t1.blocked_by)
        self.assertEqual(self.t1.status, Task.PENDING)
        self.assertEqual(self.t2.blocked_by, self.t1)
        self.assertEqual(self.t2.status, Task.BLOCKED)

    def test_mass_edit_chain_blocked_by_previous_combined_with_other_field(self):
        self.t1.goal_position = 1
        self.t1.save()
        self.t2.goal_position = 2
        self.t2.save()

        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'priority': str(Task.CRITICAL), 'chain_blocked_by_previous': 'on'},
        )
        self.assertEqual(response.status_code, 302)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertEqual(self.t1.priority, Task.CRITICAL)
        self.assertEqual(self.t2.priority, Task.CRITICAL)
        self.assertIsNone(self.t1.blocked_by)
        self.assertEqual(self.t2.blocked_by, self.t1)
        self.assertEqual(self.t2.status, Task.BLOCKED)

    def test_mass_edit_without_chain_leaves_blocked_by_untouched(self):
        response = self.client.post(
            reverse('goal_mass_edit_tasks', args=[self.goal.id]),
            {'priority': str(Task.CRITICAL)},
        )
        self.assertEqual(response.status_code, 302)
        self.t2.refresh_from_db()
        self.assertIsNone(self.t2.blocked_by)
        self.assertEqual(self.t2.status, Task.PENDING)


class TaskTimerAndFolderTimeTests(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.folder = Folder.objects.create(name='Dev', user=self.user)
        self.task = Task.objects.create(
            name='Tracked task',
            user=self.user,
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            folder=self.folder,
        )

    def test_log_time_increments_task_and_creates_entry(self):
        resp = self.client.post(
            reverse('task_log_time'),
            data=json.dumps({'task_id': self.task.pk, 'seconds': 120}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['tracked_time_seconds'], 120)
        self.task.refresh_from_db()
        self.assertEqual(self.task.tracked_time_seconds, 120)
        self.assertEqual(self.task.time_entries.count(), 1)
        self.assertEqual(self.task.time_entries.first().seconds, 120)

    def test_assign_folder_creates_and_links(self):
        t = Task.objects.create(
            name='No folder',
            user=self.user,
            tasklist=Task.NEXT_ACTION,
            folder=None,
        )
        resp = self.client.post(
            reverse('task_assign_folder'),
            data=json.dumps({'task_id': t.pk, 'folder_name': '  NewBox  '}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body['ok'])
        t.refresh_from_db()
        self.assertEqual(t.folder.name, 'NewBox')
        self.assertTrue(Folder.objects.filter(user=self.user, name='NewBox').exists())

    def test_folder_suggest_returns_json(self):
        resp = self.client.get(reverse('folder_suggest'), {'term': 'De'})
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()
        self.assertTrue(any(r['value'] == 'Dev' for r in rows))

    def test_folder_list_shows_task_counts(self):
        resp = self.client.get(reverse('folder_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Dev')
        # The task created in setUp belongs to the 'Dev' folder
        self.assertContains(resp, '<td class="text-right text-nowrap">1</td>')
        # A folder with no tasks shows 0
        Folder.objects.create(name='Empty', user=self.user)
        resp = self.client.get(reverse('folder_list'))
        self.assertContains(resp, 'Empty')
        self.assertContains(resp, '<td class="text-right text-nowrap">0</td>')

    def test_mark_done_with_timer_seconds_persists_time(self):
        resp = self.client.post(
            reverse('task_mark_as_done'),
            {
                'id': str(self.task.pk),
                'value': '1',
                'timer_seconds': '90',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json().get('success'))
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.DONE)
        self.assertEqual(self.task.tracked_time_seconds, 90)
        self.assertEqual(self.task.time_entries.count(), 1)
        self.assertEqual(self.task.time_entries.first().seconds, 90)

    def test_log_time_drains_paused_server_session(self):
        TaskTimerSession.objects.create(
            task=self.task,
            accumulated_seconds=45,
            segment_started_at=None,
        )
        resp = self.client.post(
            reverse('task_log_time'),
            data=json.dumps({'task_id': self.task.pk, 'seconds': 0}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json().get('ok'))
        self.task.refresh_from_db()
        self.assertEqual(self.task.tracked_time_seconds, 45)
        self.assertFalse(TaskTimerSession.objects.filter(task=self.task).exists())

    def test_mark_done_drains_paused_server_session(self):
        TaskTimerSession.objects.create(
            task=self.task,
            accumulated_seconds=33,
            segment_started_at=None,
        )
        resp = self.client.post(
            reverse('task_mark_as_done'),
            {'id': str(self.task.pk), 'value': '1'},
        )
        self.assertEqual(resp.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.status, Task.DONE)
        self.assertEqual(self.task.tracked_time_seconds, 33)
        self.assertFalse(TaskTimerSession.objects.filter(task=self.task).exists())

    def test_timer_play_requires_folder(self):
        t = Task.objects.create(
            name='No folder',
            user=self.user,
            tasklist=Task.NEXT_ACTION,
            status=Task.PENDING,
            folder=None,
        )
        resp = self.client.post(
            reverse('task_timer_play'),
            data=json.dumps({'task_id': t.pk}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 400)


class TaskMassEditTasklistTests(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.t1 = Task.objects.create(
            name='Task 1', user=self.user, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )
        self.t2 = Task.objects.create(
            name='Task 2', user=self.user, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )

    def _post(self, data):
        return self.client.post(reverse('task_mass_edit'), data=data)

    def test_move_to_someday_maybe(self):
        resp = self._post({
            'task_ids': f'{self.t1.pk},{self.t2.pk}',
            'tasklist': str(Task.SOMEDAY_MAYBE),
        })
        self.assertEqual(resp.status_code, 200)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertEqual(self.t1.tasklist, Task.SOMEDAY_MAYBE)
        self.assertEqual(self.t2.tasklist, Task.SOMEDAY_MAYBE)

    def test_move_to_not_this_week(self):
        resp = self._post({
            'task_ids': f'{self.t1.pk},{self.t2.pk}',
            'tasklist': str(Task.NOT_THIS_WEEK),
        })
        self.assertEqual(resp.status_code, 200)
        self.t1.refresh_from_db()
        self.t2.refresh_from_db()
        self.assertEqual(self.t1.tasklist, Task.NOT_THIS_WEEK)
        self.assertEqual(self.t2.tasklist, Task.NOT_THIS_WEEK)

    def test_move_back_to_next_action(self):
        self.t1.tasklist = Task.SOMEDAY_MAYBE
        self.t1.save()
        resp = self._post({
            'task_ids': str(self.t1.pk),
            'tasklist': str(Task.NEXT_ACTION),
        })
        self.assertEqual(resp.status_code, 200)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.tasklist, Task.NEXT_ACTION)

    def test_no_tasklist_field_leaves_list_unchanged(self):
        resp = self._post({
            'task_ids': str(self.t1.pk),
        })
        self.assertEqual(resp.status_code, 200)
        self.t1.refresh_from_db()
        self.assertEqual(self.t1.tasklist, Task.NEXT_ACTION)

    def test_does_not_affect_other_users_tasks(self):
        other = MyUser.objects.create_user(username='other', password='pass')
        other_task = Task.objects.create(
            name='Other task', user=other, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )
        resp = self._post({
            'task_ids': str(other_task.pk),
            'tasklist': str(Task.SOMEDAY_MAYBE),
        })
        self.assertEqual(resp.status_code, 404)
        other_task.refresh_from_db()
        self.assertEqual(other_task.tasklist, Task.NEXT_ACTION)


class TaskMassEditDeleteTests(TestCase):
    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')
        self.t1 = Task.objects.create(
            name='Task 1', user=self.user, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )
        self.t2 = Task.objects.create(
            name='Task 2', user=self.user, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )

    def _post(self, data):
        return self.client.post(reverse('task_mass_edit'), data=data)

    def test_mass_delete_removes_selected_tasks(self):
        resp = self._post({
            'task_ids': f'{self.t1.pk},{self.t2.pk}',
            'delete': '1',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['ok'])
        self.assertFalse(Task.objects.filter(pk__in=[self.t1.pk, self.t2.pk]).exists())

    def test_mass_delete_only_removes_selected_tasks(self):
        resp = self._post({
            'task_ids': str(self.t1.pk),
            'delete': '1',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Task.objects.filter(pk=self.t1.pk).exists())
        self.assertTrue(Task.objects.filter(pk=self.t2.pk).exists())

    def test_mass_delete_does_not_affect_other_users_tasks(self):
        other = MyUser.objects.create_user(username='other', password='pass')
        other_task = Task.objects.create(
            name='Other task', user=other, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )
        resp = self._post({
            'task_ids': str(other_task.pk),
            'delete': '1',
        })
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Task.objects.filter(pk=other_task.pk).exists())

    def test_mass_delete_clears_blocked_by_reference(self):
        blocker = Task.objects.create(
            name='Blocker', user=self.user, tasklist=Task.NEXT_ACTION, status=Task.PENDING,
        )
        blocked = Task.objects.create(
            name='Blocked', user=self.user, tasklist=Task.NEXT_ACTION,
            status=Task.BLOCKED, blocked_by=blocker,
        )
        resp = self._post({
            'task_ids': str(blocker.pk),
            'delete': '1',
        })
        self.assertEqual(resp.status_code, 200)
        blocked.refresh_from_db()
        self.assertIsNone(blocked.blocked_by)


class FolderAutocompleteCreateTests(TestCase):
    """Inline folder creation from the task form's Folder autocomplete."""

    def setUp(self):
        self.user = MyUser.objects.create_user(username='testuser', password='12345')
        self.client.login(username='testuser', password='12345')

    def test_get_offers_create_option_for_unknown_name(self):
        resp = self.client.get(reverse('folder-autocomplete'), {'q': 'BrandNew'})
        self.assertEqual(resp.status_code, 200)
        results = resp.json()['results']
        create_options = [r for r in results if r.get('create_id')]
        self.assertEqual(len(create_options), 1)
        self.assertEqual(create_options[0]['id'], 'BrandNew')

    def test_get_no_create_option_for_existing_name(self):
        Folder.objects.create(name='Existing', user=self.user)
        resp = self.client.get(reverse('folder-autocomplete'), {'q': 'existing'})
        self.assertEqual(resp.status_code, 200)
        results = resp.json()['results']
        self.assertEqual(len(results), 1)
        self.assertEqual(int(results[0]['id']), self.user.folder_set.first().pk)
        self.assertFalse(results[0].get('create_id'))

    def test_post_creates_folder(self):
        resp = self.client.post(reverse('folder-autocomplete'), {'text': 'NewFolder'})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        folder = Folder.objects.get(name='NewFolder', user=self.user)
        self.assertEqual(int(data['id']), folder.pk)
        self.assertEqual(data['text'], 'NewFolder')

    def test_post_existing_name_returns_existing_folder(self):
        folder = Folder.objects.create(name='Dup', user=self.user)
        resp = self.client.post(reverse('folder-autocomplete'), {'text': 'Dup'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(int(resp.json()['id']), folder.pk)
        self.assertEqual(Folder.objects.filter(user=self.user).count(), 1)

    def test_post_requires_authentication(self):
        self.client.logout()
        resp = self.client.post(reverse('folder-autocomplete'), {'text': 'Nope'})
        self.assertEqual(resp.status_code, 403)

    def test_task_create_with_inline_created_folder(self):
        # Simulate the widget flow: the folder is created via the
        # autocomplete POST, then its pk is submitted with the task form.
        folder_id = self.client.post(
            reverse('folder-autocomplete'), {'text': 'InlineFolder'}
        ).json()['id']
        response = self.client.post(
            reverse('task_add'),
            {
                'name': 'Task with new folder',
                'repeat': Task.NO,
                'repeat_from': Task.DUE_DATE,
                'priority': Task.NORMAL,
                'tasklist': Task.NEXT_ACTION,
                'folder': folder_id,
            },
        )
        self.assertEqual(response.status_code, 302)
        task = Task.objects.get(name='Task with new folder')
        self.assertEqual(task.folder.name, 'InlineFolder')
        self.assertEqual(task.folder.user, self.user)

    def test_task_create_rejects_other_users_folder(self):
        other = MyUser.objects.create_user(username='otheruser', password='12345')
        other_folder = Folder.objects.create(name='OtherFolder', user=other)
        response = self.client.post(
            reverse('task_add'),
            {
                'name': 'Task with foreign folder',
                'repeat': Task.NO,
                'repeat_from': Task.DUE_DATE,
                'priority': Task.NORMAL,
                'tasklist': Task.NEXT_ACTION,
                'folder': other_folder.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            Task.objects.filter(name='Task with foreign folder').exists()
        )


class DailyPlanViewTests(TestCase):
    def setUp(self):
        MyUser.objects.create_user(
            username="testuser",
            password="testpassword",
        )

    def test_today_view_requires_login(self):
        response = self.client.get(reverse("daily_plan_today"))
        self.assertEqual(response.status_code, 302)

    def test_select_view_requires_login(self):
        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 302)

    def test_toggle_task_requires_login(self):
        response = self.client.post(reverse("daily_plan_toggle_task"), {"task_id": 1})
        self.assertEqual(response.status_code, 302)

    def test_today_view_without_plan(self):
        mylogin(self)
        response = self.client.get(reverse("daily_plan_today"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There is no daily plan for this day.")

    def test_today_view_shows_pending_and_done_tasks(self):
        user = mylogin(self)
        today = timezone.localdate()
        plan = DailyPlan.objects.create(user=user, date=today)
        pending = Task.objects.create(
            name="Pending planned task",
            user=user,
            tasklist=Task.NEXT_ACTION,
        )
        done = Task.objects.create(
            name="Done planned task",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.DONE,
            done_datetime=timezone.now(),
        )
        DailyPlanTask.objects.create(daily_plan=plan, task=pending, position=1)
        DailyPlanTask.objects.create(daily_plan=plan, task=done, position=2)

        response = self.client.get(reverse("daily_plan_today"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pending planned task")
        self.assertContains(response, "Done planned task")
        self.assertContains(response, "Completed:")
        self.assertContains(response, "1")

    def test_detail_view_for_past_date(self):
        user = mylogin(self)
        past_date = timezone.localdate() - datetime.timedelta(days=1)
        plan = DailyPlan.objects.create(user=user, date=past_date)
        task = Task.objects.create(
            name="Past planned task",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.DONE,
            done_datetime=timezone.now(),
        )
        DailyPlanTask.objects.create(daily_plan=plan, task=task, position=1)

        response = self.client.get(
            reverse("daily_plan_detail", kwargs={"plan_date": past_date})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Past planned task")

    def test_detail_view_isolated_per_user(self):
        other_user = MyUser.objects.create_user(
            username="otheruser", password="otherpassword",
        )
        DailyPlan.objects.create(
            user=other_user, date=timezone.localdate(),
        )
        mylogin(self)
        response = self.client.get(
            reverse("daily_plan_detail", kwargs={"plan_date": timezone.localdate()})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "There is no daily plan for this day.")

    @time_machine.travel(datetime.date(2021, 4, 8))
    def test_select_page_targets_next_business_day(self):
        mylogin(self)
        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["target_date"], datetime.date(2021, 4, 9))

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_select_page_targets_monday_when_friday(self):
        mylogin(self)
        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["target_date"], datetime.date(2021, 4, 12))

    @time_machine.travel(datetime.date(2021, 4, 9))
    def test_toggle_creates_plan_for_next_business_day(self):
        user = mylogin(self)
        task = Task.objects.create(
            name="Planned task", user=user, tasklist=Task.NEXT_ACTION,
        )
        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        plan = DailyPlan.objects.get(user=user, date=datetime.date(2021, 4, 12))
        self.assertEqual(list(plan.tasks), [task])

    def test_toggle_adds_and_removes_task(self):
        user = mylogin(self)
        task = Task.objects.create(
            name="Planned task", user=user, tasklist=Task.NEXT_ACTION,
        )

        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["selected"])
        self.assertEqual(response.json()["count"], 1)

        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["selected"])
        self.assertEqual(response.json()["count"], 0)

    def test_toggle_edits_existing_draft(self):
        user = mylogin(self)
        target_date = Task.next_business_day(timezone.localdate())
        plan = DailyPlan.objects.create(user=user, date=target_date)
        selected_task = Task.objects.create(
            name="Selected task", user=user, tasklist=Task.NEXT_ACTION,
        )
        plan.add_task(selected_task)

        # The select page loads the existing draft as the current selection.
        response = self.client.get(reverse("daily_plan_select"))
        selected_rows = [
            row for row in response.context["rows"] if row["selected"]
        ]
        self.assertEqual(len(selected_rows), 1)
        self.assertEqual(selected_rows[0]["task"].pk, selected_task.pk)

        # Toggling removes it from the existing draft.
        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": selected_task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        plan.refresh_from_db()
        self.assertEqual(plan.plan_tasks.count(), 0)

    def test_toggle_rejects_more_than_eight_tasks(self):
        user = mylogin(self)
        tasks = [
            Task.objects.create(
                name=f"Planned task {i}", user=user, tasklist=Task.NEXT_ACTION,
            )
            for i in range(DailyPlan.MAX_TASKS + 1)
        ]
        for task in tasks[:DailyPlan.MAX_TASKS]:
            response = self.client.post(
                reverse("daily_plan_toggle_task"),
                {"task_id": task.id},
                HTTP_X_REQUESTED_WITH="XMLHttpRequest",
            )
            self.assertEqual(response.status_code, 200)
        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": tasks[DailyPlan.MAX_TASKS].id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(str(DailyPlan.MAX_TASKS), response.json()["error"])

    def test_toggle_rejects_done_task(self):
        user = mylogin(self)
        task = Task.objects.create(
            name="Done task",
            user=user,
            tasklist=Task.NEXT_ACTION,
            status=Task.DONE,
            done_datetime=timezone.now(),
        )
        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("already done", response.json()["error"])

    def test_toggle_rejects_other_users_task(self):
        other_user = MyUser.objects.create_user(
            username="otheruser", password="otherpassword",
        )
        task = Task.objects.create(
            name="Foreign task", user=other_user, tasklist=Task.NEXT_ACTION,
        )
        mylogin(self)
        response = self.client.post(
            reverse("daily_plan_toggle_task"),
            {"task_id": task.id},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(DailyPlan.objects.filter(user__username="testuser").exists())

    def test_select_page_lists_candidates(self):
        user = mylogin(self)
        Task.objects.create(
            name="Candidate next action", user=user, tasklist=Task.NEXT_ACTION,
        )
        Task.objects.create(
            name="Someday candidate", user=user, tasklist=Task.SOMEDAY_MAYBE,
        )
        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        names = [row["task"].name for row in response.context["rows"]]
        self.assertIn("Candidate next action", names)
        self.assertNotIn("Someday candidate", names)

    def test_select_page_keeps_nextactions_order_with_selection(self):
        user = mylogin(self)
        # Distinct due dates make the nextactions order deterministic.
        task_late = Task.objects.create(
            name="Due in 5 days", user=user, tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=5),
        )
        task_soon = Task.objects.create(
            name="Due in 1 day", user=user, tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=1),
        )
        task_mid = Task.objects.create(
            name="Due in 3 days", user=user, tasklist=Task.NEXT_ACTION,
            due_date=datetime.date.today() + datetime.timedelta(days=3),
        )

        target_date = Task.next_business_day(timezone.localdate())
        plan = DailyPlan.objects.create(user=user, date=target_date)
        plan.add_task(task_late)
        plan.add_task(task_mid)

        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        rows = response.context["rows"]
        # Selected rows are marked in place, not hoisted to the top.
        self.assertEqual(
            [row["task"].pk for row in rows],
            [task_soon.pk, task_mid.pk, task_late.pk],
        )
        self.assertEqual(
            [row["selected"] for row in rows],
            [False, True, True],
        )

    def test_select_page_includes_future_start_date_tasks(self):
        user = mylogin(self)
        Task.objects.create(
            name="Started task", user=user, tasklist=Task.NEXT_ACTION,
        )
        Task.objects.create(
            name="Future task",
            user=user,
            tasklist=Task.NEXT_ACTION,
            start_date=datetime.date.today() + datetime.timedelta(days=10),
        )
        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        names = [row["task"].name for row in response.context["rows"]]
        self.assertIn("Future task", names)
        self.assertIn("Started task", names)

    def test_select_page_appends_plan_tasks_missing_from_nextactions(self):
        user = mylogin(self)
        moved = Task.objects.create(
            name="Moved to someday", user=user, tasklist=Task.SOMEDAY_MAYBE,
        )
        candidate = Task.objects.create(
            name="Candidate", user=user, tasklist=Task.NEXT_ACTION,
        )
        target_date = Task.next_business_day(timezone.localdate())
        plan = DailyPlan.objects.create(user=user, date=target_date)
        plan.add_task(moved)

        response = self.client.get(reverse("daily_plan_select"))
        self.assertEqual(response.status_code, 200)
        rows = response.context["rows"]
        # The drafted task no longer shows as a next action, but it stays
        # visible at the end so it can still be unchecked.
        self.assertEqual(
            [row["task"].pk for row in rows], [candidate.pk, moved.pk]
        )
        self.assertEqual([row["selected"] for row in rows], [False, True])
