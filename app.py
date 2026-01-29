from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash


app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Used for session management and flashing messages 

# Function to connect to the database
def get_db_connection():
    conn = sqlite3.connect('users.db')
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn
def create_table():
    conn = get_db_connection()
    conn.execute('''CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, 
                        username TEXT UNIQUE NOT NULL,
                        emailId TEXT UNIQUE NOT NULL,
                        password TEXT NOT NULL)''') 
    conn.execute('''CREATE TABLE IF NOT EXISTS rides_offered (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, 
                        username TEXT NOT NULL,
                        from_location TEXT NOT NULL,
                        to_location TEXT NOT NULL,
                        date TEXT NOT NULL,
                        time TEXT NOT NULL,
                        price TEXT NOT NULL,
                        ride_type TEXT NOT NULL, 
                        seats INTEGER NOT NULL,
                        gender_preference TEXT NOT NULL, 
                        FOREIGN KEY (username) REFERENCES users(username))''')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS rides_booked (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        ride_id INTEGER NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (ride_id) REFERENCES rides_offered(id)
    )
    ''')
    # Recreate the notifications table
    conn.execute('''CREATE TABLE IF NOT EXISTS notifications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        recipient_username TEXT NOT NULL,
                        message TEXT NOT NULL,
                        is_read INTEGER DEFAULT 0,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (recipient_username) REFERENCES users(username))''')
    conn.commit()  # Commit the changes
    conn.close()   # Close the connection

# Homepage route
@app.route('/')
def index():
    username = session.get('username')  # Get the logged-in user's name from the session
    return render_template('index.html', username=username)
# Register route
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        emailId  = request.form['emailId']
        password = request.form['password']
        
        if not username or not password or not emailId:
            flash("All fields required for Registration", "error")
            return redirect(url_for('register'))
        
        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO users (username,emailId,password) VALUES (?, ?, ?)', (username, emailId, hashed_password))
            conn.commit()
            flash("User registered successfully!", "success")
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash("Username already taken!", "error")
        finally:
            conn.close()
        
    return render_template('register.html')

# Login route
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if not username or not password:
            flash("Both username and password are required!", "error")
            return redirect(url_for('login'))
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            session['username'] = username  # Store username in session
            session['user_id'] = user['id']  # Store user_id in session
           
            flash(f"Welcome back, {username}!", "success")
            return redirect(url_for('index'))
        else:
            flash("Invalid username or password!", "error")
            return redirect(url_for('login'))
    
    return render_template('login.html')

# Logout route
@app.route('/logout')
def logout():
    session.pop('username', None)  # Remove username from session
    flash("You have been logged out.", "info")
    return redirect(url_for('index'))

@app.route('/userprofile')
def userprofile():
    username = session.get('username')  # Get the logged-in user's name from the session
    if not username:
        flash("You need to log in to access this page.", "error")
        return redirect(url_for('login'))

    conn = get_db_connection()
    # Include 'mobile_number' in the query
    user = conn.execute('SELECT username, emailId FROM users WHERE username = ?', (username,)).fetchone()
    
    conn.close()

    if not user:
        flash("User profile not found.", "error")
        return redirect(url_for('index'))

    return render_template('userprofile.html', user=user)  # Pass user details including mobile number
 # Pass user details including mobile number


@app.route('/find-a-ride', methods=['GET', 'POST'])
def find_a_ride():
    conn = get_db_connection()
    rides = []
    my_rides = []  # To hold the logged-in user's offered rides

    username = session.get('username')
    if not username:
        flash("You need to log in to offer a ride.", "error")
        return redirect(url_for('login'))

    if request.method == 'POST':
        # Get search inputs from the form
        from_location = request.form.get('searchFrom')
        to_location = request.form.get('searchTo')
        date = request.form.get('searchDate')
        
        # Build query dynamically based on filters
        query = 'SELECT * FROM rides_offered WHERE 1=1'
        params = []
        
        if from_location:
            query += ' AND from_location LIKE ?'
            params.append(f"%{from_location}%")
        if to_location:
            query += ' AND to_location LIKE ?'
            params.append(f"%{to_location}%")
        if date:
            query += ' AND date = ?'
            params.append(date)
        
        # Execute query for filtered rides
        rows = conn.execute(query, params).fetchall()
        rides = [dict(row) for row in rows]
    else:
        # Default: show all rides if no filters applied
        rows = conn.execute('SELECT * FROM rides_offered').fetchall()
        rides = [dict(row) for row in rows]

    # Get offered rides from the database, excluding the current user's rides
    other_rides = conn.execute('''
        SELECT * FROM rides_offered 
        WHERE username != ? 
        ORDER BY date ASC, time ASC
    ''', (username,)).fetchall()

    # Get the logged-in user's own rides
    my_rides = conn.execute('''
        SELECT * FROM rides_offered 
        WHERE username = ? 
        ORDER BY date ASC, time ASC
    ''', (username,)).fetchall()

    conn.close()
    return render_template('find-a-ride.html', rides=other_rides, my_rides=my_rides)

@app.route('/offer-a-ride', methods=['GET', 'POST'])
def offer_a_ride():
    # Check if the user is logged in
    username = session.get('username')
    if not username:
        flash("You need to log in to offer a ride.", "error")
        return redirect(url_for('login'))

    if request.method == 'POST':
        # Get form data
        from_location = request.form.get('origin')
        to_location = request.form.get('destination')
        date = request.form.get('date')
        time = request.form.get('time')
        price = request.form.get('offerPrice')
        ride_type = request.form.get('offerVehicle')
        seats = request.form.get('offerSeats')
        gender_preference = request.form.get('offerGender')

        # Validate form inputs
        if not all([from_location, to_location, date, time, price, ride_type, seats, gender_preference]):
            flash("All fields are required!", "error")
            return redirect(url_for('offer_a_ride'))

        # Save ride offer to the database
        conn = get_db_connection()
        try:
            conn.execute(
                '''INSERT INTO rides_offered 
                (username, from_location, to_location, date, time, price, ride_type, seats, gender_preference)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (username, from_location, to_location, date, time, price, ride_type, int(seats), gender_preference)
            )
            conn.commit()
            flash("Ride offered successfully!", "success")
        except sqlite3.Error as e:
            flash(f"An error occurred: {e}", "error")
        finally:
            conn.close()

        return redirect(url_for('offer_a_ride'))

    return render_template('offer-a-ride.html', username=username)

# Notification route
@app.route('/notifications')
def notifications():
    if 'username' not in session:
        flash("You need to log in to view notifications.", "error")
        return redirect(url_for('login'))

    username = session['username']
    
    conn = get_db_connection()
    notifications = conn.execute(
        'SELECT * FROM notifications WHERE recipient_username = ? ORDER BY timestamp DESC', (username,)
    ).fetchall()
    conn.close()

    return render_template('notifications.html', notifications=notifications)

@app.route('/book-ride/<int:ride_id>', methods=['POST'])
def book_ride(ride_id):
    if 'username' not in session:
        flash("You need to log in to book a ride.", "error")
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    user_id = conn.execute('SELECT id FROM users WHERE username = ?', (session['username'],)).fetchone()
    
    if not user_id:
        flash("User not found.", "error")
        return redirect(url_for('find_a_ride'))

    user_id = user_id['id']
    booker_username = session['username']
    
    # Check if ride exists and get the ride owner's username
    ride = conn.execute('SELECT * FROM rides_offered WHERE id = ?', (ride_id,)).fetchone()
    if not ride:
        flash("Ride not found.", "error")
        return redirect(url_for('find_a_ride'))

    ride_owner = ride['username']

    # Book the ride
    conn.execute('INSERT INTO rides_booked (user_id, ride_id) VALUES (?, ?)', (user_id, ride_id))

    # Notify the ride owner
    owner_message = f"Your ride from {ride['from_location']} to {ride['to_location']} on {ride['date']} has been booked by {booker_username}."
    conn.execute('INSERT INTO notifications (recipient_username, message) VALUES (?, ?)', (ride_owner, owner_message))

    # Notify the ride booker
    booker_message = f"You have successfully booked a ride from {ride['from_location']} to {ride['to_location']} on {ride['date']}."
    conn.execute('INSERT INTO notifications (recipient_username, message) VALUES (?, ?)', (booker_username, booker_message))

    conn.commit()
    conn.close()

    flash("Ride booked successfully!", "success")
    return redirect(url_for('find_a_ride'))

@app.route('/payment_authentication/<int:ride_id>', methods=['GET', 'POST'])
def payment_authentication(ride_id):
    if 'username' not in session:
        flash("You need to log in to authenticate payment.", "error")
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    booker_username = session['username']
    
    # Check if the ride exists
    ride = conn.execute('SELECT * FROM rides_offered WHERE id = ?', (ride_id,)).fetchone()
    if not ride:
        flash("Ride not found.", "error")
        return redirect(url_for('find_a_ride'))

    ride_owner = ride['username']
    from_location = ride['from_location']
    to_location = ride['to_location']
    ride_date = ride['date']

    if request.method == 'POST':
        # Process payment (mock implementation)
        payment_method = request.form.get('paymentMethod')
        if not payment_method:
            flash("Payment method is required.", "error")
            return redirect(url_for('payment_authentication', ride_id=ride_id))

        # Notify the rider about payment authentication
        rider_message = f"Payment for the ride from {from_location} to {to_location} on {ride_date} has been successfully made by {booker_username}."
        conn.execute('INSERT INTO notifications (recipient_username, message) VALUES (?, ?)', (ride_owner, rider_message))

        # Notify the booker about payment success
        booker_message = f"Payment for your ride from {from_location} to {to_location} on {ride_date} has been successfully authenticated."
        conn.execute('INSERT INTO notifications (recipient_username, message) VALUES (?, ?)', (booker_username, booker_message))

        conn.commit()
        conn.close()

        flash("Payment authenticated successfully!", "success")
        return redirect(url_for('index'))

    return render_template('payment_authentication.html', ride_id=ride_id)

@app.route('/question1')
def question1():
    return render_template('question1.html')

@app.route('/question2')
def question2():
    return render_template('question2.html')

@app.route('/fee')
def fee_page():
    return render_template('fee.html')

@app.route('/question3')
def question3():
    return render_template('question3.html')

@app.route('/about-us')
def about_us():
    return render_template('about-us.html')

@app.route('/schedules')
def schedules():
    return render_template('schedules.html')

@app.route('/my-events')
def my_events():
    if 'user_id' not in session:
        return redirect(url_for('login'))  # Redirect to login if the user is not logged in

    user_id = session['user_id']  # Get the logged-in user's ID
    conn = get_db_connection()

    # Fetch the booked rides for the logged-in user, along with the usernames of the rider
    user_events = conn.execute('''
        SELECT rides_offered.*, users.username AS rider_username
        FROM rides_offered
        JOIN rides_booked ON rides_offered.id = rides_booked.ride_id
        JOIN users ON rides_offered.username = users.username
        WHERE rides_booked.user_id = ?
    ''', (user_id,)).fetchall()

    conn.close()

    return render_template('my-events.html', user_events=user_events)

@app.route('/delete-ride/<int:event_id>', methods=['POST'])
def delete_ride(event_id):
    if 'user_id' not in session:
        flash("You must log in to delete a ride.", "error")
        return redirect(url_for('login'))

    user_id = session['user_id']
    conn = get_db_connection()
    conn.execute(
        'DELETE FROM rides_booked WHERE ride_id = ? AND user_id = ?',
        (event_id, user_id)
    )
    conn.commit()
    conn.close()

    return redirect(url_for('my_events'))

if __name__ == '__main__':
    create_table()
    app.run(debug=True)

