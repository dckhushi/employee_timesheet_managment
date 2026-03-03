import streamlit as st
import pandas as pd
import sqlite3
from datetime import datetime, date, timedelta
import calendar
import plotly.express as px

# Initialize session state
if 'logged_in' not in st.session_state:
    st.session_state.logged_in = False
if 'user_type' not in st.session_state:
    st.session_state.user_type = None
if 'current_page' not in st.session_state:
    st.session_state.current_page = 'login'

# Database initialization
def init_db():
    conn = sqlite3.connect('employee_management.db')
    c = conn.cursor()
    
    # Create tables
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            user_type TEXT NOT NULL
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS employees (
            emp_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            name TEXT NOT NULL,
            age INTEGER,
            role TEXT,
            department TEXT,
            joining_date DATE,
            FOREIGN KEY (username) REFERENCES users(username)
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_id INTEGER,
            date DATE,
            punch_in DATETIME,
            punch_out DATETIME,
            overtime INTEGER DEFAULT 0,
            FOREIGN KEY (emp_id) REFERENCES employees(emp_id)
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS leaves (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_id INTEGER,
            start_date DATE,
            end_date DATE,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            FOREIGN KEY (emp_id) REFERENCES employees(emp_id)
        )
    ''')
    
    # Insert default admin if not exists
    c.execute('INSERT OR IGNORE INTO users (username, password, user_type) VALUES (?, ?, ?)',
              ('admin', 'admin123', 'admin'))
    
    conn.commit()
    conn.close()

# Database helper functions
def get_db_connection():
    return sqlite3.connect('employee_management.db')

def get_employee_summary(month=None, year=None):
    conn = get_db_connection()
    if month and year:
        query = '''
            WITH monthly_hours AS (
                SELECT 
                    e.emp_id,
                    e.name,
                    e.department,
                    strftime('%Y-%m', a.date) as month,
                    SUM(ROUND((julianday(a.punch_out) - julianday(a.punch_in)) * 24, 2)) as total_hours,
                    SUM(a.overtime) as total_overtime,
                    COUNT(DISTINCT CASE WHEN a.overtime > 0 THEN a.date END) as overtime_days
                FROM employees e
                LEFT JOIN attendance a ON e.emp_id = a.emp_id
                WHERE strftime('%Y-%m', a.date) = ?
                GROUP BY e.emp_id, e.name, e.department, month
            ),
            monthly_leaves AS (
                SELECT 
                    e.emp_id,
                    COUNT(*) as leaves_taken
                FROM employees e
                LEFT JOIN leaves l ON e.emp_id = l.emp_id
                WHERE strftime('%Y-%m', l.start_date) = ?
                AND l.status = 'approved'
                GROUP BY e.emp_id
            )
            SELECT 
                mh.name,
                mh.department,
                ROUND(mh.total_hours, 2) as total_hours,
                COALESCE(ml.leaves_taken, 0) as leaves_taken,
                mh.total_overtime,
                mh.overtime_days
            FROM monthly_hours mh
            LEFT JOIN monthly_leaves ml ON mh.emp_id = ml.emp_id
            ORDER BY mh.total_hours DESC
        '''
        df = pd.read_sql_query(query, conn, params=[f"{year}-{month:02d}", f"{year}-{month:02d}"])
    else:
        query = '''
            WITH employee_hours AS (
                SELECT 
                    e.emp_id,
                    e.name,
                    e.department,
                    SUM(ROUND((julianday(a.punch_out) - julianday(a.punch_in)) * 24, 2)) as total_hours,
                    SUM(a.overtime) as total_overtime,
                    COUNT(DISTINCT CASE WHEN a.overtime > 0 THEN a.date END) as overtime_days
                FROM employees e
                LEFT JOIN attendance a ON e.emp_id = a.emp_id
                GROUP BY e.emp_id, e.name, e.department
            ),
            employee_leaves AS (
                SELECT 
                    e.emp_id,
                    COUNT(*) as leaves_taken
                FROM employees e
                LEFT JOIN leaves l ON e.emp_id = l.emp_id
                WHERE l.status = 'approved'
                GROUP BY e.emp_id
            )
            SELECT 
                eh.name,
                eh.department,
                ROUND(eh.total_hours, 2) as total_hours,
                COALESCE(el.leaves_taken, 0) as leaves_taken,
                eh.total_overtime,
                eh.overtime_days
            FROM employee_hours eh
            LEFT JOIN employee_leaves el ON eh.emp_id = el.emp_id
            ORDER BY eh.total_hours DESC
        '''
        df = pd.read_sql_query(query, conn)
    conn.close()
    return df

def get_employee_details(emp_id=None, month=None, year=None):
    conn = get_db_connection()
    if emp_id:
        query = '''
            SELECT 
                e.name,
                a.date,
                time(a.punch_in) as punch_in,
                time(a.punch_out) as punch_out,
                ROUND((julianday(a.punch_out) - julianday(a.punch_in)) * 24, 2) as hours_worked,
                a.overtime
            FROM employees e
            LEFT JOIN attendance a ON e.emp_id = a.emp_id
            WHERE e.emp_id = ?
            AND strftime('%Y-%m', a.date) = ?
            ORDER BY a.date DESC
        '''
        attendance_df = pd.read_sql_query(query, conn, params=[emp_id, f"{year}-{month:02d}"])
        
        query = '''
            SELECT 
                start_date,
                end_date,
                reason,
                status
            FROM leaves
            WHERE emp_id = ?
            AND strftime('%Y-%m', start_date) = ?
            ORDER BY start_date DESC
        '''
        leaves_df = pd.read_sql_query(query, conn, params=[emp_id, f"{year}-{month:02d}"])
    else:
        query = '''
            SELECT 
                e.name,
                e.department,
                e.role,
                a.date,
                time(a.punch_in) as punch_in,
                time(a.punch_out) as punch_out,
                ROUND((julianday(a.punch_out) - julianday(a.punch_in)) * 24, 2) as hours_worked,
                a.overtime
            FROM employees e
            LEFT JOIN attendance a ON e.emp_id = a.emp_id
            WHERE strftime('%Y-%m', a.date) = ?
            ORDER BY a.date DESC, e.name
        '''
        attendance_df = pd.read_sql_query(query, conn, params=[f"{year}-{month:02d}"])
        
        query = '''
            SELECT 
                e.name,
                l.start_date,
                l.end_date,
                l.reason,
                l.status
            FROM employees e
            LEFT JOIN leaves l ON e.emp_id = l.emp_id
            WHERE strftime('%Y-%m', l.start_date) = ?
            ORDER BY l.start_date DESC
        '''
        leaves_df = pd.read_sql_query(query, conn, params=[f"{year}-{month:02d}"])
    
    conn.close()
    return attendance_df, leaves_df

def admin_dashboard():
    st.title("Admin Dashboard")
    
    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.radio("Go to", ["Employee List", "Employee Details"])
    
    # Date filter
    current_date = date.today()
    current_year = current_date.year
    current_month = current_date.month
    
    col1, col2 = st.columns(2)
    with col1:
        selected_year = st.selectbox("Select Year", range(current_year-2, current_year+1), 
                                   index=2)
    with col2:
        selected_month = st.selectbox("Select Month", range(1, 13), 
                                    index=current_month-1,
                                    format_func=lambda x: calendar.month_name[x])
    
    if page == "Employee List":
        show_employee_list(selected_month, selected_year)
    else:
        show_employee_details(selected_month, selected_year)

def show_employee_list(month, year):
    st.header("Employee Summary")
    
    # Get employee summary data
    df = get_employee_summary(month, year)
    
    if not df.empty:
        # Display summary statistics
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Employees", len(df))
        with col2:
            st.metric("Average Hours", f"{df['total_hours'].mean():.2f}")
        with col3:
            st.metric("Total Overtime Hours", f"{df['total_overtime'].sum():.2f}")
        with col4:
            st.metric("Total Leaves", df['leaves_taken'].sum())
        
        # Display employee table
        st.write("### Employee Rankings")
        st.dataframe(df)
        
        # Visualization
        fig = px.bar(df, 
                    x='name', 
                    y='total_hours',
                    color='department',
                    title='Working Hours by Employee')
        st.plotly_chart(fig)
    else:
        st.info("No data available for selected month")

def show_employee_details(month, year):
    st.header("Detailed Employee Records")
    
    # Get attendance and leave records
    attendance_df, leaves_df = get_employee_details(month=month, year=year)
    
    if not attendance_df.empty:
        st.write("### Attendance Records")
        st.dataframe(attendance_df)
        
        # Attendance visualization
        fig = px.line(attendance_df, 
                     x='date', 
                     y='hours_worked',
                     color='name',
                     title='Daily Working Hours')
        st.plotly_chart(fig)
    
    if not leaves_df.empty:
        st.write("### Leave Records")
        st.dataframe(leaves_df)
    
    if attendance_df.empty and leaves_df.empty:
        st.info("No records found for selected month")

# Authentication functions
def authenticate_user(username, password):
    conn = get_db_connection()
    user = conn.execute('SELECT user_type FROM users WHERE username = ? AND password = ?',
                       (username, password)).fetchone()
    conn.close()
    return user[0] if user else None

def login_page():
    st.title("Login System")
    
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submit = st.form_submit_button("Login")
        
        if submit:
            user_type = authenticate_user(username, password)
            if user_type:
                st.session_state.logged_in = True
                st.session_state.user_type = user_type
                st.session_state.username = username
                st.success("Login successful!")
                st.experimental_rerun()
            else:
                st.error("Invalid credentials")

def main():
    # Initialize database
    init_db()
    
    if not st.session_state.logged_in:
        login_page()
    else:
        if st.session_state.user_type == 'admin':
            admin_dashboard()
        else:
            st.error("Access denied")
        
        if st.sidebar.button("Logout"):
            st.session_state.logged_in = False
            st.session_state.user_type = None
            st.experimental_rerun()

if __name__ == "__main__":
    main()