from flask import Flask, request, render_template
from flask.json import JSONEncoder
from decimal import Decimal
import mysql.connector
import config
import math

class CustomJSONEncoder(JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

app = Flask(__name__)
app.json_encoder = CustomJSONEncoder

def get_db_connection():
    return mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=config.DB_NAME,
        port=config.DB_PORT
    )

@app.route('/', methods=['GET', 'POST'])
def home():
    results = []
    emp_id = request.form.get('emp_id') or None
    sort_by = request.form.get('sort_by') or 'name'
    page = int(request.form.get('page', 1))
    per_page = 10  # items per page

    filters = {}
    # Collect dynamic filters from the form
    for col in ['emp_id', 'name', 'salary', 'department', 'experience_years', 'phone', 'email', 'job_title']:
        val = request.form.get(col)
        if val:
            filters[col] = val

    valid_columns = ['emp_id', 'name', 'salary', 'department', 'address', 
                     'experience_years', 'phone', 'email', 'date_of_joining', 
                     'job_title', 'performance_rating']
    if sort_by not in valid_columns:
        sort_by = 'name'

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    base_query = """
        SELECT b.emp_id, b.name, d.salary, d.department, d.address, d.experience_years,
       d.phone, d.email, d.date_of_joining, d.job_title, d.performance_rating
FROM employee_basic b
JOIN employee_details d ON b.emp_id = d.emp_id

    """

    where_clauses = []
    params = []

    for k, v in filters.items():
        if k in ['salary', 'experience_years']:
            # support numeric filters with operators like >, <, =
            if v.startswith(('>', '<', '=')):
                where_clauses.append(f"d.{k} {v[0]} %s")
                params.append(v[1:])
            else:
                where_clauses.append(f"d.{k} = %s")
                params.append(v)
        elif k == 'emp_id':
            where_clauses.append("b.emp_id = %s")
            params.append(v)
        else:
            where_clauses.append(f"d.{k} LIKE %s")
            params.append(f"%{v}%")

    if where_clauses:
        base_query += " WHERE " + " AND ".join(where_clauses)

    # Count total records for pagination
    count_query = "SELECT COUNT(*) as total FROM (" + base_query + ") AS sub"
    cursor.execute(count_query, tuple(params))
    total_records = cursor.fetchone()['total']
    total_pages = math.ceil(total_records / per_page)

    # Add sorting and pagination
    base_query += f" ORDER BY {sort_by} LIMIT %s OFFSET %s"
    params.extend([per_page, (page - 1) * per_page])

    cursor.execute(base_query, tuple(params))
    results = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'home.html',
        results=results,
        emp_id=emp_id,
        sort_by=sort_by,
        filters=filters,
        page=page,
        total_pages=total_pages
    )

if __name__ == '__main__':
    app.run(debug=True)
