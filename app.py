from flask import Flask, request, render_template
import mysql.connector
from mysql.connector import Error
import config
from decimal import Decimal
from flask.json import JSONEncoder
import math

# --- Configuration ---
PER_PAGE = 20 # Number of records to display per page

# Custom JSON encoder to handle Decimal type (essential for MySQL Decimal columns)
class CustomJSONEncoder(JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            # Convert Decimal to float for JSON serialization
            return float(obj)
        # Handle datetime.date objects for date_of_joining
        if hasattr(obj, 'isoformat'):
            return obj.isoformat()
        return super().default(obj)

app = Flask(__name__)
# Set the custom encoder
app.json_encoder = CustomJSONEncoder

# Define the set of valid columns for sorting to prevent SQL Injection
VALID_SORT_COLUMNS = {
    'emp_id': 'b.emp_id',
    'name': 'b.name',
    'salary': 'd.salary',
    'department': 'd.department',
    'address': 'd.address',
    'experience_years': 'd.experience_years',
    'phone': 'd.phone',
    'email': 'd.email',
    'date_of_joining': 'd.date_of_joining',
    'job_title': 'd.job_title',
    'performance_rating': 'd.performance_rating'
}

def get_db_connection():
    """Establishes and returns a database connection, handling errors."""
    try:
        conn = mysql.connector.connect(
            host=config.DB_HOST,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
            database=config.DB_NAME,
            port=config.DB_PORT
        )
        return conn
    except Error as e:
        print(f"Database connection error: {e}")
        return None

def build_where_clause(emp_id, name, department_filter, min_rating, max_rating):
    """
    Constructs the common WHERE clause and its parameters for both COUNT and SELECT queries.
    Returns (where_clause_string, params_list).
    """
    where_clause = " WHERE 1=1"
    params = []

    if emp_id:
        where_clause += " AND b.emp_id = %s"
        params.append(emp_id)

    if name:
        where_clause += " AND b.name LIKE %s"
        params.append(f"%{name}%")
    
    if department_filter and department_filter != 'all':
        where_clause += " AND d.department = %s"
        params.append(department_filter)

    if min_rating and min_rating.isdigit():
        where_clause += " AND d.performance_rating >= %s"
        params.append(int(min_rating))
    
    if max_rating and max_rating.isdigit():
        where_clause += " AND d.performance_rating <= %s"
        params.append(int(max_rating))
    
    return where_clause, params

@app.route('/', methods=['GET', 'POST'])
def home():
    results = []
    error_message = None
    search_performed = False
    departments = []
    total_records = 0
    total_pages = 0
    current_page = request.args.get('page', 1, type=int)

    conn = get_db_connection()

    if conn is None:
        error_message = "Could not connect to the database. Please check configuration and server status."
        # Pass all relevant context for error handling in the template
        return render_template('home.html', results=results, error_message=error_message, search_performed=search_performed, departments=departments, current_page=current_page, total_pages=total_pages)

    # --- Feature 1: Get Unique Departments for Filter Dropdown (Executed on every load) ---
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT department FROM employee_details ORDER BY department ASC")
        departments = [row[0] for row in cursor.fetchall() if row[0]]
    except Error as e:
        print(f"Error fetching departments: {e}")
    finally:
        cursor.close()

    # --- Handle Form Submission (POST) or URL Navigation (GET with query params) ---
    
    # Check if a search or filter request was explicitly made (POST) 
    # OR if the URL contains search/filter arguments (GET)
    if request.method == 'POST' or any(arg in request.args for arg in ['emp_id', 'name', 'department_filter', 'min_rating', 'max_rating']):
        search_performed = True

        # --- Get Query Parameters (unified source: POST data takes precedence, then GET args) ---
        form_data = request.form if request.method == 'POST' else request.args

        # Search Filters
        emp_id = form_data.get('emp_id')
        name = form_data.get('name')
        department_filter = form_data.get('department_filter')
        min_rating = form_data.get('min_rating')
        max_rating = form_data.get('max_rating')
        
        # Sorting
        sort_key = form_data.get('sort_by', 'name')
        sort_direction = form_data.get('sort_direction', 'ASC')
        
        # Sanitize parameters
        sort_by_sql_alias = VALID_SORT_COLUMNS.get(sort_key, VALID_SORT_COLUMNS['name'])
        sort_direction = 'DESC' if sort_direction.upper() == 'DESC' else 'ASC'
        
        # --- Build Base WHERE Clause ---
        where_clause, base_params = build_where_clause(emp_id, name, department_filter, min_rating, max_rating)
        
        cursor = conn.cursor(dictionary=True)
        
        try:
            # 1. COUNT Query: Get total records matching the filter criteria
            count_query = f"""
                SELECT COUNT(b.emp_id) 
                FROM employee_basic b
                JOIN employee_details d ON b.emp_id = d.emp_id
                {where_clause}
            """
            cursor.execute(count_query, tuple(base_params))
            total_records = cursor.fetchone()['COUNT(b.emp_id)']
            total_pages = math.ceil(total_records / PER_PAGE) if total_records else 0

            # 2. SELECT Query: Get the actual paged results
            offset = (current_page - 1) * PER_PAGE
            
            # Ensure the current page is valid
            if current_page > total_pages and total_pages > 0:
                current_page = total_pages
                offset = (current_page - 1) * PER_PAGE
            elif current_page < 1:
                current_page = 1
                offset = 0

            select_query = f"""
                SELECT b.emp_id, b.name, d.salary, d.department, d.address, d.experience_years,
                       d.phone, d.email, d.date_of_joining, d.job_title, d.performance_rating
                FROM employee_basic b
                JOIN employee_details d ON b.emp_id = d.emp_id
                {where_clause}
                ORDER BY {sort_by_sql_alias} {sort_direction}
                LIMIT %s OFFSET %s
            """
            
            # Combine base params with limit/offset params
            select_params = base_params + [PER_PAGE, offset]

            cursor.execute(select_query, tuple(select_params))
            results = cursor.fetchall()

        except Error as e:
            error_message = f"Database query error: {e}"
            print(error_message)
        finally:
            cursor.close()

    # Close connection
    if conn and conn.is_connected():
        conn.close()

    return render_template('home.html', 
                           results=results, 
                           error_message=error_message,
                           search_performed=search_performed,
                           departments=departments,
                           # Pagination Context
                           current_page=current_page,
                           total_pages=total_pages,
                           total_records=total_records,
                           per_page=PER_PAGE)

if __name__ == '__main__':
    app.run(debug=True)
