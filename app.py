from cs50 import SQL
from flask import Flask , render_template, request, redirect, session, url_for, flash
from werkzeug.security  import generate_password_hash, check_password_hash
from flask_session import Session
from datetime import datetime
import os

app  = Flask(__name__)
app.secret_key = "mon_cle_secret"
# ----------------------------------Configuration----------------------------------------
app.config["SESSION_PERMANENT"] = False  
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# ---------------------connecter a la base SQLite----------------------
# Créer le fichier s'il n'existe pas encore
if not os.path.exists("database.db"):
    open("database.db", "w").close()
db = SQL("sqlite:///database.db")

def init_db():
    # Check if users exists
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
    if len(tables) == 0:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, password TEXT NOT NULL, role TEXT DEFAULT 'user')")
    
    # Check if tickets exists
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tickets'")
    if len(tables) == 0:
        db.execute("CREATE TABLE tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, status TEXT DEFAULT 'open', created_at DATETIME DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (user_id) REFERENCES users (id))")
    
    # Vérifier si comments existe
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='comments'")
    if len(tables) == 0:
        db.execute("CREATE TABLE comments (id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL, user_id INTEGER NOT NULL, comment_text TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (ticket_id) REFERENCES tickets (id), FOREIGN KEY (user_id) REFERENCES users (id))")

init_db()
# page d'accueil
@app.route("/")
def index():
    return render_template("index.html")

#-------------------------REGISTER------------------------------
@app.route("/register", methods=["POST", "GET"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        # Check that the fields are filled in
        if not username or not password:
            return "please fill in all the fields."
    
        # Check if user already exists
        existing = db.execute("SELECT * FROM users WHERE username = ?", username)

        if len(existing) > 0:
            return "this username already exists"
    
        # Append user to the database
        hashed_password = generate_password_hash(password)
        db.execute("INSERT INTO users (username, password) VALUES (?, ?)", username, hashed_password)
        return redirect("/login")
    
    return render_template("register.html")

#-----------------------LOGIN------------------------------------------------
@app.route("/login", methods= ["POST", "GET"])
def login():
    if request.method == "POST":
        username  = request.form.get("username")
        password = request.form.get("password")

        if not username or not password:
            return "please fill in all the fields."
        
        user = db.execute("SELECT * FROM users WHERE username = ?", username)

        if len(user) == 0:
            return "USER NOT FOUND"
        elif not check_password_hash(user[0]["password"], password):
            return "INCORRECT PASSWORD"
        else:
            session["user_id"] = user[0]["id"]
            session["username"] = user[0]["username"]
            session["role"] = user[0]["role"]
            return redirect("/dashboard")
        
    return render_template("login.html")

#--------------------------------------------LOGOUT--------------------------
@app.route("/logout")
def logout():
    # Clear the user session
    session.clear()
    return redirect("/login")

#---------------------------------------REPORT-----------------------
@app.route("/report", methods=["POST", "GET"])
def report():
    # Vérifier si l'utilisateur est connecté
    if "user_id" not in session:
        flash("Veuillez vous connecter d'abord")
        return redirect("/login")
    
    if request.method == "POST":
        title = request.form.get("title")
        description = request.form.get("description")
        
        # Field validation
        if not title or not description:
            return render_template("report.html")
        
        # Insert the ticket into the database
        db.execute("""
            INSERT INTO tickets (user_id, title, description) 
            VALUES (?, ?, ?)
        """, session["user_id"], title, description)

        return redirect("/dashboard")
    
    return render_template("report.html")

#------------------------------------------------- TICKETS ------------------------------
@app.route("/tickets")
def tickets():
    if "user_id" not in session:
        return redirect("/login")
    
    # all_tickets = db.execute("""
    #     SELECT t.*, u.username 
    #     FROM tickets t 
    #     JOIN users u ON t.user_id = u.id 
    #     ORDER BY t.created_at DESC
    # """)
    all_tickets = db.execute("""
    SELECT t.id, t.title, t.status, t.created_at, u.username as created_by
    FROM tickets t 
    LEFT JOIN users u ON t.user_id = u.id 
    ORDER BY t.created_at DESC
""")

    return render_template("tickets.html", tickets=all_tickets)


# ---------------- ----------------detail page-------------------------
@app.route("/ticket/<int:ticket_id>")
def view_ticket(ticket_id):
    if "user_id" not in session:
        return redirect("/login")
    
    # Recover specific ticket
    ticket = db.execute("""
        SELECT * FROM tickets 
        WHERE id = ? 
    """, ticket_id,)
    
    if len(ticket) == 0:
        return redirect("/tickets")
    
    comments = db.execute("""
        SELECT c.*, u.username 
        FROM comments c 
        JOIN users u ON c.user_id = u.id 
        WHERE c.ticket_id = ? 
        ORDER BY c.created_at ASC
    """, ticket_id)
    
    return render_template("ticket_details.html", ticket=ticket[0], comments=comments)

# ---------------- DASHBOARD---------------------------
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/login")
    return render_template("dashboard.html", 
                         username=session["username"], 
                         user_id=session["user_id"])

#-------------------------------COMMENTS----------------------
@app.route("/add_comment/<int:ticket_id>", methods=["POST"])
def add_comment(ticket_id):
    if "user_id" not in session:
        return redirect("/login")
    
    comment_text = request.form.get("comment_text")
    
    if not comment_text:
        return redirect(f"/ticket/{ticket_id}")
    
    # Check that the user has access to this ticket
    ticket = db.execute("SELECT id FROM tickets WHERE id = ? ", ticket_id)
    if len(ticket) == 0:
        return redirect("/tickets")
    
    # Insert  comment
    db.execute("""
        INSERT INTO comments (ticket_id, user_id, comment_text) 
        VALUES (?, ?, ?)
    """, ticket_id, session["user_id"], comment_text)
    
    return redirect(f"/ticket/{ticket_id}")

#--------------------------------ADMIN---------------------------
@app.route("/admin")
def admin():
    if "user_id" not in session:
        return redirect("/login")
    
    # Check if user is admin
    user = db.execute("SELECT role FROM users WHERE id = ?", session["user_id"])
    if len(user) == 0 or user[0]["role"] != "admin":
        return redirect("/dashboard")
    
    # Recover all data for admin
    all_tickets = db.execute("""
        SELECT t.*, u.username 
        FROM tickets t 
        JOIN users u ON t.user_id = u.id 
        ORDER BY t.created_at DESC
    """)
    
    all_users = db.execute("SELECT id, username, role FROM users")
    
    return render_template("admin.html", tickets=all_tickets, users=all_users)

#---------------------------------------update status---------------------------------
@app.route("/update_ticket_status/<int:ticket_id>", methods=["POST"])
def update_ticket_status(ticket_id):
    if "user_id" not in session:
        return redirect("/login")
    
    # Check if user is admin
    user = db.execute("SELECT role FROM users WHERE id = ?", session["user_id"])
    if len(user) == 0 or user[0]["role"] != "admin":
        return redirect("/dashboard")
    
    new_status = request.form.get("status")
    
    # update status
    db.execute("UPDATE tickets SET status = ? WHERE id = ?", new_status, ticket_id)
    
    flash("Statut du ticket mis à jour!")
    return redirect("/admin")
if __name__ == "__main__":
    init_db()
    app.run(debug=True)



