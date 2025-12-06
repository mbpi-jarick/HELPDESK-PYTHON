import sys
import uuid
import os
import re
import csv
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from pathlib import Path
import matplotlib

matplotlib.use('QtAgg')

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QComboBox, QTextEdit, QMessageBox, QHeaderView, QDialog, QFormLayout,
    QInputDialog, QFileDialog, QTabWidget, QProgressDialog, QGroupBox,
    QScrollArea, QSizePolicy, QFrame
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

# Import the database manager
from db_manager import DatabaseManager
from PyQt6.QtGui import QIcon, QColor

# =========================
# Configuration
# =========================
class Config:
    ATTACHMENTS_DIR = Path("helpdesk_attachments")
    EMAIL_SETTINGS = {
        'smtp_server': 'smtp.example.com',
        'smtp_port': 587,
        'sender_email': 'helpdesk@example.com',
        'sender_password': 'email_password',
        'use_tls': True
    }


# Initialize attachments directory
Config.ATTACHMENTS_DIR.mkdir(exist_ok=True)

# =========================
# StyleSheet
# =========================
STYLE = """
QWidget {
    font-family: Arial;
    font-size: 14px;
}
QPushButton {
    background-color: #0078D7;
    color: white;
    border-radius: 4px;
    padding: 8px 16px;
}
QPushButton:hover {
    background-color: #005A9E;
}
QLineEdit, QTextEdit, QComboBox {
    border: 1px solid #ccc;
    border-radius: 4px;
    padding: 6px 8px;
}
QTableWidget {
    gridline-color: #ddd;
}
QHeaderView::section {
    background-color: #f0f0f0;
    padding: 4px;
    border: 1px solid #ddd;
}
QTabWidget::pane {
    border: 1px solid #ccc;
}
QTabBar::tab {
    background: #e0e0e0;
    padding: 10px;
    margin: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}
QTabBar::tab:selected {
    background: #ffffff;
    font-weight: bold;
}
QLabel {
    padding: 4px;
}
QGroupBox {
    border: 1px solid #ccc;
    border-radius: 4px;
    margin-top: 10px;
    padding-top: 15px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 3px;
}
QScrollArea {
    border: none;
}
"""


# =========================
# Utility Functions
# =========================
def show_loading(message="Processing...", parent=None):
    progress = QProgressDialog(message, None, 0, 0, parent)
    progress.setWindowTitle("Please wait")
    progress.setWindowModality(Qt.WindowModality.WindowModal)
    progress.setCancelButton(None)
    progress.show()
    return progress


def save_attachments(files, ticket_id=None):
    saved_files = []
    for path in files:
        try:
            filename = os.path.basename(path)
            dest_dir = Config.ATTACHMENTS_DIR
            if ticket_id:
                dest_dir = dest_dir / str(ticket_id)
                dest_dir.mkdir(exist_ok=True)
            dest = dest_dir / f"{uuid.uuid4()}_{filename}"
            with open(path, 'rb') as fsrc, open(dest, 'wb') as fdst:
                fdst.write(fsrc.read())
            saved_files.append(str(dest))
        except Exception as e:
            print(f"Failed to save attachment {filename}: {e}")
    return ";".join(saved_files)


# =========================
# Email Service
# =========================
class EmailService:
    @staticmethod
    def send_email(recipient, subject, body):
        try:
            msg = MIMEMultipart()
            msg['From'] = Config.EMAIL_SETTINGS['sender_email']
            msg['To'] = recipient
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain'))

            with smtplib.SMTP(Config.EMAIL_SETTINGS['smtp_server'], Config.EMAIL_SETTINGS['smtp_port']) as server:
                if Config.EMAIL_SETTINGS['use_tls']:
                    server.starttls()
                server.login(Config.EMAIL_SETTINGS['sender_email'], Config.EMAIL_SETTINGS['sender_password'])
                server.send_message(msg)
            return True
        except Exception as e:
            print(f"Email Error: {e}")
            return False


# =========================
# Login Window
# =========================
class LoginWindow(QWidget):
    def __init__(self, db_manager, on_login_success):
        super().__init__()
        self.db_manager = db_manager
        self.on_login_success = on_login_success
        self.setup_ui()

    def setup_ui(self):
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Login")
        self.setFixedSize(350, 200)
        layout = QVBoxLayout()

        title_lbl = QLabel("Helpdesk Ticketing System")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("font-size: 20px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(title_lbl)

        form_layout = QFormLayout()
        self.username_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        form_layout.addRow("Username:", self.username_input)
        form_layout.addRow("Password:", self.password_input)

        layout.addLayout(form_layout)

        login_btn = QPushButton("Login")
        login_btn.clicked.connect(self.handle_login)
        layout.addWidget(login_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        self.setLayout(layout)

    def handle_login(self):
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        if not username or not password:
            QMessageBox.warning(self, "Input Error", "Please enter username and password.")
            return
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute(
                "SELECT user_id, username, full_name, role, email FROM users WHERE username=%s AND password=%s",
                (username, password))
            user = cursor.fetchone()
            if user:
                self.on_login_success({
                    'user_id': user[0],
                    'username': user[1],
                    'full_name': user[2],
                    'role': user[3],
                    'email': user[4]
                })
            else:
                QMessageBox.warning(self, "Login Failed", "Invalid credentials.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"DB Error: {e}")


# =========================
# User Management Dialog
# =========================
class UserManagementDialog(QDialog):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.setup_ui()
        self.load_users()

    def setup_ui(self):
        self.setStyleSheet(STYLE)
        self.setWindowTitle("User Management")
        self.setFixedSize(600, 400)

        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)

        # User Table
        self.users_table = QTableWidget()
        self.users_table.setColumnCount(5)
        self.users_table.setHorizontalHeaderLabels(['ID', 'Username', 'Full Name', 'Email', 'Role'])
        self.users_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.users_table.verticalHeader().setVisible(False)
        self.users_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.users_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        # Buttons
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add User")
        add_btn.clicked.connect(self.add_user)
        delete_btn = QPushButton("Delete User")
        delete_btn.clicked.connect(self.delete_user)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)

        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(delete_btn)
        btn_layout.addWidget(close_btn)

        layout.addWidget(self.users_table)
        layout.addLayout(btn_layout)

        scroll.setWidget(scroll_content)

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def load_users(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("SELECT user_id, username, full_name, email, role FROM users ORDER BY user_id")
            users = cursor.fetchall()
            self.users_table.setRowCount(0)
            for row_idx, (user_id, username, full_name, email, role) in enumerate(users):
                self.users_table.insertRow(row_idx)
                self.users_table.setItem(row_idx, 0, QTableWidgetItem(str(user_id)))
                self.users_table.setItem(row_idx, 1, QTableWidgetItem(username))
                self.users_table.setItem(row_idx, 2, QTableWidgetItem(full_name))
                self.users_table.setItem(row_idx, 3, QTableWidgetItem(email))
                self.users_table.setItem(row_idx, 4, QTableWidgetItem(role))
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to load users: {e}")

    def add_user(self):
        dlg = AddUserDialog(self.db_manager)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_users()

    def delete_user(self):
        selected = self.users_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Error", "Please select a user to delete.")
            return

        user_id = int(self.users_table.item(selected, 0).text())
        username = self.users_table.item(selected, 1).text()

        if username == 'admin':
            QMessageBox.warning(self, "Error", "Cannot delete admin user.")
            return

        reply = QMessageBox.question(
            self, "Confirm Delete",
            f"Delete user {username}? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                self.db_manager.execute_query("DELETE FROM users WHERE user_id=%s", (user_id,))
                self.load_users()
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to delete user: {e}")


# =========================
# Add User Dialog
# =========================
class AddUserDialog(QDialog):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.setup_ui()

    def setup_ui(self):
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Add New User")
        self.setFixedSize(400, 300)

        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)

        form_layout = QFormLayout()
        self.username_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.fullname_input = QLineEdit()
        self.email_input = QLineEdit()
        self.role_combo = QComboBox()
        self.role_combo.addItems(['admin', 'it_staff', 'employee'])
        self.department_input = QLineEdit()

        form_layout.addRow("Username:", self.username_input)
        form_layout.addRow("Password:", self.password_input)
        form_layout.addRow("Full Name:", self.fullname_input)
        form_layout.addRow("Email:", self.email_input)
        form_layout.addRow("Role:", self.role_combo)
        form_layout.addRow("Department:", self.department_input)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.save_user)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(form_layout)
        layout.addLayout(btn_layout)

        scroll.setWidget(scroll_content)

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def save_user(self):
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        full_name = self.fullname_input.text().strip()
        email = self.email_input.text().strip()
        role = self.role_combo.currentText()
        department = self.department_input.text().strip()

        if not all([username, password, full_name, email]):
            QMessageBox.warning(self, "Input Error", "All fields except department are required.")
            return

        try:
            query = """
                INSERT INTO users (username, password, full_name, email, role, department)
                VALUES (%s, %s, %s, %s, %s, %s)
            """
            params = (username, password, full_name, email, role, department or None)
            if self.db_manager.execute_query(query, params):
                QMessageBox.information(self, "Success", "User created successfully.")
                self.accept()
            else:
                QMessageBox.warning(self, "Error", "Failed to create user.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Database error: {e}")


# =========================
# Ticket Dialog (Create / Edit)
# =========================
class TicketDialog(QDialog):
    def __init__(self, db_manager, user_id, ticket_data=None):
        super().__init__()
        self.db_manager = db_manager
        self.user_id = user_id
        self.ticket_data = ticket_data
        self.selected_files = []
        self.setup_ui()

    def setup_ui(self):
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Create Ticket" if not self.ticket_data else "Edit Ticket")
        self.setFixedSize(600, 600)

        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)

        form_layout = QFormLayout()

        # Display ID label (read-only)
        self.display_id_label = QLabel()
        self.display_id_label.setVisible(bool(self.ticket_data))
        form_layout.addRow("Ticket ID:", self.display_id_label)

        self.title_edit = QLineEdit()
        self.category_combo = QComboBox()
        self.category_combo.addItems(
            ["Hardware Issue", "Software Issue", "Network Problem", "Email Problem", "Account Access", "Other"])
        self.priority_combo = QComboBox()
        self.priority_combo.addItems(["low", "medium", "high", "critical"])
        self.description_edit = QTextEdit()

        # Attachments section
        attachments_group = QGroupBox("Attachments")
        attachments_layout = QVBoxLayout()
        self.attach_btn = QPushButton("Add Attachments")
        self.attach_btn.clicked.connect(self.select_files)
        self.attach_label = QLabel("No files selected")
        self.attachments_list = QTextEdit()
        self.attachments_list.setReadOnly(True)

        attachments_layout.addWidget(self.attach_btn)
        attachments_layout.addWidget(self.attach_label)
        attachments_layout.addWidget(self.attachments_list)
        attachments_group.setLayout(attachments_layout)

        if self.ticket_data:
            self.display_id_label.setText(self.ticket_data['display_id'])
            self.title_edit.setText(self.ticket_data['title'])
            self.category_combo.setCurrentText(self.ticket_data['category'])
            self.priority_combo.setCurrentText(self.ticket_data['priority'])
            self.description_edit.setPlainText(self.ticket_data['description'])
            if self.ticket_data['attachments']:
                self.selected_files = self.ticket_data['attachments'].split(';')
                self.update_attachments_list()

        form_layout.addRow("Title:", self.title_edit)
        form_layout.addRow("Category:", self.category_combo)
        form_layout.addRow("Priority:", self.priority_combo)
        form_layout.addRow("Description:", self.description_edit)
        form_layout.addRow(attachments_group)

        btn_layout = QHBoxLayout()
        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self.save_ticket)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(form_layout)
        layout.addLayout(btn_layout)

        scroll.setWidget(scroll_content)

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files")
        if files:
            self.selected_files.extend(files)
            self.update_attachments_list()

    def update_attachments_list(self):
        if not self.selected_files:
            self.attach_label.setText("No files selected")
            self.attachments_list.clear()
            return

        self.attach_label.setText(f"{len(self.selected_files)} file(s) selected")
        self.attachments_list.setPlainText("\n".join(
            os.path.basename(f) for f in self.selected_files
        ))

    def save_ticket(self):
        title = self.title_edit.text().strip()
        category = self.category_combo.currentText()
        priority = self.priority_combo.currentText()
        description = self.description_edit.toPlainText().strip()

        if not title or not description:
            QMessageBox.warning(self, "Input Error", "Title and Description are required.")
            return

        # Save attachments
        attachments_paths = ""
        if self.selected_files:
            attachments_paths = save_attachments(self.selected_files,
                                                 self.ticket_data['ticket_id'] if self.ticket_data else None)

        try:
            cursor = self.db_manager.conn.cursor()

            if self.ticket_data:
                query = """
                    UPDATE tickets 
                    SET title=%s, category=%s, priority=%s, description=%s, 
                        attachments=%s, updated_at=CURRENT_TIMESTAMP
                    WHERE ticket_id=%s
                """
                params = (title, category, priority, description, attachments_paths, self.ticket_data['ticket_id'])
                cursor.execute(query, params)
            else:
                query = """
                    INSERT INTO tickets 
                    (title, description, category, priority, created_by, attachments)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING display_id
                """
                params = (title, description, category, priority, self.user_id, attachments_paths)
                cursor.execute(query, params)

                if not self.ticket_data:  # New ticket
                    display_id = cursor.fetchone()[0]
                    QMessageBox.information(self, "Success", f"Ticket created with ID: {display_id}")

            self.db_manager.conn.commit()
            self.log_history("Created" if not self.ticket_data else "Updated")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error: {e}")
            self.db_manager.conn.rollback()

    def log_history(self, action):
        try:
            query = "INSERT INTO ticket_history (ticket_id, user_id, action) VALUES (%s, %s, %s)"
            tid = self.ticket_data['ticket_id'] if self.ticket_data else None
            self.db_manager.execute_query(query, (tid, self.user_id, action))
        except:
            pass


# =========================
# Ticket Details Window
# =========================
class TicketDetailsWindow(QDialog):
    def __init__(self, db_manager, ticket_id, user_role, user_id, user_email):
        super().__init__()
        self.db_manager = db_manager
        self.ticket_id = ticket_id
        self.user_role = user_role
        self.user_id = user_id
        self.user_email = user_email
        self.resolution_files = []
        self.regular_files = []
        self.setup_ui()
        self.load_ticket_details()
        self.load_comments()

        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.reload_data)
        self.refresh_timer.start(30000)  # Refresh every 30 seconds

    def setup_ui(self):
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Ticket Details")
        self.setFixedSize(1000, 800)

        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)

        # Ticket Information Section
        self.info_layout = QFormLayout()
        layout.addLayout(self.info_layout)

        # Regular Attachments Section
        attachments_group = QGroupBox("Problem Attachments")
        attachments_layout = QVBoxLayout()
        self.attach_btn = QPushButton("Add Attachments")
        self.attach_btn.clicked.connect(self.add_attachments)
        self.attachments_list = QTextEdit()
        self.attachments_list.setReadOnly(True)
        self.view_attach_btn = QPushButton("View Attachment")
        self.view_attach_btn.clicked.connect(self.view_attachment)
        self.remove_attach_btn = QPushButton("Remove Attachment")
        self.remove_attach_btn.clicked.connect(self.remove_attachment)

        attachments_layout.addWidget(self.attach_btn)
        attachments_layout.addWidget(self.attachments_list)
        attachments_btn_layout = QHBoxLayout()
        attachments_btn_layout.addWidget(self.view_attach_btn)
        attachments_btn_layout.addWidget(self.remove_attach_btn)
        attachments_layout.addLayout(attachments_btn_layout)
        attachments_group.setLayout(attachments_layout)

        # Resolution Attachments Section
        resolution_group = QGroupBox("Resolution Evidence")
        resolution_layout = QVBoxLayout()
        self.resolution_attach_btn = QPushButton("Add Resolution Evidence")
        self.resolution_attach_btn.clicked.connect(self.add_resolution_attachment)
        self.resolution_attachments_list = QTextEdit()
        self.resolution_attachments_list.setReadOnly(True)
        self.view_resolution_btn = QPushButton("View Resolution Evidence")
        self.view_resolution_btn.clicked.connect(self.view_resolution_attachment)
        self.remove_resolution_btn = QPushButton("Remove Evidence")
        self.remove_resolution_btn.clicked.connect(self.remove_resolution_attachment)

        resolution_layout.addWidget(self.resolution_attach_btn)
        resolution_layout.addWidget(self.resolution_attachments_list)
        resolution_btn_layout = QHBoxLayout()
        resolution_btn_layout.addWidget(self.view_resolution_btn)
        resolution_btn_layout.addWidget(self.remove_resolution_btn)
        resolution_layout.addLayout(resolution_btn_layout)
        resolution_group.setLayout(resolution_layout)
        self.resolution_group = resolution_group

        # Comments Section
        comments_group = QGroupBox("Comments")
        comments_layout = QVBoxLayout()
        self.comments_table = QTableWidget()
        self.comments_table.setColumnCount(3)
        self.comments_table.setHorizontalHeaderLabels(["User", "Comment", "Date"])
        self.comments_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.comments_table.verticalHeader().setVisible(False)
        self.comments_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.comment_edit = QTextEdit()
        self.comment_edit.setPlaceholderText("Add your comment here...")
        self.add_comment_btn = QPushButton("Post Comment")
        self.add_comment_btn.clicked.connect(self.post_comment)

        comments_layout.addWidget(self.comments_table)
        comments_layout.addWidget(self.comment_edit)
        comments_layout.addWidget(self.add_comment_btn)
        comments_group.setLayout(comments_layout)

        # Action Buttons
        btn_layout = QHBoxLayout()
        self.btn_assign = QPushButton("Assign to Me")
        self.btn_assign.clicked.connect(self.assign_to_me)
        self.btn_assign_staff = QPushButton("Assign to Staff")
        self.btn_assign_staff.clicked.connect(self.assign_to_staff)
        self.btn_resolve = QPushButton("Mark as Resolved")
        self.btn_resolve.clicked.connect(self.mark_resolved)
        self.btn_close = QPushButton("Close Ticket")
        self.btn_close.clicked.connect(self.close_ticket)
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.clicked.connect(self.reload_data)

        btn_layout.addWidget(self.btn_assign)
        btn_layout.addWidget(self.btn_assign_staff)
        btn_layout.addWidget(self.btn_resolve)
        btn_layout.addWidget(self.btn_close)
        btn_layout.addWidget(self.btn_refresh)

        # Assemble all sections
        layout.addWidget(attachments_group)
        layout.addWidget(resolution_group)
        layout.addWidget(comments_group)
        layout.addLayout(btn_layout)

        scroll.setWidget(scroll_content)

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def load_ticket_details(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT t.display_id, t.ticket_id, t.title, t.description, t.status, t.priority, t.category,
                       t.created_at, t.updated_at, t.resolved_at, t.resolution,
                       t.attachments, t.resolution_attachments,
                       u1.full_name as created_by, u2.full_name as assigned_to,
                       u1.email as creator_email, u2.email as assignee_email,
                       t.created_by, t.assigned_to
                FROM tickets t
                LEFT JOIN users u1 ON t.created_by = u1.user_id
                LEFT JOIN users u2 ON t.assigned_to = u2.user_id
                WHERE t.ticket_id = %s
            """, (self.ticket_id,))
            row = cursor.fetchone()

            if not row:
                QMessageBox.warning(self, "Error", "Ticket not found.")
                self.reject()
                return

            self.ticket_data = {
                'display_id': row[0],
                'ticket_id': row[1],
                'title': row[2],
                'description': row[3],
                'status': row[4],
                'priority': row[5],
                'category': row[6],
                'created_at': row[7],
                'updated_at': row[8],
                'resolved_at': row[9],
                'resolution': row[10] if row[10] else "",
                'attachments': row[11] if row[11] else "",
                'resolution_attachments': row[12] if row[12] else "",
                'created_by': row[13] if row[13] else "N/A",
                'assigned_to': row[14] if row[14] else "Not assigned",
                'creator_email': row[15] if row[15] else "",
                'assignee_email': row[16] if row[16] else "",
                'created_by_id': row[17],
                'assigned_to_id': row[18]
            }

            # Clear previous info
            while self.info_layout.rowCount():
                self.info_layout.removeRow(0)

            # Populate ticket information
            self.info_layout.addRow("Ticket ID:", QLabel(self.ticket_data['display_id']))
            self.info_layout.addRow("UUID:", QLabel(str(self.ticket_data['ticket_id'])))
            self.info_layout.addRow("Title:", QLabel(self.ticket_data['title']))
            self.info_layout.addRow("Status:", QLabel(self.ticket_data['status'].replace('_', ' ').title()))
            self.info_layout.addRow("Priority:", QLabel(self.ticket_data['priority'].title()))
            self.info_layout.addRow("Category:", QLabel(self.ticket_data['category']))
            self.info_layout.addRow("Created By:", QLabel(self.ticket_data['created_by']))
            self.info_layout.addRow("Assigned To:", QLabel(self.ticket_data['assigned_to']))
            self.info_layout.addRow("Created At:", QLabel(self.ticket_data['created_at'].strftime('%Y-%m-%d %H:%M')))
            self.info_layout.addRow("Last Updated:", QLabel(self.ticket_data['updated_at'].strftime('%Y-%m-%d %H:%M')))

            if self.ticket_data['resolved_at']:
                self.info_layout.addRow("Resolved At:",
                                        QLabel(self.ticket_data['resolved_at'].strftime('%Y-%m-%d %H:%M')))

            if self.ticket_data['resolution']:
                lbl_res = QLabel(self.ticket_data['resolution'])
                lbl_res.setWordWrap(True)
                self.info_layout.addRow("Resolution:", lbl_res)

            lbl_desc = QLabel(self.ticket_data['description'])
            lbl_desc.setWordWrap(True)
            self.info_layout.addRow("Description:", lbl_desc)

            # Update attachments display
            self.update_attachments_display()
            self.update_resolution_attachments_display()
            self.update_ui_permissions()

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load ticket: {str(e)}")
            self.reject()

    def update_attachments_display(self):
        """Update the regular attachments display"""
        if self.ticket_data['attachments']:
            self.regular_files = [f for f in self.ticket_data['attachments'].split(';') if f]
            self.attachments_list.setPlainText("\n".join(os.path.basename(f) for f in self.regular_files))
        else:
            self.regular_files = []
            self.attachments_list.setPlainText("No attachments")

    def update_resolution_attachments_display(self):
        """Update the resolution attachments display"""
        if self.ticket_data['resolution_attachments']:
            self.resolution_files = [f for f in self.ticket_data['resolution_attachments'].split(';') if f]
            self.resolution_attachments_list.setPlainText("\n".join(os.path.basename(f) for f in self.resolution_files))
        else:
            self.resolution_files = []
            self.resolution_attachments_list.setPlainText("No resolution evidence")

    def update_ui_permissions(self):
        """Update UI elements based on user permissions and ticket status"""
        is_creator = self.user_id == self.ticket_data['created_by_id']
        is_assigned = self.user_id == self.ticket_data['assigned_to_id']
        is_admin = self.user_role == 'admin'
        status = self.ticket_data['status']

        # Regular attachments permissions
        allow_regular_attachments = (
                is_creator or
                is_admin or
                (is_assigned and status in ['open', 'in_progress'])
        )
        self.attach_btn.setVisible(allow_regular_attachments)
        self.remove_attach_btn.setVisible(allow_regular_attachments)

        # Resolution attachments permissions
        allow_resolution_attachments = (
                is_admin or
                (is_assigned and status in ['in_progress', 'resolved'])
        )
        self.resolution_attach_btn.setVisible(allow_resolution_attachments)
        self.remove_resolution_btn.setVisible(allow_resolution_attachments)
        self.resolution_group.setVisible(status in ['resolved', 'closed'] or allow_resolution_attachments)

        # Action buttons visibility
        self.btn_assign.setVisible((is_admin or self.user_role == 'it_staff') and not is_assigned)
        self.btn_assign_staff.setVisible(is_admin or self.user_role == 'it_staff')
        self.btn_resolve.setVisible((is_admin or is_assigned) and status != 'resolved' and status != 'closed')
        self.btn_close.setVisible((is_admin or is_assigned) and status == 'resolved')

    def add_attachments(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files to Attach")
        if files:
            try:
                saved_files = save_attachments(files, self.ticket_id)
                if not saved_files:
                    raise Exception("Failed to save attachments")

                current = self.ticket_data['attachments']
                updated = ";".join(filter(None, [current, *saved_files]))

                cursor = self.db_manager.conn.cursor()
                cursor.execute(
                    "UPDATE tickets SET attachments=%s, updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s",
                    (updated, self.ticket_id)
                )
                self.db_manager.conn.commit()
                self.log_history("Added problem attachments")
                self.load_ticket_details()
                QMessageBox.information(self, "Success", "Attachments added successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to add attachments: {str(e)}")
                self.db_manager.conn.rollback()

    def add_resolution_attachment(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Resolution Evidence")
        if files:
            try:
                saved_files = save_attachments(files, self.ticket_id)
                if not saved_files:
                    raise Exception("Failed to save evidence")

                current = self.ticket_data['resolution_attachments']
                updated = ";".join(filter(None, [current, *saved_files]))

                cursor = self.db_manager.conn.cursor()
                cursor.execute(
                    """UPDATE tickets 
                    SET resolution_attachments=%s, updated_at=CURRENT_TIMESTAMP 
                    WHERE ticket_id=%s""",
                    (updated, self.ticket_id)
                )
                self.db_manager.conn.commit()
                self.log_history("Added resolution evidence")
                self.load_ticket_details()
                QMessageBox.information(self, "Success", "Resolution evidence added successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to add evidence: {str(e)}")
                self.db_manager.conn.rollback()

    def remove_attachment(self):
        if not self.regular_files:
            QMessageBox.information(self, "Info", "No attachments to remove")
            return

        items = [os.path.basename(f) for f in self.regular_files]
        item, ok = QInputDialog.getItem(self, "Remove Attachment", "Select attachment to remove:", items, 0, False)

        if ok and item:
            try:
                # Find the full path of the selected file
                full_path = next(f for f in self.regular_files if item in f)

                # Update database
                updated_files = ";".join(f for f in self.regular_files if f != full_path)
                cursor = self.db_manager.conn.cursor()
                cursor.execute(
                    "UPDATE tickets SET attachments=%s WHERE ticket_id=%s",
                    (updated_files or None, self.ticket_id)
                )
                self.db_manager.conn.commit()

                # Delete physical file
                try:
                    os.remove(full_path)
                except OSError as e:
                    print(f"Warning: Could not delete file {full_path}: {str(e)}")

                self.log_history(f"Removed attachment: {item}")
                self.load_ticket_details()
                QMessageBox.information(self, "Success", "Attachment removed successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to remove attachment: {str(e)}")
                self.db_manager.conn.rollback()

    def remove_resolution_attachment(self):
        if not self.resolution_files:
            QMessageBox.information(self, "Info", "No resolution evidence to remove")
            return

        items = [os.path.basename(f) for f in self.resolution_files]
        item, ok = QInputDialog.getItem(self, "Remove Evidence", "Select evidence to remove:", items, 0, False)

        if ok and item:
            try:
                # Find the full path of the selected file
                full_path = next(f for f in self.resolution_files if item in f)

                # Update database
                updated_files = ";".join(f for f in self.resolution_files if f != full_path)
                cursor = self.db_manager.conn.cursor()
                cursor.execute(
                    "UPDATE tickets SET resolution_attachments=%s WHERE ticket_id=%s",
                    (updated_files or None, self.ticket_id)
                )
                self.db_manager.conn.commit()

                # Delete physical file
                try:
                    os.remove(full_path)
                except OSError as e:
                    print(f"Warning: Could not delete file {full_path}: {str(e)}")

                self.log_history(f"Removed resolution evidence: {item}")
                self.load_ticket_details()
                QMessageBox.information(self, "Success", "Evidence removed successfully.")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to remove evidence: {str(e)}")
                self.db_manager.conn.rollback()

    def view_attachment(self):
        if not self.regular_files:
            QMessageBox.information(self, "Info", "No attachments available")
            return

        if len(self.regular_files) == 1:
            os.startfile(self.regular_files[0])
        else:
            item, ok = QInputDialog.getItem(
                self, "View Attachment",
                "Select attachment to view:",
                [os.path.basename(f) for f in self.regular_files],
                0, False
            )
            if ok and item:
                file_path = next(f for f in self.regular_files if item in f)
                os.startfile(file_path)

    def view_resolution_attachment(self):
        if not self.resolution_files:
            QMessageBox.information(self, "Info", "No resolution evidence available")
            return

        if len(self.resolution_files) == 1:
            os.startfile(self.resolution_files[0])
        else:
            item, ok = QInputDialog.getItem(
                self, "View Evidence",
                "Select evidence to view:",
                [os.path.basename(f) for f in self.resolution_files],
                0, False
            )
            if ok and item:
                file_path = next(f for f in self.resolution_files if item in f)
                os.startfile(file_path)

    def load_comments(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT u.full_name, c.comment, c.created_at
                FROM ticket_comments c
                JOIN users u ON c.user_id = u.user_id
                WHERE c.ticket_id = %s
                ORDER BY c.created_at DESC
            """, (self.ticket_id,))

            comments = cursor.fetchall()
            self.comments_table.setRowCount(len(comments))

            for row_idx, (user, comment, created_at) in enumerate(comments):
                self.comments_table.setItem(row_idx, 0, QTableWidgetItem(user))
                self.comments_table.setItem(row_idx, 1, QTableWidgetItem(comment))
                self.comments_table.setItem(row_idx, 2,
                                            QTableWidgetItem(created_at.strftime('%Y-%m-%d %H:%M')))

            self.comments_table.resizeColumnsToContents()

        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to load comments: {str(e)}")

    def post_comment(self):
        comment = self.comment_edit.toPlainText().strip()
        if not comment:
            QMessageBox.warning(self, "Input Error", "Comment cannot be empty.")
            return

        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute(
                "INSERT INTO ticket_comments (ticket_id, user_id, comment) VALUES (%s, %s, %s)",
                (self.ticket_id, self.user_id, comment)
            )
            self.db_manager.conn.commit()

            self.log_history("Added comment")
            self.comment_edit.clear()
            self.load_comments()
            QMessageBox.information(self, "Success", "Comment added successfully.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to add comment: {str(e)}")
            self.db_manager.conn.rollback()

    def assign_to_me(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("SELECT assigned_to FROM tickets WHERE ticket_id=%s", (self.ticket_id,))
            assigned = cursor.fetchone()[0]
            if assigned and assigned != self.user_id:
                reply = QMessageBox.question(self, "Reassign?", "Reassign to you?",
                                             QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if reply != QMessageBox.StandardButton.Yes:
                    return
            cursor.execute(
                "UPDATE tickets SET assigned_to=%s, status='in_progress', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s",
                (self.user_id, self.ticket_id))
            self.db_manager.conn.commit()
            self.log_history("Assigned to me")
            QMessageBox.information(self, "Assigned", "Assigned to you.")
            self.load_ticket_details()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to assign: {str(e)}")

    def assign_to_staff(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("SELECT user_id, full_name, email FROM users WHERE role IN ('it_staff', 'admin')")
            staff_list = cursor.fetchall()
            if not staff_list:
                QMessageBox.information(self, "No Staff", "No staff available.")
                return
            names = [f"{name} (ID: {uid})" for uid, name, email in staff_list]
            selected_name, ok = QInputDialog.getItem(self, "Assign to Staff", "Select staff:", names, 0, False)
            if ok and selected_name:
                match = re.search(r'\(ID: (\d+)\)', selected_name)
                if match:
                    staff_id = int(match.group(1))
                    cursor.execute(
                        "UPDATE tickets SET assigned_to=%s, status='in_progress', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s",
                        (staff_id, self.ticket_id))
                    self.db_manager.conn.commit()

                    # Get staff email
                    staff_email = next((email for uid, name, email in staff_list if uid == staff_id), None)
                    if staff_email:
                        self.send_assignment_notification(staff_email)

                    self.log_history(f"Assigned to {selected_name}")
                    self.load_ticket_details()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to assign to staff: {str(e)}")

    def send_assignment_notification(self, staff_email):
        try:
            subject = f"New Ticket Assigned: {self.ticket_data['title']}"
            body = f"""Hello,

You have been assigned a new ticket:

Ticket ID: {self.ticket_data['display_id']}
Title: {self.ticket_data['title']}
Priority: {self.ticket_data['priority'].title()}
Category: {self.ticket_data['category']}

Please address this ticket promptly.

Thank you,
Helpdesk Team
"""
            EmailService.send_email(staff_email, subject, body)
        except Exception as e:
            print(f"Failed to send assignment notification: {str(e)}")

    def mark_resolved(self):
        res, ok = QInputDialog.getText(self, "Resolution", "Enter resolution details:")
        if ok and res.strip():
            try:
                resolution_files = ""
                if self.resolution_files:
                    resolution_files = save_attachments(self.resolution_files, self.ticket_id)

                cursor = self.db_manager.conn.cursor()
                cursor.execute("""
                    UPDATE tickets 
                    SET status='resolved', resolution=%s, resolved_at=CURRENT_TIMESTAMP, 
                        updated_at=CURRENT_TIMESTAMP, resolution_attachments=%s 
                    WHERE ticket_id=%s
                """, (res, resolution_files, self.ticket_id))
                self.db_manager.conn.commit()
                self.log_history("Marked as resolved")

                # Send email notification
                self.send_resolution_notification(res)

                QMessageBox.information(self, "Success", "Marked as resolved.")
                self.load_ticket_details()
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to resolve: {str(e)}")

    def send_resolution_notification(self, resolution_text):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("""
                SELECT u.email, u.full_name 
                FROM tickets t
                JOIN users u ON t.created_by = u.user_id
                WHERE t.ticket_id = %s
            """, (self.ticket_id,))
            creator_email, creator_name = cursor.fetchone()

            subject = f"Ticket Resolved: {self.ticket_data['title']} ({self.ticket_data['display_id']})"
            body = f"""Hello {creator_name},

Your ticket "{self.ticket_data['title']}" (ID: {self.ticket_data['display_id']}) has been resolved.

Resolution Details:
{resolution_text}

Thank you,
Helpdesk Team
"""
            EmailService.send_email(creator_email, subject, body)
        except Exception as e:
            print(f"Failed to send notification: {str(e)}")

    def close_ticket(self):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("UPDATE tickets SET status='closed', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s",
                           (self.ticket_id,))
            self.db_manager.conn.commit()
            self.log_history("Closed")
            QMessageBox.information(self, "Closed", "Ticket closed.")
            self.load_ticket_details()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to close: {str(e)}")

    def log_history(self, action):
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute(
                "INSERT INTO ticket_history (ticket_id, user_id, action) VALUES (%s, %s, %s)",
                (self.ticket_id, self.user_id, action)
            )
            self.db_manager.conn.commit()
        except Exception as e:
            print(f"Failed to log history: {str(e)}")

    def reload_data(self):
        self.load_ticket_details()
        self.load_comments()

    def closeEvent(self, event):
        if hasattr(self, 'refresh_timer'):
            self.refresh_timer.stop()
        super().closeEvent(event)


# =========================
# Dashboard Tab
# =========================

class DashboardTab(QWidget):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.setup_ui()
        self.load_metrics()

        # Refresh every 30 seconds
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.load_metrics)
        self.refresh_timer.start(30000)

    def setup_ui(self):
        self.setStyleSheet(STYLE)

        # Create scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        layout = QVBoxLayout(scroll_content)

        # Header with refresh button
        header = QHBoxLayout()
        title = QLabel("Dashboard Overview")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setIcon(QIcon.fromTheme("view-refresh"))
        refresh_btn.setToolTip("Refresh Dashboard")
        refresh_btn.clicked.connect(self.load_metrics)

        header.addWidget(title)
        header.addStretch()
        header.addWidget(refresh_btn)
        layout.addLayout(header)

        # Metrics cards
        metrics_layout = QHBoxLayout()
        metrics_layout.setSpacing(15)

        # Create metric cards
        self.metric_cards = {
            'total': self.create_metric_card("Total Tickets", "0", "#3498db"),
            'open': self.create_metric_card("Open", "0", "#e74c3c"),
            'progress': self.create_metric_card("In Progress", "0", "#f39c12"),
            'resolved': self.create_metric_card("Resolved", "0", "#2ecc71"),
            'closed': self.create_metric_card("Closed", "0", "#95a5a6")
        }

        for card in self.metric_cards.values():
            metrics_layout.addWidget(card)

        layout.addLayout(metrics_layout)

        # Charts section - now with tabs
        self.chart_tabs = QTabWidget()

        # Status Distribution Tab
        status_tab = QWidget()
        status_layout = QVBoxLayout(status_tab)
        self.status_chart = DashboardPieChart()
        status_layout.addWidget(self.status_chart)
        self.chart_tabs.addTab(status_tab, "Status Distribution")

        # Category Distribution Tab
        category_tab = QWidget()
        category_layout = QVBoxLayout(category_tab)
        self.category_chart = DashboardBarChart()
        category_layout.addWidget(self.category_chart)
        self.chart_tabs.addTab(category_tab, "By Category")

        # Priority Distribution Tab
        priority_tab = QWidget()
        priority_layout = QVBoxLayout(priority_tab)
        self.priority_chart = DashboardBarChart()
        priority_layout.addWidget(self.priority_chart)
        self.chart_tabs.addTab(priority_tab, "By Priority")

        # Time Series Tab
        timeseries_tab = QWidget()
        timeseries_layout = QVBoxLayout(timeseries_tab)
        self.timeseries_chart = DashboardTimeSeriesChart()
        timeseries_layout.addWidget(self.timeseries_chart)
        self.chart_tabs.addTab(timeseries_tab, "Ticket Trends")

        layout.addWidget(self.chart_tabs)

        # Recent activity section
        activity_group = QGroupBox("Recent Activity")
        activity_layout = QVBoxLayout()

        self.activity_table = QTableWidget()
        self.activity_table.setColumnCount(5)
        self.activity_table.setHorizontalHeaderLabels(["Ticket ID", "Action", "User", "Time", "Details"])
        self.activity_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.activity_table.verticalHeader().setVisible(False)
        self.activity_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.activity_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.activity_table.doubleClicked.connect(self.view_activity_ticket)


        activity_layout.addWidget(self.activity_table)
        activity_group.setLayout(activity_layout)
        layout.addWidget(activity_group)

        scroll.setWidget(scroll_content)

        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

    def create_metric_card(self, title, value, color):
        card = QWidget()
        card.setStyleSheet(f"""
            QWidget {{
                background: white;
                border-radius: 8px;
                border: 1px solid #ddd;
                padding: 15px;
            }}
            QLabel#title {{
                color: #7f8c8d;
                font-size: 14px;
            }}
            QLabel#value {{
                color: {color};
                font-size: 24px;
                font-weight: bold;
            }}
        """)

        layout = QVBoxLayout(card)
        title_label = QLabel(title)
        title_label.setObjectName("title")
        value_label = QLabel(value)
        value_label.setObjectName("value")
        value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addStretch()

        return card

    def load_metrics(self):
        try:
            cursor = self.db_manager.conn.cursor()

            # Load basic metrics
            cursor.execute("SELECT COUNT(*) FROM tickets")
            total = cursor.fetchone()[0]

            # Load status counts
            cursor.execute("SELECT status, COUNT(*) FROM tickets GROUP BY status")
            status_counts = {row[0]: row[1] for row in cursor.fetchall()}

            # Load category counts
            cursor.execute("SELECT category, COUNT(*) FROM tickets GROUP BY category")
            category_counts = dict(cursor.fetchall())

            # Load priority counts
            cursor.execute("SELECT priority, COUNT(*) FROM tickets GROUP BY priority")
            priority_counts = dict(cursor.fetchall())

            # Load time series data (last 30 days)
            cursor.execute("""
                SELECT date_trunc('day', created_at)::date as day, 
                       COUNT(*) as count,
                       SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) as open_count,
                       SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) as resolved_count
                FROM tickets
                WHERE created_at >= NOW() - INTERVAL '30 days'
                GROUP BY day
                ORDER BY day
            """)
            timeseries_data = cursor.fetchall()

            # Load recent activity
            cursor.execute("""
                SELECT t.display_id, h.action, u.full_name, h.timestamp, t.title
                FROM ticket_history h
                JOIN tickets t ON h.ticket_id = t.ticket_id
                JOIN users u ON h.user_id = u.user_id
                ORDER BY h.timestamp DESC
                LIMIT 20
            """)

            # Update all components
            self.update_metric_cards(total, status_counts)
            self.status_chart.update_data(status_counts)
            self.category_chart.update_data(category_counts, "Tickets by Category", "#3498db")
            self.priority_chart.update_data(priority_counts, "Tickets by Priority", "#9b59b6")
            self.timeseries_chart.update_data(timeseries_data)
            self.update_activity_table(cursor.fetchall())

        except Exception as e:
            QMessageBox.warning(self, "Refresh Error", f"Failed to refresh data: {str(e)}")

    def update_metric_cards(self, total, status_counts):
        self.metric_cards['total'].findChild(QLabel, "value").setText(str(total))
        self.metric_cards['open'].findChild(QLabel, "value").setText(str(status_counts.get('open', 0)))
        self.metric_cards['progress'].findChild(QLabel, "value").setText(str(status_counts.get('in_progress', 0)))
        self.metric_cards['resolved'].findChild(QLabel, "value").setText(str(status_counts.get('resolved', 0)))
        self.metric_cards['closed'].findChild(QLabel, "value").setText(str(status_counts.get('closed', 0)))

    def update_activity_table(self, activities):
        self.activity_table.setRowCount(0)
        for row_idx, (ticket_id, action, user, timestamp, title) in enumerate(activities):
            self.activity_table.insertRow(row_idx)
            self.activity_table.setItem(row_idx, 0, QTableWidgetItem(ticket_id))
            self.activity_table.setItem(row_idx, 1, QTableWidgetItem(action))
            self.activity_table.setItem(row_idx, 2, QTableWidgetItem(user))
            self.activity_table.setItem(row_idx, 3, QTableWidgetItem(timestamp.strftime('%Y-%m-%d %H:%M')))
            self.activity_table.setItem(row_idx, 4, QTableWidgetItem(title))

    def view_activity_ticket(self, index):
        row = index.row()
        ticket_id = self.activity_table.item(row, 0).text()

        # Find the main window
        parent = self.parent()
        while parent and not isinstance(parent, MainWindow):
            parent = parent.parent()

        if parent:
            parent.view_ticket_by_display_id(ticket_id)


class DashboardPieChart(QWidget):
    def __init__(self):
        super().__init__()
        self.figure = Figure(figsize=(5, 4), tight_layout=True)
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111)

        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

    def update_data(self, data):
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        # Prepare data
        labels = [k.replace('_', ' ').title() for k in data.keys()]
        sizes = list(data.values())
        colors = ['#e74c3c', '#3498db', '#f39c12', '#2ecc71', '#9b59b6']
        explode = [0.05] * len(labels)  # Slight separation between slices

        # Create pie chart
        wedges, texts, autotexts = ax.pie(
            sizes,
            explode=explode,
            labels=labels,
            colors=colors,
            autopct='%1.1f%%',
            startangle=90,
            wedgeprops={'linewidth': 1, 'edgecolor': 'white'},
            textprops={'fontsize': 10}
        )

        # Equal aspect ratio ensures pie is drawn as a circle
        ax.axis('equal')
        ax.set_title('Ticket Status Distribution', pad=20, fontsize=12)

        # Add legend
        ax.legend(
            wedges,
            labels,
            title="Statuses",
            loc="center left",
            bbox_to_anchor=(1, 0, 0.5, 1)
        )

        self.canvas.draw()


class DashboardBarChart(QWidget):
    def __init__(self):
        super().__init__()
        self.figure = Figure(figsize=(5, 4), tight_layout=True)
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111)

        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

    def update_data(self, data, title="", color="#3498db"):
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        categories = list(data.keys())
        counts = list(data.values())

        # Create bar chart
        bars = ax.bar(categories, counts, color=color)
        ax.set_title(title, fontsize=12)
        ax.set_ylabel('Count', fontsize=10)

        # Rotate x-axis labels
        ax.set_xticks(range(len(categories)))
        ax.set_xticklabels(categories, rotation=45, ha='right', fontsize=10)

        # Add value labels on top of bars
        for bar in bars:
            height = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2.,
                height,
                f'{height}',
                ha='center',
                va='bottom',
                fontsize=10
            )

        # Add grid lines
        ax.yaxis.grid(True, linestyle='--', alpha=0.7)
        ax.set_axisbelow(True)

        self.canvas.draw()


class DashboardTimeSeriesChart(QWidget):
    def __init__(self):
        super().__init__()
        self.figure = Figure(figsize=(5, 4), tight_layout=True)
        self.canvas = FigureCanvas(self.figure)
        self.ax = self.figure.add_subplot(111)

        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

    def update_data(self, data):
        self.figure.clear()
        ax = self.figure.add_subplot(111)

        # Prepare data
        dates = [row[0] for row in data]
        total_counts = [row[1] for row in data]
        open_counts = [row[2] for row in data]
        resolved_counts = [row[3] for row in data]

        # Create line plot
        ax.plot(dates, total_counts, label='Total Tickets', color='#3498db', marker='o')
        ax.plot(dates, open_counts, label='Open Tickets', color='#e74c3c', marker='o')
        ax.plot(dates, resolved_counts, label='Resolved Tickets', color='#2ecc71', marker='o')

        # Formatting
        ax.set_title('Ticket Trends (Last 30 Days)', fontsize=12)
        ax.set_ylabel('Number of Tickets', fontsize=10)
        ax.xaxis.set_tick_params(rotation=45)

        # Add grid and legend
        ax.grid(True, linestyle='--', alpha=0.7)
        ax.legend(fontsize=10)

        # Format dates on x-axis
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%b %d'))

        self.canvas.draw()

# =========================
# Main Window with Tabs
# =========================
class MainWindow(QMainWindow):
    def __init__(self, db_manager, user_data):
        super().__init__()
        self.db_manager = db_manager
        self.user_data = user_data
        self.page_number = 0
        self.page_size = 10
        self.setWindowTitle("Masterbatch Philippines Inc - Helpdesk System - BUILD: 2025-001 : IT-JARICK")
        self.setMinimumSize(1000, 700)
        self.showMaximized()
        self.setup_ui()
        self.tabs.setCurrentIndex(1)  # Index 1 corresponds to the Dashboard tab


    def setup_ui(self):
        self.setStyleSheet(STYLE)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout()

        # Top bar
        top_bar = QHBoxLayout()
        welcome_lbl = QLabel(f"Welcome, {self.user_data['full_name']} ({self.user_data['role'].replace('_', ' ')})")
        welcome_lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
        top_bar.addWidget(welcome_lbl)
        top_bar.addStretch()

        # Add user management button for admins
        if self.user_data['role'] == 'admin':
            user_btn = QPushButton("Manage Users")
            user_btn.clicked.connect(self.manage_users)
            top_bar.addWidget(user_btn)

        logout_btn = QPushButton("Logout")
        logout_btn.clicked.connect(self.logout)
        top_bar.addWidget(logout_btn)
        layout.addLayout(top_bar)

        # Tabs
        self.tabs = QTabWidget()
        self.ticket_tab = QWidget()
        self.dashboard_tab = DashboardTab(self.db_manager)
        self.tabs.addTab(self.ticket_tab, "Tickets")
        self.tabs.addTab(self.dashboard_tab, "Dashboard")
        layout.addWidget(self.tabs)

        # Setup Ticket Tab
        self.setup_ticket_tab()

        central_widget.setLayout(layout)

        # Auto-refresh
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.load_tickets)
        self.refresh_timer.start(6000)

    def setup_ticket_tab(self):
        layout = QVBoxLayout()

        # Filters
        filters_layout = QHBoxLayout()
        self.status_filter = QComboBox()
        self.status_filter.addItems(['All', 'Open', 'In Progress', 'Resolved', 'Closed'])
        self.priority_filter = QComboBox()
        self.priority_filter.addItems(['All', 'Low', 'Medium', 'High', 'Critical'])
        self.category_filter = QComboBox()
        self.category_filter.addItems(
            ['All', 'Hardware Issue', 'Software Issue', 'Network Problem', 'Email Problem', 'Account Access', 'Other'])
        self.view_filter = QComboBox()
        self.view_filter.addItems(['All', 'My Tickets', 'Assigned Tickets'])
        apply_btn = QPushButton("Apply Filters")
        apply_btn.clicked.connect(self.load_tickets)

        filters_layout.addWidget(QLabel("Status:"))
        filters_layout.addWidget(self.status_filter)
        filters_layout.addWidget(QLabel("Priority:"))
        filters_layout.addWidget(self.priority_filter)
        filters_layout.addWidget(QLabel("Category:"))
        filters_layout.addWidget(self.category_filter)
        filters_layout.addWidget(QLabel("View:"))
        filters_layout.addWidget(self.view_filter)
        filters_layout.addWidget(apply_btn)

        # Search
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search tickets...")
        search_btn = QPushButton("Search")
        search_btn.clicked.connect(self.load_tickets)
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(search_btn)

        # Tickets Table
        self.tickets_table = QTableWidget()
        self.tickets_table.setColumnCount(8)
        self.tickets_table.setHorizontalHeaderLabels(
            ['Ticket ID', 'Title', 'Status', 'Priority', 'Category', 'Created', 'Assigned To', 'UUID'])
        self.tickets_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tickets_table.verticalHeader().setVisible(False)
        self.tickets_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tickets_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tickets_table.doubleClicked.connect(self.view_ticket_details)

        # Hide UUID column by default
        self.tickets_table.setColumnHidden(7, True)

        # Buttons
        btn_layout = QHBoxLayout()
        new_ticket_btn = QPushButton("New Ticket")
        new_ticket_btn.clicked.connect(self.create_ticket)
        export_btn = QPushButton("Export to CSV")
        export_btn.clicked.connect(self.export_tickets)
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_tickets)

        # Only show bulk operations to admins and IT staff
        if self.user_data['role'] in ['admin', 'it_staff']:
            bulk_close_btn = QPushButton("Bulk Close")
            bulk_close_btn.clicked.connect(self.bulk_close_tickets)
            bulk_assign_btn = QPushButton("Bulk Assign")
            bulk_assign_btn.clicked.connect(self.bulk_assign_tickets)
            btn_layout.addWidget(bulk_close_btn)
            btn_layout.addWidget(bulk_assign_btn)

        btn_layout.addWidget(new_ticket_btn)
        btn_layout.addWidget(export_btn)
        btn_layout.addWidget(refresh_btn)

        # Assemble
        layout.addLayout(filters_layout)
        layout.addLayout(search_layout)
        layout.addWidget(self.tickets_table)
        layout.addLayout(btn_layout)
        self.ticket_tab.setLayout(layout)
        self.load_tickets()

    def manage_users(self):
        dlg = UserManagementDialog(self.db_manager)
        dlg.exec()

    def load_tickets(self):
        # Build filters
        filters = []
        params = []

        status_map = {'All': None, 'Open': 'open', 'In Progress': 'in_progress',
                      'Resolved': 'resolved', 'Closed': 'closed'}
        stext = self.status_filter.currentText()
        if status_map.get(stext):
            filters.append("t.status=%s")
            params.append(status_map[stext])
        pri_map = {'All': None, 'Low': 'low', 'Medium': 'medium', 'High': 'high', 'Critical': 'critical'}
        ptext = self.priority_filter.currentText()
        if pri_map.get(ptext):
            filters.append("t.priority=%s")
            params.append(pri_map[ptext])
        ctext = self.category_filter.currentText()
        if ctext != 'All':
            filters.append("t.category=%s")
            params.append(ctext)
        view_mode = self.view_filter.currentText()
        if view_mode == 'My Tickets':
            filters.append("t.created_by=%s")
            params.append(self.user_data['user_id'])
        elif view_mode == 'Assigned Tickets' and self.user_data['role'] in ['admin', 'it_staff']:
            filters.append("t.assigned_to=%s")
            params.append(self.user_data['user_id'])

        search_text = self.search_input.text().strip()
        if search_text:
            filters.append("(t.title ILIKE %s OR t.description ILIKE %s OR t.display_id ILIKE %s)")
            like_pattern = f"%{search_text}%"
            params.extend([like_pattern, like_pattern, like_pattern])

        query = """
            SELECT t.display_id, t.title, t.status, t.priority, t.category, 
                   t.created_at, u.full_name as assigned_to, t.ticket_id
            FROM tickets t
            LEFT JOIN users u ON t.assigned_to=u.user_id
        """
        if filters:
            query += " WHERE " + " AND ".join(filters)
        query += " ORDER BY t.created_at DESC"

        try:
            cur = self.db_manager.conn.cursor()
            cur.execute(query, params)
            tickets = cur.fetchall()
            self.populate_tickets_table(tickets)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to load tickets: {e}")

    def populate_tickets_table(self, tickets):
        self.tickets_table.setRowCount(0)

        # Define color scheme with safe defaults
        priority_colors = {
            'critical': {'bg': '#ff4757', 'text': 'black'},
            'high': {'bg': '#ff7f50', 'text': 'black'},
            'medium': {'bg': '#ffd700', 'text': 'black'},
            'low': {'bg': '#7bed9f', 'text': 'black'},
            None: {'bg': 'black', 'text': 'black'}  # Default for missing priority
        }

        status_colors = {
            'open': {'bg': 'white', 'text': 'black'},
            'in_progress': {'bg': 'white', 'text': 'black'},
            'resolved': {'bg': '#70a1ff', 'text': 'black'},
            'closed': {'bg': '#dfe4ea', 'text': '#57606f'},
            None: {'bg': 'white', 'text': 'black'}  # Default for missing status
        }

        # Safely load priority icons with fallback
        priority_icons = {}
        try:
            priority_icons = {
                'critical': QIcon('icons/critical.png'),
                'high': QIcon('icons/high.png'),
                'medium': QIcon('icons/medium.png'),
                'low': QIcon('icons/low.png')
            }
        except Exception as e:
            print(f"Error loading icons: {e}")
            # Create simple fallback icons
            priority_icons = {
                'critical': self.create_text_icon("!", Qt.GlobalColor.red),
                'high': self.create_text_icon("H", Qt.GlobalColor.darkRed),
                'medium': self.create_text_icon("M", Qt.GlobalColor.darkYellow),
                'low': self.create_text_icon("L", Qt.GlobalColor.darkGreen)
            }

        for row_idx, row_data in enumerate(tickets):
            self.tickets_table.insertRow(row_idx)

            # Safely unpack with defaults
            display_id = row_data[0] if len(row_data) > 0 else ""
            title = row_data[1] if len(row_data) > 1 else ""
            status = row_data[2].lower() if len(row_data) > 2 and row_data[2] else "open"
            priority = row_data[3].lower() if len(row_data) > 3 and row_data[3] else None
            category = row_data[4] if len(row_data) > 4 else ""
            created_at = row_data[5] if len(row_data) > 5 else datetime.now()
            assigned_to = row_data[6] if len(row_data) > 6 else "Unassigned"
            ticket_id = row_data[7] if len(row_data) > 7 else ""

            # Safely get status and priority keys
            status_key = status.lower() if status else "open"
            priority_key = priority.lower() if priority else None

            # Determine colors - prioritize status colors for resolved/closed
            if status_key in ['resolved', 'closed']:
                colors = status_colors.get(status_key, status_colors[None])
            else:
                colors = priority_colors.get(priority_key, priority_colors[None])

            # Create items for each column
            columns = [
                display_id,
                title,
                status.replace('_', ' ').title(),
                priority.title() if priority else 'None',
                category,
                created_at.strftime('%Y-%m-%d %H:%M') if hasattr(created_at, 'strftime') else str(created_at),
                assigned_to,
                str(ticket_id)
            ]

            for col, value in enumerate(columns):
                item = QTableWidgetItem(str(value))

                # Apply styling
                item.setBackground(QColor(colors['bg']))
                item.setForeground(QColor(colors['text']))

                # Make non-editable
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

                # Add priority icon to priority column
                if col == 3 and priority_key in priority_icons:
                    item.setIcon(priority_icons[priority_key])

                # Special formatting for dates
                if col == 5:  # Created at column
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.tickets_table.setItem(row_idx, col, item)

        # Adjust column widths
        self.tickets_table.resizeColumnsToContents()
        self.tickets_table.setColumnWidth(1, 250)  # Title column wider
        self.tickets_table.setColumnHidden(7, True)  # Hide UUID column

    def create_text_icon(self, text, color):
        """Create a simple text-based icon as fallback"""
        pixmap = QPixmap(16, 16)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setPen(QColor(color))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, text)
        painter.end()

        return QIcon(pixmap)

    def create_ticket(self):
        dlg = TicketDialog(self.db_manager, self.user_data['user_id'])
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_tickets()

    def view_ticket_details(self, index):
        row = index.row()
        ticket_id = self.tickets_table.item(row, 7).text()  # Get UUID from hidden column

        dlg = TicketDetailsWindow(
            self.db_manager,
            ticket_id,
            self.user_data['role'],
            self.user_data['user_id'],
            self.user_data['email']
        )
        dlg.exec()

    def bulk_close_tickets(self):
        rows = self.get_selected_rows()
        if not rows:
            QMessageBox.warning(self, "No Selection", "Select tickets to close.")
            return
        reply = QMessageBox.question(self, "Confirm", "Close selected tickets?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            progress = show_loading("Closing tickets...", self)
            try:
                for r in rows:
                    tid = self.tickets_table.item(r, 7).text()  # Get UUID from hidden column
                    self.db_manager.execute_query(
                        "UPDATE tickets SET status='closed', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s", (tid,))
                    self.log_bulk(tid, "Bulk Closed")
                self.load_tickets()
            except:
                QMessageBox.warning(self, "Error", "Failed to close some tickets.")
            finally:
                progress.close()

    def bulk_assign_tickets(self):
        rows = self.get_selected_rows()
        if not rows:
            QMessageBox.warning(self, "No Selection", "Select tickets to assign.")
            return
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("SELECT user_id, full_name, email FROM users WHERE role IN ('it_staff', 'admin')")
            staff_list = cursor.fetchall()
            if not staff_list:
                QMessageBox.information(self, "No Staff", "No staff available for assignment.")
                return
            names = [f"{name} (ID: {uid})" for uid, name, email in staff_list]
            sel_name, ok = QInputDialog.getItem(self, "Assign to Staff", "Select staff:", names, 0, False)
            if ok:
                match = re.search(r'\(ID: (\d+)\)', sel_name)
                if match:
                    staff_id = int(match.group(1))
                    staff_email = next((email for uid, name, email in staff_list if uid == staff_id), None)

                    for r in rows:
                        tid = self.tickets_table.item(r, 7).text()  # Get UUID from hidden column
                        self.db_manager.execute_query(
                            "UPDATE tickets SET assigned_to=%s, status='in_progress', updated_at=CURRENT_TIMESTAMP WHERE ticket_id=%s",
                            (staff_id, tid))
                        self.log_bulk(tid, f"Bulk Assigned to {sel_name}")

                    # Send notification
                    if staff_email:
                        subject = "Multiple Tickets Assigned"
                        body = f"""Hello,

You have been assigned {len(rows)} new tickets.

Please check your ticket queue to address them.

Thank you,
Helpdesk Team
"""
                        EmailService.send_email(staff_email, subject, body)

                    self.load_tickets()
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to assign tickets: {e}")

    def export_tickets(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Save Tickets", "", "CSV Files (*.csv)")
        if filename:
            progress = show_loading("Exporting tickets...", self)
            try:
                # Use same filters as current view
                filters, params = self.build_filters_for_export()
                query = """
                    SELECT t.display_id, t.title, t.status, t.priority, t.category, t.created_at, u.full_name as assigned_to
                    FROM tickets t
                    LEFT JOIN users u ON t.assigned_to=u.user_id
                """
                if filters:
                    query += " WHERE " + " AND ".join(filters)
                query += " ORDER BY t.created_at DESC"
                cur = self.db_manager.conn.cursor()
                cur.execute(query, params)
                rows = cur.fetchall()
                with open(filename, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow(['Ticket ID', 'Title', 'Status', 'Priority', 'Category', 'Created', 'Assigned To'])
                    writer.writerows(rows)
                QMessageBox.information(self, "Export", "Tickets exported successfully.")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Failed to export: {e}")
            finally:
                progress.close()

    def build_filters_for_export(self):
        filters = []
        params = []

        status_map = {'All': None, 'Open': 'open', 'In Progress': 'in_progress', 'Resolved': 'resolved',
                      'Closed': 'closed'}
        stext = self.status_filter.currentText()
        if status_map.get(stext):
            filters.append("t.status=%s")
            params.append(status_map[stext])
        pri_map = {'All': None, 'Low': 'low', 'Medium': 'medium', 'High': 'high', 'Critical': 'critical'}
        ptext = self.priority_filter.currentText()
        if pri_map.get(ptext):
            filters.append("t.priority=%s")
            params.append(pri_map[ptext])
        ctext = self.category_filter.currentText()
        if ctext != 'All':
            filters.append("t.category=%s")
            params.append(ctext)
        view_mode = self.view_filter.currentText()
        if view_mode == 'My Tickets':
            filters.append("t.created_by=%s")
            params.append(self.user_data['user_id'])
        elif view_mode == 'Assigned Tickets' and self.user_data['role'] in ['admin', 'it_staff']:
            filters.append("t.assigned_to=%s")
            params.append(self.user_data['user_id'])
        search_text = self.search_input.text().strip()
        if search_text:
            filters.append("(t.title ILIKE %s OR t.description ILIKE %s OR t.display_id ILIKE %s)")
            like_pattern = f"%{search_text}%"
            params.extend([like_pattern, like_pattern, like_pattern])
        return filters, params

    def get_selected_rows(self):
        selected_rows = set()
        for index in self.tickets_table.selectionModel().selectedRows():
            selected_rows.add(index.row())
        return list(selected_rows)

    def log_bulk(self, tid, action):
        try:
            self.db_manager.execute_query(
                "INSERT INTO ticket_history (ticket_id, user_id, action) VALUES (%s, %s, %s)",
                (tid, self.user_data['user_id'], action)
            )
        except:
            pass

    def logout(self):
        reply = QMessageBox.question(
            self, "Logout",
            "Are you sure you want to logout?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.hide()
            self.parent().show()

    def closeEvent(self, event):
        if hasattr(self, 'refresh_timer'):
            self.refresh_timer.stop()
        super().closeEvent(event)

    def view_ticket_by_display_id(self, display_id):
        """View ticket details by display ID"""
        try:
            cursor = self.db_manager.conn.cursor()
            cursor.execute("SELECT ticket_id FROM tickets WHERE display_id = %s", (display_id,))
            result = cursor.fetchone()

            if result:
                ticket_id = result[0]
                dlg = TicketDetailsWindow(
                    self.db_manager,
                    ticket_id,
                    self.user_data['role'],
                    self.user_data['user_id'],
                    self.user_data['email']
                )
                dlg.exec()
            else:
                QMessageBox.warning(self, "Not Found", f"Ticket {display_id} not found.")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Failed to find ticket: {str(e)}")


# =========================
# Run Application
# =========================
if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyleSheet("""
            QWidget { background-color: white; color: black; }
        """)
    #app.setStyleSheet(STYLE)
    db_manager = DatabaseManager()

    # Check if we need to migrate existing tickets
    cursor = db_manager.conn.cursor()
    cursor.execute("SELECT 1 FROM tickets WHERE display_id IS NULL LIMIT 1")
    if cursor.fetchone():
        reply = QMessageBox.question(
            None, "Migration Needed",
            "Existing tickets need to be migrated to the new ID system. Migrate now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            progress = show_loading("Migrating tickets...")
            try:
                if db_manager.migrate_existing_tickets():
                    QMessageBox.information(None, "Success", "Ticket migration completed successfully.")
                else:
                    QMessageBox.warning(None, "Error", "Ticket migration failed.")
            finally:
                progress.close()

    main_window_holder = [None]


    def start_app(user_data):
        main_window_holder[0] = MainWindow(db_manager, user_data)
        main_window_holder[0].show()
        login_win.hide()

        def on_main_close():
            db_manager.close()
            QApplication.quit()

        main_window_holder[0].destroyed.connect(on_main_close)


    login_win = LoginWindow(db_manager, start_app)
    login_win.show()

    sys.exit(app.exec())