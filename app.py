from flask import Flask, render_template, request, flash, session, redirect, url_for, jsonify
import sqlite3 
from werkzeug.security import check_password_hash, generate_password_hash 
import string
import re
import json
from datetime import datetime, timezone
from dotenv import load_dotenv
import os

load_dotenv()
app = Flask(__name__) 
app.secret_key = os.environ["SECRET_KEY"]

rgb_pattern = re.compile(
    r"rgb\(\s*(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*,\s*"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*,\s*"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*\)"
    r"|"
    r"rgba\(\s*(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*,\s*"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*,\s*"
    r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\s*,\s*"
    r"(?:0(?:\.\d+)?|1(?:\.0+)?)\s*\)"
)

def get_user_artworks():
    logged_in = "user_id" in session
    if logged_in==True:
        user_id = session.get("user_id")
        artworks = []
        conn = sqlite3.connect("artwork")
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT * FROM artwork WHERE user_id = ?",
            (user_id,)
        )
        results = cursor.fetchall()
        for artwork in results:
            artwork_data = dict(artwork)

            # Convert the stored JSON string into a Python list
            artwork_data["colours"] = json.loads(
                artwork_data["colours"]
            )
            artwork_data["icons"] = json.loads(
                artwork_data["icons"]
            )

            artworks.append(artwork_data)

        conn.close()

        if not artworks:
            flash('No saved artworks found. If your expecting a pattern to be here then please fill in a help form.', 'retrieveArt')

        return artworks
    
@app.context_processor
def inject_user_artworks():
    logged_in = "user_id" in session

    if logged_in:
        art = get_user_artworks()
        return {
            "art": art,
            "sidebar_art": art[:7]
        }
    else:
        return {
            "art": [],
            "sidebar_art": []
        }

@app.route("/", methods=["GET", "POST"])
def home():
    logged_in = "user_id" in session
    if logged_in==True:
        username = session.get("username")
        return render_template("index.html", logged_in=logged_in,username=username)
    else:
        return render_template("index.html", logged_in=logged_in)

@app.route("/help", methods=["GET", "POST"])
def help():
    logged_in = "user_id" in session
    return render_template("help.html", logged_in=logged_in)

@app.route("/create", methods=["GET", "POST"])
def create():
    logged_in = "user_id" in session
    columns = request.args.get("columns", type=int)
    rows = request.args.get("rows", type=int)
    name = request.args.get("name")
    colours=False
    icons=False

    if not columns or not rows or not name:
        return redirect(url_for("home"))

    return render_template("create.html", logged_in=logged_in, columns=columns, rows=rows, name=name, colours=colours, icons=icons)

@app.route("/edit", methods=["GET", "POST"])
def edit():
    logged_in = "user_id" in session
    artwork_id = request.args.get("id", type=int)

    if logged_in==False:  
        flash("Please sign up to save your artwork",'recieveColours')
        return redirect(url_for("home"))

    if not artwork_id:
        return {"error": "Invalid artwork id"}, 400
    if type(artwork_id) is not int:
        return {"error": "Invalid artwork id"}, 400

    user_id = session.get("user_id")

    conn = sqlite3.connect("artwork")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT * FROM artwork WHERE user_id = ? and artwork_id=?",
        (user_id,artwork_id)
    )
    results = cursor.fetchone()

    conn.close()

    if results is not None:
        artwork = dict(results)
        artwork["colours"] = json.loads(artwork["colours"])

        icons = json.loads(artwork["icons"])

    else:
        return {"error": "Artwork not found"}, 404

    return render_template(
        "create.html",
        logged_in=logged_in,
        columns=artwork["columns"],
        rows=artwork["rows"],
        name=artwork["name"],
        colours=artwork["colours"],
        icons=icons
    )


@app.route("/createGrid", methods=["POST"])
def createGrid():
    columns = request.form.get("columnsNumber", type=int)
    rows = request.form.get("rowsNumber", type=int)
    wantedName = request.form.get("patternName")
    wantedName = wantedName.strip()

    if len(wantedName) > 50:
        flash("The name must be 50 characters or fewer.", "createGrid")
        return redirect(url_for("home"))

    if columns is None or rows is None or wantedName is None or columns < 1 or rows < 1:
        flash('Please enter a valid name and valid numbers of columns and rows.','createGrid')
        return redirect(url_for("home"))

    logged_in = "user_id" in session
    if logged_in==True:
        user_id = session.get("user_id")       
        conn = sqlite3.connect("artwork")
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT name FROM artwork WHERE user_id = ?",
            (user_id,)
        )
        results=[row[0] for row in cursor.fetchall()]

        conn.close()

        if not results:
            givenName=wantedName
        if wantedName in results:
            i=1
            while True:
                attempting=wantedName+" "+str(i)
                if attempting in results:
                    i=i+1
                else:
                    givenName=attempting
                    break
        else:
            givenName=wantedName
    else:
        givenName=wantedName

    return redirect(url_for("create", columns=columns, rows=rows, name=givenName))

@app.route("/receiveColours",  methods=["GET", "POST"])
def receive_colours():
    if "user_id" not in session:  
        flash("Please sign up to save your artwork",'recieveColours')
        return redirect(url_for("create"))
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data"}, 400

    colours = data["colours"]
    rows = data["rows"]
    columns = data["columns"]
    name = data["name"]
    icons=data["icons"]

    # Check the artwork name
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 50:
        return {"error": "Invalid artwork name"}, 400

    name = name.strip()

    # Check the grid dimensions
    if type(rows) is not int or type(columns) is not int:
        return {"error": "Invalid grid dimensions"}, 400

    if not (1 <= rows <= 100 and 1 <= columns <= 100):
        return {"error": "Grid dimensions out of range"}, 400

    # Check the colours array
    if not isinstance(colours, list):
        return {"error": "Invalid colours"}, 400

    if len(colours) != rows * columns:
        return {"error": "Incorrect number of pixels"}, 400

    if not all(isinstance(colour, str) for colour in colours):
        return {"error": "Invalid colour values"}, 400

    for colour in colours:
        if not rgb_pattern.fullmatch(colour):
            return {"error": "Invalid colour format"}, 400

    #checking icons
    if not isinstance(icons, list):
        return {"error": "Invalid icons"}, 400

    if len(icons) != rows * columns:
        return {"error": "Incorrect number of icons"}, 400

    if not all(isinstance(icon, str) or icon is None for icon in icons):
        return {"error": "Invalid icons values"}, 400

    # Convert the colours list and icons list to JSON text
    colours_json = json.dumps(colours)
    icons_json = json.dumps(icons)
    print(icons_json)

    # Save the artwork
    user_id = session.get("user_id")
    connection = sqlite3.connect("artwork")

    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM artwork WHERE user_id = ? and name=?",
        (user_id,name)
    )
    results=cursor.fetchone()
    if results:
        artId = results[0]
        cursor.execute("""
            UPDATE artwork
            SET colours = ?
            ,columns = ?
            ,rows = ?
            ,icons = ?
            WHERE artwork_id = ?
        """, (json.dumps(colours),columns,rows,icons_json, artId,))
        connection.commit()
        connection.close()
        return jsonify({"success": True})
    else:
        try:
        
            cursor.execute(
                """
                INSERT INTO artwork (user_id, name, rows, columns, colours, icons)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session["user_id"],
                    name,
                    rows,
                    columns,
                    colours_json,
                    icons_json
                )
            )

            connection.commit()
            return jsonify({"success": True})

        except sqlite3.Error:
            connection.rollback()
            app.logger.exception("Could not save artwork")
            return jsonify({"error": "Missing data"}), 400
        finally:
            connection.close()


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        username = request.form["username"]

        if not username or not email or not password:
            flash("Please fill in all boxes",'signup')
            return render_template("index.html")
        
        if len(password) < 8:
            flash('Password must be at least 8 characters', 'signup')
            return render_template("index.html")
        
        if '@' not in email:
            flash('Please enter a valid email address', 'signup')
            return render_template("index.html")
        
        if not any(char in string.punctuation for char in password):
            flash('Passwords must include a special character', 'signup')
            return render_template("index.html")
            
        if not re.search(r"[A-Z]", password):
            flash('Password must contain an uppercase letter', 'signup')
            return render_template("index.html")

        if not re.search(r"[a-z]", password):
            flash('Password must contain a lowercase letter.', 'signup')
            return render_template("index.html")

        if not re.search(r"\d", password):
            flash('Password must contain a number.', 'signup')
            return render_template("index.html")


        connection = sqlite3.connect("artwork") 
        
        cursor = connection.cursor()

        cursor.execute(
            "SELECT * FROM accounts WHERE email = ?",
            (email,)
        )

        existing_user = cursor.fetchone()

        if existing_user:
            flash('An account with that email already exists.', 'login')
            return render_template("index.html")

        password_hash = generate_password_hash(password)

        cursor.execute("INSERT INTO accounts (username, email, hashed_password) VALUES (?, ?, ?)",(username, email, password_hash))

        cursor.execute(
                    "SELECT * FROM accounts WHERE email = ?",
                    (email,)
                )

        user = cursor.fetchone()

        connection.commit()

        connection.close()

        session["user_id"]=user[0]
        session["username"] = user[1]
        return redirect(url_for("home"))

    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("artwork")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM accounts WHERE email = ?",
            (email,)
        )

        user = cursor.fetchone()

        conn.close()
        if not user:
            flash('Incorrect email.', 'login')
            return render_template("index.html")
        
        if user and check_password_hash(user[3], password):
            session["user_id"]=user[0]
            session["username"] = user[1]
            return redirect(url_for("home"))
        else:
            flash('Incorrect Password.', 'login')
            return render_template("index.html")

    return render_template("index.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/deletePattern", methods=["GET", "POST"])
def deletePattern():
    if "user_id" not in session:  
        flash("Please sign up to save your artwork",'recieveColours')
        return redirect(url_for("create"))
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return {"error": "Invalid JSON data"}, 400

    name = data["name"]
    artId = data["artId"]

    # Check the artwork name
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 50:
        return {"error": "Invalid artwork name"}, 400

    name = name.strip()

    #check artwork id
    if type(artId) is not int:
        return {"error": "Invalid artwork id"}, 400

    user_id = session.get("user_id")
    connection = sqlite3.connect("artwork")

    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM artwork WHERE artwork_id = ? and name=?",
        (artId,name)
    )
    results=cursor.fetchall()

    if not results:
        return {"error": "Could not find artwork"}, 400
    else:
        try:   
            cursor.execute("""
                DELETE FROM artwork
                WHERE artwork_id = ?
                AND name = ?
                AND user_id = ?
            """, (artId, name, session["user_id"])

            )

            connection.commit()
            return jsonify({"success": True})

        except sqlite3.Error:
            connection.rollback()
            app.logger.exception("Could not delete artwork")
            return jsonify({"error": "Missing data"}), 400
        finally:
            connection.close()
    
        

if __name__ == "__main__": app.run(debug=True)