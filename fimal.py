import tkinter as tk
from tkinter import messagebox, ttk
from datetime import datetime, timedelta
import sqlite3
import hashlib

# --- Configuration ---
DB_FILE_NAME = 'trnw.db'
USER_TABLE_NAME = 'app_users'
TASK_TABLE_NAME = 'daily_tasks'  # The officially renamed table constant


# --- 1. Database Manager Class (Uses SQLite) ---
class DBManager:
    """Handles all database operations using SQLite."""

    def __init__(self):
        self.DB_NAME = DB_FILE_NAME
        self._conn = None
        self._cursor = None
        self.initialize_db()

    def _connect(self):
        """Establishes a connection to the SQLite database."""
        if not self._conn:
            # Set isolation_level=None for autocommit behavior if needed,
            # but explicit commits are safer for this demo
            self._conn = sqlite3.connect(self.DB_NAME)
            self._cursor = self._conn.cursor()

    def _close(self):
        """Closes the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
            self._cursor = None

    def initialize_db(self):
        """Creates tables if they don't exist."""
        self._connect()
        try:
            # App Users Table
            self._cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS {USER_TABLE_NAME} (
                    id INTEGER PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT
                )
            """)
            # Daily Tasks Table (Using the updated name: daily_tasks)
            self._cursor.execute(f"""
                CREATE TABLE IF NOT EXISTS {TASK_TABLE_NAME} (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    deadline_date TEXT NOT NULL, -- YYYY-MM-DD format
                    profit INTEGER NOT NULL,      -- Importance/Value (used as profit in JSD)
                    time_needed INTEGER NOT NULL, -- Time in minutes
                    is_completed INTEGER DEFAULT 0, -- 0 for False, 1 for True
                    created_at TEXT
                )
            """)
            # Activity Log Table
            self._cursor.execute("""
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    log_date TEXT NOT NULL,
                    tasks_completed INTEGER DEFAULT 0,
                    total_time_spent INTEGER DEFAULT 0
                )
            """)
            self._conn.commit()
            print("Database initialized successfully.")
        except Exception as e:
            # Print error but allow app to continue if possible
            print(f"Error during DB initialization: {e}")
        finally:
            self._close()

    def hash_password(self, password):
        """Hashes the password using MD5 (for demo purposes)."""
        # A stronger hash like bcrypt should be used in production
        return hashlib.md5(password.encode()).hexdigest()

    # --- User Methods ---
    def register_user(self, username, password):
        """Registers a new user."""
        self._connect()
        try:
            password_hash = self.hash_password(password)
            self._cursor.execute(
                f"INSERT INTO {USER_TABLE_NAME} (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, password_hash, datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            )
            self._conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False  # Username already exists
        except Exception as e:
            print(f"Error registering user: {e}")
            return False
        finally:
            self._close()

    def login_user(self, username, password):
        """Authenticates a user."""
        self._connect()
        try:
            password_hash = self.hash_password(password)
            self._cursor.execute(
                f"SELECT id FROM {USER_TABLE_NAME} WHERE username = ? AND password_hash = ?",
                (username, password_hash)
            )
            user = self._cursor.fetchone()
            return user[0] if user else None
        except Exception as e:
            print(f"Error logging in: {e}")
            return None
        finally:
            self._close()

    # --- Task Methods ---
    def add_task(self, user_id, title, desc, deadline, profit, time_needed):
        """Adds a new task for the user."""
        self._connect()
        try:
            self._cursor.execute(
                f"""INSERT INTO {TASK_TABLE_NAME} (user_id, title, description, deadline_date, profit, time_needed, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (user_id, title, desc, deadline, profit, time_needed, datetime.now().strftime('%Y-%m-%d'))
            )
            self._conn.commit()
            return True
        except Exception as e:
            print(f"Error adding task: {e}")
            return False
        finally:
            self._close()

    def get_tasks(self, user_id, completed=0):
        """Fetches all tasks for a user, filtered by completion status."""
        self._connect()
        try:
            # Note the column order is important: id, title, description, deadline, profit, time_needed
            self._cursor.execute(
                f"SELECT id, title, description, deadline_date, profit, time_needed FROM {TASK_TABLE_NAME} WHERE user_id = ? AND is_completed = ?",
                (user_id, completed)
            )
            return self._cursor.fetchall()
        except Exception as e:
            print(f"Error fetching tasks: {e}")
            return []
        finally:
            self._close()

    def mark_task_complete(self, task_id, user_id, time_spent):
        """Marks a task as complete and updates activity log."""
        self._connect()
        try:
            # Start transaction logic

            # 1. Mark task complete
            self._cursor.execute(
                f"UPDATE {TASK_TABLE_NAME} SET is_completed = 1 WHERE id = ?",
                (task_id,)
            )

            # 2. Update activity log
            today_date = datetime.now().strftime('%Y-%m-%d')

            self._cursor.execute(
                "SELECT tasks_completed, total_time_spent FROM activity_log WHERE user_id = ? AND log_date = ?",
                (user_id, today_date)
            )
            log = self._cursor.fetchone()

            if log:
                new_tasks = log[0] + 1
                new_time = log[1] + time_spent
                self._cursor.execute(
                    "UPDATE activity_log SET tasks_completed = ?, total_time_spent = ? WHERE user_id = ? AND log_date = ?",
                    (new_tasks, new_time, user_id, today_date)
                )
            else:
                self._cursor.execute(
                    "INSERT INTO activity_log (user_id, log_date, tasks_completed, total_time_spent) VALUES (?, ?, 1, ?)",
                    (user_id, today_date, time_spent)
                )

            self._conn.commit()
            return True
        except Exception as e:
            print(f"Error completing task: {e}")
            # If an error occurs, rollback (explicit rollback might be needed if autocommit is off)
            return False
        finally:
            self._close()

    # --- Reporting/Activity Methods ---
    def get_weekly_activity(self, user_id):
        """Gets activity data for the last 7 days."""
        self._connect()
        try:
            seven_days_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
            self._cursor.execute(
                "SELECT log_date, tasks_completed, total_time_spent FROM activity_log WHERE user_id = ? AND log_date >= ? ORDER BY log_date ASC",
                (user_id, seven_days_ago)
            )
            # Returns list of tuples: (date, completed_count, time_spent_min)
            return self._cursor.fetchall()
        except Exception as e:
            print(f"Error fetching weekly activity: {e}")
            return []
        finally:
            self._close()


# --- 2. Job Sequencing with Deadline (JSD) Algorithm ---
class JSDScheduler:
    """Implements the greedy Job Sequencing with Deadline algorithm."""

    @staticmethod
    def optimize_tasks(tasks_data):
        """
        Optimizes a list of tasks (jobs) based on profit and deadline.
        Tasks Data format: (id, title, desc, deadline_date, profit, time_needed)
        """
        today = datetime.now().date()
        jobs = []
        for task in tasks_data:
            task_id, title, desc, deadline_str, profit, time_needed = task
            try:
                deadline_date = datetime.strptime(deadline_str, '%Y-%m-%d').date()
                # Deadline slot: number of days remaining until the deadline (1 means due today)
                deadline_slot = max(1, (deadline_date - today).days + 1)

                jobs.append({
                    'id': task_id,
                    'title': title,
                    'deadline': deadline_slot,
                    'profit': profit,
                    'time_needed': time_needed,
                })
            except ValueError:
                # Skip tasks with invalid date formats
                continue

        # Sort by Profit (Importance) in descending order
        jobs.sort(key=lambda x: x['profit'], reverse=True)

        # Determine the maximum required schedule length
        max_deadline = max(job['deadline'] for job in jobs) if jobs else 0

        # Schedule slot array (size = max deadline)
        schedule = [None] * max_deadline
        total_profit = 0
        scheduled_jobs_ids = []

        for job in jobs:
            # Try to place the job in the latest possible time slot before its deadline
            # Note: JSD traditionally sequences single-unit jobs. This modification
            # simplifies it for a daily scheduler by only tracking the 'most profitable'
            # job for a given day slot relative to now.
            for i in range(min(job['deadline'], max_deadline) - 1, -1, -1):
                if schedule[i] is None:
                    schedule[i] = job  # Store the entire job object
                    total_profit += job['profit']
                    scheduled_jobs_ids.append(job['id'])
                    break

        # Convert the schedule array into a readable list of dictionaries
        final_schedule = []
        for i, job in enumerate(schedule):
            if job:
                relative_day = (today + timedelta(days=i)).strftime('%A, %b %d')

                final_schedule.append({
                    'day': relative_day,
                    'title': job['title'],
                    'profit': job['profit'],
                    'time_needed': job['time_needed']
                })

        return final_schedule, total_profit


# --- 3. Main Application Class ---
class RoutineSchedulerApp(tk.Tk):
    """Main application window and controller using standard Tkinter."""

    def __init__(self):
        super().__init__()
        self.db_manager = DBManager()
        self.current_user_id = None
        self.title("Daily Routine Scheduler - Task Optimizer")
        self.geometry("800x600")
        self.set_style()

        # Main Container to hold all frames
        container = ttk.Frame(self, padding=10)
        container.pack(fill="both", expand=True)

        self.frames = {}
        self.create_frames(container)
        self.show_frame("Login")

    def set_style(self):
        """Sets up a basic style for a cleaner look."""
        style = ttk.Style()
        style.theme_use('clam')  # Use a theme for better control
        style.configure('TFrame', background='#f0f0f0')
        style.configure('TLabel', background='#f0f0f0', font=('Arial', 10))

        # Primary Button Style (Green - Default for most actions)
        style.configure('TButton', font=('Arial', 10, 'bold'), padding=8, foreground='white', background='#4CAF50')
        style.map('TButton', background=[('active', '#45a049')])

        # Accent Button Style (Blue - Nav and Primary actions)
        style.configure('Accent.TButton', font=('Arial', 10, 'bold'), padding=8, foreground='white',
                        background='#007BFF')
        style.map('Accent.TButton', background=[('active', '#0056b3')])

        # Danger Button Style (Red - Used for Logout)
        style.configure('Danger.TButton', font=('Arial', 10, 'bold'), padding=8, foreground='white',
                        background='#DC3545')
        style.map('Danger.TButton', background=[('active', '#C82333')])

        # Treeview Styles
        style.configure('Treeview.Heading', font=('Arial', 11, 'bold'), background='#007BFF', foreground='white')
        style.configure('Treeview', rowheight=25)

        # Primary style for titles
        style.configure('Primary.TLabel', foreground='#00529B', font=('Arial', 18, 'bold'))

    def create_frames(self, container):
        """Instantiates all dashboard frames."""
        frame_classes = {
            "Login": LoginFrame,
            "Register": RegisterFrame,
            "Dashboard": DashboardFrame,
            "Add Task": AddTaskFrame,
            "View Tasks": ViewTasksFrame,
            "Optimize Schedule": OptimizeScheduleFrame,
            "Report": ReportFrame
        }

        for name, FrameClass in frame_classes.items():
            frame = FrameClass(container, self)
            self.frames[name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        # Configure container grid
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

    def show_frame(self, name):
        """Raises a frame to the front and loads its data."""
        frame = self.frames[name]
        frame.tkraise()
        # Call load_data on the target frame only if it's past the login screen
        if self.current_user_id:
            frame.load_data()

    def user_login(self, user_id):
        """Callback after successful login."""
        self.current_user_id = user_id
        messagebox.showinfo("Success", "Login successful!")
        self.show_frame("Dashboard")

    def logout(self):
        """Logs out the current user."""
        self.current_user_id = None
        messagebox.showinfo("Logout", "You have been logged out.")
        self.frames["Login"].username_entry.delete(0, 'end')
        self.frames["Login"].password_entry.delete(0, 'end')
        self.show_frame("Login")


# --- 4. Base Frame Class for Navigation ---
class BaseFrame(ttk.Frame):
    """Base class for all application screens."""

    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.db = controller.db_manager

    def load_data(self):
        """Method to be overridden by subclasses for data refreshing."""
        pass

    def create_nav_bar(self, current_frame_name):
        """Creates a common navigation bar for most screens."""
        nav_bar = ttk.Frame(self, padding="10 5", relief='raised')
        nav_bar.pack(side="top", fill="x")

        nav_items = [
            ("Dashboard", "Dashboard"),
            ("Tasks", "View Tasks"),
            ("Optimize", "Optimize Schedule"),
            ("Report", "Report")
        ]

        for text, frame_name in nav_items:
            # Highlight the current page using the Accent style
            style_name = 'Accent.TButton' if frame_name == current_frame_name else 'TButton'

            ttk.Button(nav_bar, text=text,
                       command=lambda f=frame_name: self.controller.show_frame(f),
                       style=style_name).pack(side="left", padx=5)

        # Logout button - now uses the defined 'Danger.TButton' style
        ttk.Button(nav_bar, text="Logout", command=self.controller.logout, style='Danger.TButton').pack(side="right",
                                                                                                        padx=10)


# --- 5. GUI Dashboard Classes ---

class LoginFrame(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.create_widgets()

    def create_widgets(self):
        # Center the main content frame
        main_frame = ttk.Frame(self, padding=30, relief='groove')
        main_frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(main_frame, text="Task Optimizer Login", style='Primary.TLabel').pack(pady=20)

        # Username
        ttk.Label(main_frame, text="Username:", font=('Arial', 12)).pack(pady=5, anchor="w")
        self.username_entry = ttk.Entry(main_frame, width=30, font=('Arial', 12))
        self.username_entry.pack(fill="x", ipady=5)

        # Password
        ttk.Label(main_frame, text="Password:", font=('Arial', 12)).pack(pady=5, anchor="w")
        self.password_entry = ttk.Entry(main_frame, show="*", width=30, font=('Arial', 12))
        self.password_entry.pack(fill="x", ipady=5)

        ttk.Button(main_frame, text="Login", command=self.login, style='Accent.TButton').pack(fill="x", pady=20,
                                                                                              ipady=10)

        ttk.Label(main_frame, text="New user?").pack(pady=5)
        ttk.Button(main_frame, text="Register Here", command=lambda: self.controller.show_frame("Register")).pack(
            fill="x")

    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()

        if not username or not password:
            messagebox.showerror("Error", "Please enter both username and password.")
            return

        user_id = self.controller.db_manager.login_user(username, password)
        if user_id:
            self.controller.user_login(user_id)
        else:
            messagebox.showerror("Error", "Invalid username or password.")


class RegisterFrame(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        self.create_widgets()

    def create_widgets(self):
        main_frame = ttk.Frame(self, padding=30, relief='groove')
        main_frame.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(main_frame, text="User Registration", style='Primary.TLabel').pack(pady=20)

        # Username
        ttk.Label(main_frame, text="Username:", font=('Arial', 12)).pack(pady=5, anchor="w")
        self.username_entry = ttk.Entry(main_frame, font=('Arial', 12))
        self.username_entry.pack(fill="x", ipady=5)

        # Password
        ttk.Label(main_frame, text="Password:", font=('Arial', 12)).pack(pady=5, anchor="w")
        self.password_entry = ttk.Entry(main_frame, show="*", font=('Arial', 12))
        self.password_entry.pack(fill="x", ipady=5)

        # Confirm Password
        ttk.Label(main_frame, text="Confirm Password:", font=('Arial', 12)).pack(pady=5, anchor="w")
        self.confirm_password_entry = ttk.Entry(main_frame, show="*", font=('Arial', 12))
        self.confirm_password_entry.pack(fill="x", ipady=5)

        ttk.Button(main_frame, text="Register", command=self.register, style='Accent.TButton').pack(fill="x", pady=20,
                                                                                                    ipady=10)

        ttk.Button(main_frame, text="Back to Login", command=lambda: self.controller.show_frame("Login")).pack(fill="x")

    def register(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        confirm_password = self.confirm_password_entry.get()

        if not all([username, password, confirm_password]):
            messagebox.showerror("Error", "All fields are required.")
            return

        if password != confirm_password:
            messagebox.showerror("Error", "Passwords do not match.")
            return

        if self.controller.db_manager.register_user(username, password):
            messagebox.showinfo("Success", "Registration successful! Please log in.")
            # Clear fields
            self.username_entry.delete(0, 'end')
            self.password_entry.delete(0, 'end')
            self.confirm_password_entry.delete(0, 'end')
            self.controller.show_frame("Login")
        else:
            messagebox.showerror("Error", "Username already taken or registration failed.")


class DashboardFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.create_nav_bar("Dashboard")
        self.create_widgets()

    def create_widgets(self):
        content = ttk.Frame(self, padding=20)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text="Welcome to Your Routine Dashboard!", style='Primary.TLabel').pack(pady=15)

        # Quick Actions
        actions_frame = ttk.Frame(content)
        actions_frame.pack(pady=20)

        button_style = {'width': 22, 'padding': (15, 10)}

        ttk.Button(actions_frame, text="➕ Add New Task", command=lambda: self.controller.show_frame("Add Task"),
                   **button_style).grid(row=0, column=0, padx=10, pady=10)
        ttk.Button(actions_frame, text="🗓️ View All Tasks", command=lambda: self.controller.show_frame("View Tasks"),
                   **button_style).grid(row=0, column=1, padx=10, pady=10)
        ttk.Button(actions_frame, text="⚡ Optimize Routine",
                   command=lambda: self.controller.show_frame("Optimize Schedule"), **button_style).grid(row=1,
                                                                                                         column=0,
                                                                                                         padx=10,
                                                                                                         pady=10)
        ttk.Button(actions_frame, text="📊 View Report", command=lambda: self.controller.show_frame("Report"),
                   **button_style).grid(row=1, column=1, padx=10, pady=10)

        # Pending Tasks Section
        ttk.Separator(content, orient=tk.HORIZONTAL).pack(fill="x", pady=15)
        ttk.Label(content, text="High Importance Pending Tasks:", font=("Arial", 14, "bold")).pack(pady=5, anchor="w")

        # Treeview setup
        columns = ("Title", "Deadline", "Profit")
        self.task_list = ttk.Treeview(content, columns=columns, show="headings", height=8)
        self.task_list.heading("Title", text="Task Title")
        self.task_list.heading("Deadline", text="Deadline")
        self.task_list.heading("Profit", text="Importance (Profit)")
        self.task_list.column("Title", width=300, anchor="w")
        self.task_list.column("Deadline", width=100, anchor="center")
        self.task_list.column("Profit", width=100, anchor="center")
        self.task_list.pack(fill="both", expand=True)

    def load_data(self):
        """Loads pending tasks for the list view."""
        if not self.controller.current_user_id:
            return

        # Clear previous entries
        for item in self.task_list.get_children():
            self.task_list.delete(item)

        tasks = self.db.get_tasks(self.controller.current_user_id, completed=0)

        # Sort tasks by Profit descending for a useful dashboard display
        tasks.sort(key=lambda x: x[4], reverse=True)

        for task in tasks:
            # task: (id, title, desc, deadline, profit, time_needed)
            self.task_list.insert("", "end", values=(task[1], task[3], task[4]))


class AddTaskFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.create_nav_bar("Add Task")
        self.create_widgets()

    def create_widgets(self):

        content = ttk.Frame(self, padding=20)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text="Add a New Daily Task", style='Primary.TLabel').pack(pady=10)

        form_frame = ttk.Frame(content)
        form_frame.pack(fill="x", padx=50, pady=10)

        # Helper function for form rows
        def create_form_row(label_text, row):
            ttk.Label(form_frame, text=label_text, font=('Arial', 11)).grid(row=row, column=0, sticky="w", pady=5,
                                                                            padx=10)
            entry = ttk.Entry(form_frame, font=('Arial', 11))
            entry.grid(row=row, column=1, sticky="ew", pady=5, ipady=3)
            return entry

        # Task Title
        self.title_entry = create_form_row("Title:", 0)

        # Task Description
        ttk.Label(form_frame, text="Description:", font=('Arial', 11)).grid(row=1, column=0, sticky="w", pady=5,
                                                                            padx=10)
        self.desc_text = tk.Text(form_frame, height=4, width=40, font=('Arial', 11))
        self.desc_text.grid(row=1, column=1, sticky="ew", pady=5)

        # Deadline Date
        self.deadline_entry = create_form_row("Deadline (YYYY-MM-DD):", 2)

        # Importance/Profit (1-100)
        self.profit_entry = create_form_row("Importance (1-100):", 3)

        # Time Needed (in minutes)
        self.time_entry = create_form_row("Time Needed (min):", 4)

        form_frame.grid_columnconfigure(1, weight=1)

        ttk.Button(content, text="Save Task", command=self.save_task, style='Accent.TButton').pack(pady=20, ipadx=20,
                                                                                                   ipady=10)

    def clear_form(self):
        """Clears all form fields."""
        self.title_entry.delete(0, 'end')
        self.desc_text.delete("1.0", tk.END)
        self.deadline_entry.delete(0, 'end')
        self.profit_entry.delete(0, 'end')
        self.time_entry.delete(0, 'end')

    def save_task(self):
        user_id = self.controller.current_user_id
        title = self.title_entry.get().strip()
        desc = self.desc_text.get("1.0", tk.END).strip()
        deadline = self.deadline_entry.get().strip()
        profit = self.profit_entry.get().strip()
        time_needed = self.time_entry.get().strip()

        if not all([title, deadline, profit, time_needed]):
            messagebox.showerror("Error", "Title, Deadline, Importance, and Time Needed are required.")
            return

        try:
            # Validate numeric inputs
            profit_val = int(profit)
            time_val = int(time_needed)
            if not (1 <= profit_val <= 100):
                messagebox.showerror("Error", "Importance must be between 1 and 100.")
                return
            if time_val <= 0:
                messagebox.showerror("Error", "Time Needed must be a positive number of minutes.")
                return

            # Validate date format
            datetime.strptime(deadline, '%Y-%m-%d')

        except ValueError:
            messagebox.showerror("Error",
                                 "Invalid input format. Deadline must be YYYY-MM-DD. Importance and Time must be numbers.")
            return

        if self.db.add_task(user_id, title, desc, deadline, profit_val, time_val):
            messagebox.showinfo("Success", f"Task '{title}' added successfully!")
            self.clear_form()
            self.controller.show_frame("Dashboard")
        else:
            messagebox.showerror("Error", "Failed to add task to the database.")


class ViewTasksFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.create_nav_bar("View Tasks")
        self.create_widgets()

    def create_widgets(self):

        content = ttk.Frame(self, padding=20)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text="All Pending Tasks", style='Primary.TLabel').pack(pady=10)

        # Task List Treeview
        columns = ("ID", "Title", "Deadline", "Importance", "Time (min)")
        self.task_list = ttk.Treeview(content, columns=columns, show="headings")

        for col in columns:
            self.task_list.heading(col, text=col)

        self.task_list.column("ID", width=50, anchor="center", stretch=False)
        self.task_list.column("Title", width=300, anchor="w")
        self.task_list.column("Deadline", width=120, anchor="center")
        self.task_list.column("Importance", width=100, anchor="center")
        self.task_list.column("Time (min)", width=100, anchor="center")

        self.task_list.pack(fill="both", expand=True, pady=10)

        # Completion Action
        action_frame = ttk.Frame(content)
        action_frame.pack(fill="x", pady=10)

        ttk.Label(action_frame, text="Time Spent (min):").pack(side="left", padx=5)
        self.time_spent_entry = ttk.Entry(action_frame, width=10)
        self.time_spent_entry.pack(side="left", padx=5)

        ttk.Button(action_frame, text="✅ Mark Selected as Complete", command=self.mark_complete,
                   style='Accent.TButton').pack(side="left", padx=15, ipady=5)

    def load_data(self):
        """Loads all pending tasks."""
        if not self.controller.current_user_id:
            return

        for item in self.task_list.get_children():
            self.task_list.delete(item)

        tasks = self.db.get_tasks(self.controller.current_user_id, completed=0)

        for task in tasks:
            # task: (id, title, desc, deadline, profit, time_needed)
            self.task_list.insert("", "end", values=(task[0], task[1], task[3], task[4], task[5]), iid=task[0])

    def mark_complete(self):
        selected_item_id = self.task_list.focus()
        if not selected_item_id:
            messagebox.showerror("Error", "Please select a task to mark as complete.")
            return

        task_id = int(selected_item_id)
        time_spent_str = self.time_spent_entry.get().strip()

        try:
            time_spent = int(time_spent_str)
            if time_spent <= 0:
                raise ValueError("Must be positive")
        except ValueError:
            messagebox.showerror("Error", "Please enter a valid, positive number for time spent (minutes).")
            return

        if messagebox.askyesno("Confirm Completion",
                               f"Are you sure you want to mark task ID {task_id} as complete, having spent {time_spent} minutes?"):
            user_id = self.controller.current_user_id
            if self.db.mark_task_complete(task_id, user_id, time_spent):
                messagebox.showinfo("Success", "Task marked as complete!")
                self.time_spent_entry.delete(0, 'end')
                self.load_data()  # Refresh the list
            else:
                messagebox.showerror("Error", "Failed to mark task as complete.")


class OptimizeScheduleFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.create_nav_bar("Optimize Schedule")
        self.create_widgets()

    def create_widgets(self):
        content = ttk.Frame(self, padding=20)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text="Optimal Task Schedule (JSD Algorithm)", style='Primary.TLabel').pack(pady=10)

        ttk.Label(content, text="Highest importance tasks scheduled by earliest deadline:", font=("Arial", 12)).pack(
            pady=5, anchor="w")

        # Schedule List Treeview
        columns = ("Day", "Task Title", "Importance (Profit)", "Time (min)")
        self.schedule_list = ttk.Treeview(content, columns=columns, show="headings")

        for col in columns:
            self.schedule_list.heading(col, text=col)

        self.schedule_list.column("Day", width=150, anchor="center", stretch=False)
        self.schedule_list.column("Task Title", width=350, anchor="w")
        self.schedule_list.column("Importance (Profit)", width=120, anchor="center")
        self.schedule_list.column("Time (min)", width=100, anchor="center")

        self.schedule_list.pack(fill="both", expand=True, pady=10)

        self.profit_label = ttk.Label(content, text="Total Potential Importance Score: N/A", font=("Arial", 14, "bold"))
        self.profit_label.pack(pady=10, anchor="w")

        ttk.Button(content, text="Run Optimization", command=self.load_data, style='Accent.TButton').pack(pady=15,
                                                                                                          ipady=8)

    def load_data(self):
        """Fetches pending tasks, runs JSD, and displays the schedule."""
        if not self.controller.current_user_id:
            return

        for item in self.schedule_list.get_children():
            self.schedule_list.delete(item)

        tasks = self.db.get_tasks(self.controller.current_user_id, completed=0)

        if not tasks:
            self.schedule_list.insert("", "end", values=("No pending tasks to schedule.", "", "", ""))
            self.profit_label.config(text="Total Potential Importance Score: 0")
            return

        schedule, total_profit = JSDScheduler.optimize_tasks(tasks)

        if not schedule:
            self.schedule_list.insert("", "end", values=("Could not generate schedule.", "", "", ""))
            self.profit_label.config(text="Total Potential Importance Score: 0")
            return

        for item in schedule:
            self.schedule_list.insert("", "end", values=(
                item['day'],
                item['title'],
                item['profit'],
                item['time_needed']
            ))

        self.profit_label.config(text=f"Total Potential Importance Score: {total_profit}")


class ReportFrame(BaseFrame):
    def __init__(self, parent, controller):
        super().__init__(parent, controller)
        self.create_nav_bar("Report")
        self.create_widgets()

    def create_widgets(self):
        content = ttk.Frame(self, padding=20)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text="Weekly Activity Report", style='Primary.TLabel').pack(pady=10)

        self.summary_label = ttk.Label(content, text="Loading summary...", font=("Arial", 14, "bold"))
        self.summary_label.pack(pady=10, anchor="w")

        ttk.Label(content, text="Last 7 Days Performance:", font=("Arial", 12)).pack(pady=5, anchor="w")

        # Treeview for detailed activity
        columns = ("Date", "Tasks Completed", "Time Spent (min)")
        self.report_list = ttk.Treeview(content, columns=columns, show="headings", height=10)

        for col in columns:
            self.report_list.heading(col, text=col)
            self.report_list.column(col, width=150, anchor="center")

        self.report_list.pack(fill="x", expand=False, pady=10)

        ttk.Label(content, text="Time Spent Visualization (Simple Text Bar Chart):", font=("Arial", 12)).pack(pady=10,
                                                                                                              anchor="w")
        self.chart_text = tk.Text(content, height=8, state='disabled', font=('Courier', 10), relief='flat',
                                  background='#f9f9f9')
        self.chart_text.pack(fill="both", expand=True)

    def load_data(self):
        """Fetches and displays weekly activity data."""
        if not self.controller.current_user_id:
            return

        for item in self.report_list.get_children():
            self.report_list.delete(item)

        activity_data = self.db.get_weekly_activity(self.controller.current_user_id)

        total_tasks = 0
        total_time = 0
        max_time = 1  # Prevent division by zero if there's no data

        for date, tasks, time in activity_data:
            self.report_list.insert("", "end", values=(date, tasks, time))
            total_tasks += tasks
            total_time += time
            if time > max_time:
                max_time = time

        # Update summary
        avg_tasks = total_tasks / 7 if total_tasks > 0 else 0
        summary = (
            f"Total Tasks Completed (Last 7 Days): {total_tasks}\n"
            f"Total Time Spent (Minutes): {total_time}\n"
            f"Average Tasks/Day (Last 7 Days): {avg_tasks:.1f}"
        )
        self.summary_label.config(text=summary)

        # Simple Bar Chart Visualization
        self.chart_text.config(state='normal')
        self.chart_text.delete("1.0", tk.END)

        chart_content = "Day | Time Spent (min)\n"
        chart_content += "--------------------\n"

        for date, tasks, time in activity_data:
            day_name = datetime.strptime(date, '%Y-%m-%d').strftime('%a')
            # Scale the bar length relative to the maximum time spent (max 50 chars)
            bar_length = int((time / max_time) * 50)
            chart_content += f"{day_name} | {'█' * bar_length} ({time})\n"

        self.chart_text.insert("1.0", chart_content)
        self.chart_text.config(state='disabled')


# --- 6. Application Entry Point ---
if __name__ == "__main__":
    app = RoutineSchedulerApp()
    app.mainloop()

