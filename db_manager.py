import psycopg2
from psycopg2 import sql
from PyQt6.QtWidgets import QMessageBox
import sys


class DatabaseManager:
    def __init__(self):
        self.conn = None
        self.connect()
        self.initialize_database()

    def connect(self):
        try:
            self.conn = psycopg2.connect(
                host="localhost",
                port="5432",
                user="postgres",
                password="mbpi"
            )
            self.conn.autocommit = True
            cursor = self.conn.cursor()
            cursor.execute("SELECT 1 FROM pg_database WHERE datname='helpdesk'")
            exists = cursor.fetchone()
            if not exists:
                cursor.execute("CREATE DATABASE helpdesk")
            self.conn.close()
            self.conn = psycopg2.connect(
                host="localhost",
                port="5432",
                user="postgres",
                password="mbpi",
                database="helpdesk"
            )
            self.conn.autocommit = True
        except Exception as e:
            print(f"DB Connection Error: {e}")
            QMessageBox.critical(None, "Database Error", str(e))
            sys.exit(1)

    def initialize_database(self):
        try:
            with self.conn.cursor() as cursor:
                # ... existing code ...

                # Create trigger function for display_id
                cursor.execute("""
                    CREATE OR REPLACE FUNCTION set_ticket_display_id()
                    RETURNS TRIGGER AS $$
                    DECLARE
                        prefix TEXT;
                        next_val INTEGER;
                    BEGIN
                        prefix := UPPER(SUBSTRING(NEW.category FROM 1 FOR 2));

                        -- Get next sequence value
                        EXECUTE format('SELECT nextval(''seq_%s'')', LOWER(prefix)) INTO next_val;

                        -- Set display_id (e.g., "HW-1001")
                        NEW.display_id := prefix || '-' || next_val;

                        RETURN NEW;
                    END;
                    $$ LANGUAGE plpgsql;
                """)

                # Check if trigger exists before creating
                cursor.execute("""
                    SELECT 1 FROM pg_trigger
                    WHERE tgname = 'ticket_display_id_trigger'
                    LIMIT 1
                """)
                trigger_exists = cursor.fetchone()

                if not trigger_exists:
                    cursor.execute("""
                        CREATE TRIGGER ticket_display_id_trigger
                        BEFORE INSERT ON tickets
                        FOR EACH ROW
                        EXECUTE FUNCTION set_ticket_display_id();
                    """)

                # ... rest of your initialization code ...
        except Exception as e:
            print(f"DB Init Error: {e}")
            sys.exit(1)

    def execute_query(self, query, params=None, fetch=False):
        try:
            with self.conn.cursor() as cursor:
                cursor.execute(query, params or [])
                if fetch:
                    return cursor.fetchall()
                self.conn.commit()
                return True
        except Exception as e:
            print(f"Query Error: {e}")
            self.conn.rollback()
            return False

    def migrate_existing_tickets(self):
        """Migrate existing tickets to use display IDs"""
        try:
            cursor = self.conn.cursor()

            # Get all tickets grouped by category
            cursor.execute("SELECT category FROM tickets WHERE display_id IS NULL GROUP BY category")
            categories = cursor.fetchall()

            for category in categories:
                cat = category[0]
                prefix = cat[:2].upper()

                # Get all tickets for this category ordered by creation date
                cursor.execute("""
                    SELECT ticket_id FROM tickets
                    WHERE category = %s AND display_id IS NULL
                    ORDER BY created_at
                """, (cat,))

                tickets = cursor.fetchall()

                # Update each ticket with sequential number
                for seq, (ticket_id,) in enumerate(tickets, 1):
                    # Get next sequence value
                    cursor.execute(f"SELECT nextval('seq_{prefix.lower()}')")
                    next_val = cursor.fetchone()[0]
                    display_id = f"{prefix}-{next_val}"

                    cursor.execute("""
                        UPDATE tickets
                        SET display_id = %s
                        WHERE ticket_id = %s
                    """, (display_id, ticket_id))

            self.conn.commit()
            return True
        except Exception as e:
            print(f"Migration Error: {e}")
            self.conn.rollback()
            return False

    def close(self):
        if self.conn:
            self.conn.close()